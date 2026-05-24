"""Unit tests for HookPayload validation (task 6.2)."""
import pytest
from pydantic import ValidationError

from sdd_dashboard.api.hooks import HookPayload


def test_valid_subagent_start_parses():
    payload = HookPayload(
        hook_event_name="SubagentStart",
        agent_id="abc",
        agent_type="sdd-explore",
        session_id="s1",
        transcript_path="/path/to/parent.jsonl",
    )
    assert payload.hook_event_name == "SubagentStart"
    assert payload.agent_id == "abc"
    assert payload.transcript_path == "/path/to/parent.jsonl"


def test_missing_agent_id_is_accepted():
    payload = HookPayload(hook_event_name="SubagentStart")
    assert payload.agent_id is None


def test_extra_unknown_fields_are_accepted():
    payload = HookPayload(
        hook_event_name="SubagentStart",
        agent_id="abc",
        unknown_future_field="some_value",
    )
    assert payload.hook_event_name == "SubagentStart"
    # Extra fields are tolerated (not rejected)


def test_missing_hook_event_name_raises_validation_error():
    with pytest.raises(ValidationError):
        HookPayload()  # type: ignore[call-arg]
