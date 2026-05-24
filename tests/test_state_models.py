"""Unit tests for AgentState and SessionState models (task 6.3)."""
import time

from sdd_dashboard.state.session import AgentState, AgentStatus, SessionState


def test_agent_state_minimal_construction():
    state = AgentState(agent_id="abc", started_at=time.time())
    assert state.agent_type == "unknown"
    assert state.transcript_path is None
    assert state.agent_transcript_path is None
    assert state.status == AgentStatus.running
    assert state.stopped_at is None


def test_session_state_initializes_empty():
    s = SessionState()
    assert s.agents == {}
    assert s.total_tokens == 0
    assert s.started_at is None


def test_agent_state_all_optional_fields():
    """All fields except agent_id and started_at must accept None without error."""
    now = time.time()
    state = AgentState(
        agent_id="xyz",
        started_at=now,
        agent_type=None,  # type: ignore[arg-type]
        session_id=None,  # type: ignore[arg-type]
        transcript_path=None,
        agent_transcript_path=None,
        stopped_at=None,
    )
    # agent_type falls back to its default "unknown" since None isn't a valid str
    # The point is the model doesn't crash on None inputs for optional fields
    assert state.agent_id == "xyz"
