"""Integration tests for GET /api/session (task 6.5)."""
import pytest


pytestmark = pytest.mark.asyncio


async def test_empty_session_returns_200_not_404(client):
    resp = await client.get("/api/session")
    assert resp.status_code == 200
    body = resp.json()
    assert body["agents"] == {}
    assert body["total_tokens"] == 0
    assert body["started_at"] is None


async def test_session_reflects_start_and_stop(client):
    # Register agent abc
    await client.post(
        "/api/hook",
        json={
            "hook_event_name": "SubagentStart",
            "agent_id": "abc",
            "agent_type": "sdd-explore",
            "session_id": "s1",
        },
    )
    # Register agent def
    await client.post(
        "/api/hook",
        json={
            "hook_event_name": "SubagentStart",
            "agent_id": "def",
            "agent_type": "sdd-spec",
            "session_id": "s1",
        },
    )
    # Stop def
    await client.post(
        "/api/hook",
        json={
            "hook_event_name": "SubagentStop",
            "agent_id": "def",
            "agent_transcript_path": "/path/def.jsonl",
        },
    )

    resp = await client.get("/api/session")
    assert resp.status_code == 200
    body = resp.json()

    assert body["agents"]["abc"]["status"] == "running"
    assert body["agents"]["def"]["status"] == "completed"
    assert body["agents"]["def"]["agent_transcript_path"] == "/path/def.jsonl"
    assert body["started_at"] is not None
