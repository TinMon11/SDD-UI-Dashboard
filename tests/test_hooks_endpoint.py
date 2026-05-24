"""Integration tests for POST /api/hook (task 6.4)."""
import pytest
import pytest_asyncio

import sdd_dashboard.state.session as state_module


pytestmark = pytest.mark.asyncio


async def test_valid_subagent_start(client):
    resp = await client.post(
        "/api/hook",
        json={
            "hook_event_name": "SubagentStart",
            "agent_id": "abc",
            "agent_type": "sdd-explore",
            "session_id": "s1",
            "transcript_path": "/path/to/parent.jsonl",
        },
    )
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    assert "abc" in state_module.session_state.agents
    assert state_module.session_state.agents["abc"].status.value == "running"


async def test_duplicate_subagent_start_is_idempotent(client):
    payload = {
        "hook_event_name": "SubagentStart",
        "agent_id": "abc",
        "agent_type": "sdd-explore",
        "session_id": "s1",
    }
    await client.post("/api/hook", json=payload)
    resp = await client.post("/api/hook", json=payload)
    assert resp.status_code == 200
    # Still exactly one entry — overwritten silently
    assert len(state_module.session_state.agents) == 1


async def test_subagent_start_without_agent_id_gets_uuid(client):
    resp = await client.post(
        "/api/hook",
        json={"hook_event_name": "SubagentStart", "agent_type": "sdd-spec"},
    )
    assert resp.status_code == 200
    # A UUID was generated — exactly one agent should be registered
    assert len(state_module.session_state.agents) == 1
    agent = next(iter(state_module.session_state.agents.values()))
    assert len(agent.agent_id) == 36  # UUID4 format


async def test_subagent_stop_marks_agent_completed(client):
    # Register agent first
    await client.post(
        "/api/hook",
        json={"hook_event_name": "SubagentStart", "agent_id": "abc", "session_id": "s1"},
    )
    # Now stop it
    resp = await client.post(
        "/api/hook",
        json={
            "hook_event_name": "SubagentStop",
            "agent_id": "abc",
            "agent_transcript_path": "/path/to/abc.jsonl",
        },
    )
    assert resp.status_code == 200
    agent = state_module.session_state.agents["abc"]
    assert agent.status.value == "completed"
    assert agent.agent_transcript_path == "/path/to/abc.jsonl"
    assert agent.stopped_at is not None


async def test_subagent_stop_for_unknown_agent_returns_200(client):
    resp = await client.post(
        "/api/hook",
        json={"hook_event_name": "SubagentStop", "agent_id": "xyz"},
    )
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
    # No state mutation — agents still empty
    assert state_module.session_state.agents == {}


async def test_subagent_stop_without_agent_id_returns_200_no_mutation(client):
    # Register one agent first
    await client.post(
        "/api/hook",
        json={"hook_event_name": "SubagentStart", "agent_id": "abc"},
    )
    resp = await client.post(
        "/api/hook",
        json={"hook_event_name": "SubagentStop"},  # no agent_id
    )
    assert resp.status_code == 200
    # Original agent unchanged — still running
    assert state_module.session_state.agents["abc"].status.value == "running"


async def test_non_json_body_returns_422(client):
    resp = await client.post(
        "/api/hook",
        content=b"not-json-at-all",
        headers={"Content-Type": "application/json"},
    )
    assert resp.status_code == 422
