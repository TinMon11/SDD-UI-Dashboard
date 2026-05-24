"""Concurrency safety test — task 6.6."""
import asyncio

import pytest

import sdd_dashboard.state.session as state_module


pytestmark = pytest.mark.asyncio


async def test_concurrent_subagent_starts_no_corruption(client):
    """Two simultaneous SubagentStart events for different agent_ids must both register."""

    async def start(agent_id: str) -> None:
        await client.post(
            "/api/hook",
            json={
                "hook_event_name": "SubagentStart",
                "agent_id": agent_id,
                "agent_type": "sdd-apply",
                "session_id": "s1",
            },
        )

    await asyncio.gather(start("agent-1"), start("agent-2"))

    agents = state_module.session_state.agents
    assert "agent-1" in agents
    assert "agent-2" in agents
    assert agents["agent-1"].status.value == "running"
    assert agents["agent-2"].status.value == "running"
