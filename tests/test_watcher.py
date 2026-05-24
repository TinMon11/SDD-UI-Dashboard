"""Tests for sdd_dashboard.watcher.transcript (Phase 2).

These tests do NOT require ``watchfiles`` to be installed — the watcher
falls back to a polling loop when watchfiles is unavailable, which is
suitable for CI environments.
"""
from __future__ import annotations

import asyncio
import json
import time

import pytest
import pytest_asyncio

import sdd_dashboard.state.session as state_module
from sdd_dashboard.state.session import AgentState, AgentStatus, SessionState
from sdd_dashboard.watcher.transcript import TranscriptWatcher


pytestmark = pytest.mark.asyncio


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _write_jsonl(path, lines: list[dict]) -> None:
    """Append JSONL lines to *path*."""
    with open(path, "a", encoding="utf-8") as fh:
        for obj in lines:
            fh.write(json.dumps(obj) + "\n")


def _assistant_line(text: str, output_tokens: int = 0) -> dict:
    return {
        "type": "assistant",
        "message": {
            "content": [{"type": "text", "text": text}],
            "usage": {"output_tokens": output_tokens},
        },
    }


def _tool_use_line(name: str, input_data: dict | None = None) -> dict:
    return {
        "type": "assistant",
        "message": {
            "content": [{"type": "tool_use", "name": name, "input": input_data or {}}],
        },
    }


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest_asyncio.fixture(autouse=True)
async def reset_state():
    """Reset module-level state singletons before each test."""
    state_module.session_state = SessionState()
    state_module.state_lock = asyncio.Lock()
    yield


# ---------------------------------------------------------------------------
# Unit tests: start/stop lifecycle
# ---------------------------------------------------------------------------


async def test_start_watching_creates_task(tmp_path):
    transcript = tmp_path / "t.jsonl"
    transcript.write_text("")  # create empty file

    w = TranscriptWatcher()
    w.start_watching("agent-1", str(transcript))

    assert "agent-1" in w._tasks
    assert not w._tasks["agent-1"].done()

    await w.stop_watching("agent-1")


async def test_stop_watching_removes_task(tmp_path):
    transcript = tmp_path / "t.jsonl"
    transcript.write_text("")

    w = TranscriptWatcher()
    w.start_watching("agent-1", str(transcript))
    await w.stop_watching("agent-1")

    assert "agent-1" not in w._tasks


async def test_stop_watching_unknown_agent_is_noop():
    w = TranscriptWatcher()
    # Should not raise
    await w.stop_watching("nonexistent")


async def test_duplicate_start_replaces_task(tmp_path):
    transcript = tmp_path / "t.jsonl"
    transcript.write_text("")

    w = TranscriptWatcher()
    w.start_watching("agent-1", str(transcript))
    first_task = w._tasks["agent-1"]

    w.start_watching("agent-1", str(transcript))
    second_task = w._tasks["agent-1"]

    # Second call should have replaced the task object
    assert first_task is not second_task
    # Task.cancel() was called; the task is in "cancelling" state or already done
    assert first_task.cancelling() > 0 or first_task.done()

    await w.stop_watching("agent-1")


async def test_stop_all_clears_all_tasks(tmp_path):
    t1 = tmp_path / "t1.jsonl"
    t2 = tmp_path / "t2.jsonl"
    t1.write_text("")
    t2.write_text("")

    w = TranscriptWatcher()
    w.start_watching("a1", str(t1))
    w.start_watching("a2", str(t2))
    await w.stop_all()

    assert w._tasks == {}


# ---------------------------------------------------------------------------
# Token accumulation
# ---------------------------------------------------------------------------


async def test_token_accumulation(tmp_path):
    """Lines already in the file should be processed during catch-up pass."""
    transcript = tmp_path / "tokens.jsonl"
    _write_jsonl(
        str(transcript),
        [
            _assistant_line("Hello", output_tokens=10),
            _assistant_line("World", output_tokens=20),
        ],
    )

    w = TranscriptWatcher()
    w.start_watching("agent-tok", str(transcript))

    # Give the catch-up pass time to finish
    await asyncio.sleep(0.3)
    await w.stop_watching("agent-tok")

    assert state_module.session_state.total_tokens == 30


async def test_token_accumulation_usage_lines(tmp_path):
    """Standalone usage lines should also contribute to total_tokens."""
    transcript = tmp_path / "usage.jsonl"
    _write_jsonl(
        str(transcript),
        [
            {"type": "usage", "output_tokens": 15, "input_tokens": 5},
            {"type": "usage", "output_tokens": 25, "input_tokens": 3},
        ],
    )

    w = TranscriptWatcher()
    w.start_watching("agent-usage", str(transcript))
    await asyncio.sleep(0.3)
    await w.stop_watching("agent-usage")

    assert state_module.session_state.total_tokens == 40


async def test_token_accumulation_zero_when_no_tokens(tmp_path):
    """Non-token lines should not corrupt total_tokens."""
    transcript = tmp_path / "notoken.jsonl"
    _write_jsonl(
        str(transcript),
        [
            {"type": "system", "content": "init"},
            {"type": "assistant", "message": {"content": []}},
        ],
    )

    w = TranscriptWatcher()
    w.start_watching("agent-zero", str(transcript))
    await asyncio.sleep(0.3)
    await w.stop_watching("agent-zero")

    assert state_module.session_state.total_tokens == 0


# ---------------------------------------------------------------------------
# Delayed file creation (file appears after watch starts)
# ---------------------------------------------------------------------------


async def test_watcher_handles_file_not_existing_yet(tmp_path):
    """start_watching before the file exists should still process lines once the file appears."""
    transcript = tmp_path / "delayed.jsonl"

    w = TranscriptWatcher()
    # File does NOT exist yet — watcher should wait
    w.start_watching("agent-delayed", str(transcript))

    # Small delay to let the loop enter the "wait for file" phase
    await asyncio.sleep(0.2)

    # Now create the file with content
    _write_jsonl(
        str(transcript),
        [_assistant_line("Late content", output_tokens=7)],
    )

    # Give the watcher time to detect the file and process lines
    await asyncio.sleep(0.8)
    await w.stop_watching("agent-delayed")

    assert state_module.session_state.total_tokens == 7


# ---------------------------------------------------------------------------
# Event callback (Phase 3 interface)
# ---------------------------------------------------------------------------


async def test_event_callback_is_called(tmp_path):
    """Registered event callbacks receive (agent_id, event) for each parsed line."""
    from sdd_dashboard.watcher.parser import TextOutputEvent

    received: list[tuple[str, object]] = []

    async def callback(agent_id: str, event: object) -> None:
        received.append((agent_id, event))

    transcript = tmp_path / "cb.jsonl"
    _write_jsonl(str(transcript), [_assistant_line("callback test", output_tokens=3)])

    w = TranscriptWatcher()
    w.set_event_callback(callback)
    w.start_watching("agent-cb", str(transcript))
    await asyncio.sleep(0.3)
    await w.stop_watching("agent-cb")

    assert len(received) >= 1
    agent_id, event = received[0]
    assert agent_id == "agent-cb"
    assert isinstance(event, TextOutputEvent)
    assert event.text == "callback test"


async def test_event_callback_exception_does_not_crash_watcher(tmp_path):
    """A raising callback must not bring down the watcher task."""

    async def bad_callback(agent_id: str, event: object) -> None:
        raise RuntimeError("boom")

    transcript = tmp_path / "bad_cb.jsonl"
    _write_jsonl(str(transcript), [_assistant_line("hi", output_tokens=1)])

    w = TranscriptWatcher()
    w.set_event_callback(bad_callback)
    w.start_watching("agent-bad", str(transcript))
    await asyncio.sleep(0.3)
    await w.stop_watching("agent-bad")

    # Tokens should still be accumulated even though the callback raised
    assert state_module.session_state.total_tokens == 1


# ---------------------------------------------------------------------------
# Malformed lines
# ---------------------------------------------------------------------------


async def test_malformed_lines_do_not_crash_watcher(tmp_path):
    """Bad JSON mixed with good lines should not stop processing."""
    transcript = tmp_path / "mixed.jsonl"
    with open(str(transcript), "w", encoding="utf-8") as fh:
        fh.write("{bad json\n")
        fh.write(json.dumps(_assistant_line("ok", output_tokens=5)) + "\n")
        fh.write("not json at all\n")
        fh.write(json.dumps({"type": "usage", "output_tokens": 3}) + "\n")

    w = TranscriptWatcher()
    w.start_watching("agent-mixed", str(transcript))
    await asyncio.sleep(0.3)
    await w.stop_watching("agent-mixed")

    # 5 (text) + 3 (usage) = 8 tokens from the valid lines
    assert state_module.session_state.total_tokens == 8


# ---------------------------------------------------------------------------
# Integration: hooks.py wires watcher correctly
# ---------------------------------------------------------------------------


async def test_hooks_start_triggers_watcher(tmp_path, client):
    """Posting a SubagentStart hook with a transcript_path should start a watcher task."""
    import sdd_dashboard.api.hooks as hooks_module

    # Replace the module-level watcher with a fresh one so we can inspect it
    original_watcher = hooks_module._watcher
    test_watcher = TranscriptWatcher()
    hooks_module._watcher = test_watcher

    transcript = tmp_path / "hook_test.jsonl"
    transcript.write_text("")

    try:
        resp = await client.post(
            "/api/hook",
            json={
                "hook_event_name": "SubagentStart",
                "agent_id": "hook-agent",
                "transcript_path": str(transcript),
            },
        )
        assert resp.status_code == 200
        assert "hook-agent" in test_watcher._tasks
    finally:
        await test_watcher.stop_all()
        hooks_module._watcher = original_watcher


async def test_hooks_stop_stops_watcher(tmp_path, client):
    """Posting SubagentStop should cancel the watcher task."""
    import sdd_dashboard.api.hooks as hooks_module

    original_watcher = hooks_module._watcher
    test_watcher = TranscriptWatcher()
    hooks_module._watcher = test_watcher

    transcript = tmp_path / "hook_stop.jsonl"
    transcript.write_text("")

    try:
        await client.post(
            "/api/hook",
            json={
                "hook_event_name": "SubagentStart",
                "agent_id": "hook-stop-agent",
                "transcript_path": str(transcript),
            },
        )
        assert "hook-stop-agent" in test_watcher._tasks

        await client.post(
            "/api/hook",
            json={
                "hook_event_name": "SubagentStop",
                "agent_id": "hook-stop-agent",
            },
        )
        # Task should be removed after stop
        assert "hook-stop-agent" not in test_watcher._tasks
    finally:
        await test_watcher.stop_all()
        hooks_module._watcher = original_watcher
