"""Unit tests for sdd_dashboard.watcher.parser (Phase 2)."""
import json

import pytest

from sdd_dashboard.watcher.parser import (
    TextOutputEvent,
    ToolResultEvent,
    ToolUseEvent,
    UsageUpdateEvent,
    parse_line,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _assistant(content: list, usage: dict | None = None) -> str:
    msg: dict = {"content": content}
    if usage:
        msg["usage"] = usage
    return json.dumps({"type": "assistant", "message": msg})


def _tool_result(tool_use_id: str, content: str) -> str:
    return json.dumps(
        {"type": "tool_result", "message": {"tool_use_id": tool_use_id, "content": content}}
    )


def _usage_line(output_tokens: int, input_tokens: int = 0) -> str:
    return json.dumps(
        {"type": "usage", "output_tokens": output_tokens, "input_tokens": input_tokens}
    )


# ---------------------------------------------------------------------------
# Text output events
# ---------------------------------------------------------------------------


def test_parse_assistant_text_returns_text_event():
    line = _assistant([{"type": "text", "text": "Hello world"}])
    event = parse_line(line)
    assert isinstance(event, TextOutputEvent)
    assert event.text == "Hello world"
    assert event.output_tokens == 0


def test_parse_assistant_text_with_usage():
    line = _assistant(
        [{"type": "text", "text": "Response"}],
        usage={"output_tokens": 42, "input_tokens": 10},
    )
    event = parse_line(line)
    assert isinstance(event, TextOutputEvent)
    assert event.text == "Response"
    assert event.output_tokens == 42


def test_parse_assistant_empty_text_block():
    line = _assistant([{"type": "text", "text": ""}])
    event = parse_line(line)
    assert isinstance(event, TextOutputEvent)
    assert event.text == ""


def test_parse_assistant_text_takes_precedence_over_tool_use():
    """When text and tool_use both appear, the first matching block is returned."""
    line = _assistant(
        [
            {"type": "text", "text": "Here is a tool call"},
            {"type": "tool_use", "name": "bash", "input": {}},
        ]
    )
    event = parse_line(line)
    # text block comes first in the list → TextOutputEvent expected
    assert isinstance(event, TextOutputEvent)


# ---------------------------------------------------------------------------
# Tool use events
# ---------------------------------------------------------------------------


def test_parse_assistant_tool_use():
    line = _assistant(
        [{"type": "tool_use", "name": "bash", "input": {"command": "ls"}}]
    )
    event = parse_line(line)
    assert isinstance(event, ToolUseEvent)
    assert event.tool_name == "bash"
    assert event.tool_input == {"command": "ls"}


def test_parse_assistant_tool_use_empty_input():
    line = _assistant([{"type": "tool_use", "name": "some_tool", "input": {}}])
    event = parse_line(line)
    assert isinstance(event, ToolUseEvent)
    assert event.tool_input == {}


def test_parse_assistant_tool_use_missing_input_defaults_to_empty_dict():
    line = json.dumps(
        {
            "type": "assistant",
            "message": {
                "content": [{"type": "tool_use", "name": "my_tool"}]
            },
        }
    )
    event = parse_line(line)
    assert isinstance(event, ToolUseEvent)
    assert event.tool_input == {}


# ---------------------------------------------------------------------------
# Tool result events
# ---------------------------------------------------------------------------


def test_parse_tool_result_basic():
    line = _tool_result("tu-123", "command output here")
    event = parse_line(line)
    assert isinstance(event, ToolResultEvent)
    assert event.tool_use_id == "tu-123"
    assert event.content == "command output here"


def test_parse_tool_result_content_array():
    """Content as an array of text blocks should be joined."""
    line = json.dumps(
        {
            "type": "tool_result",
            "message": {
                "tool_use_id": "tu-456",
                "content": [
                    {"type": "text", "text": "first"},
                    {"type": "text", "text": "second"},
                ],
            },
        }
    )
    event = parse_line(line)
    assert isinstance(event, ToolResultEvent)
    assert "first" in event.content
    assert "second" in event.content


def test_parse_tool_result_missing_id():
    """Missing tool_use_id should still produce an event (empty string id)."""
    line = json.dumps({"type": "tool_result", "message": {"content": "ok"}})
    event = parse_line(line)
    assert isinstance(event, ToolResultEvent)
    assert event.tool_use_id == ""


# ---------------------------------------------------------------------------
# Usage update events
# ---------------------------------------------------------------------------


def test_parse_usage_update():
    line = _usage_line(output_tokens=100, input_tokens=50)
    event = parse_line(line)
    assert isinstance(event, UsageUpdateEvent)
    assert event.output_tokens == 100
    assert event.input_tokens == 50


def test_parse_usage_update_output_only():
    line = _usage_line(output_tokens=77)
    event = parse_line(line)
    assert isinstance(event, UsageUpdateEvent)
    assert event.output_tokens == 77
    assert event.input_tokens == 0


# ---------------------------------------------------------------------------
# Malformed / edge-case lines
# ---------------------------------------------------------------------------


def test_parse_malformed_json_returns_none():
    assert parse_line("{not valid json}") is None


def test_parse_empty_line_returns_none():
    assert parse_line("") is None


def test_parse_whitespace_only_returns_none():
    assert parse_line("   \n\t  ") is None


def test_parse_partial_line_returns_none():
    assert parse_line('{"type": "assistant"') is None


def test_parse_unknown_type_returns_none():
    line = json.dumps({"type": "system", "content": "something"})
    assert parse_line(line) is None


def test_parse_non_dict_json_returns_none():
    assert parse_line("[1, 2, 3]") is None
    assert parse_line('"just a string"') is None
    assert parse_line("42") is None


def test_parse_assistant_no_content_blocks_with_tokens():
    """Assistant message with no content blocks but with usage → TextOutputEvent."""
    line = json.dumps(
        {
            "type": "assistant",
            "message": {"content": [], "usage": {"output_tokens": 5}},
        }
    )
    event = parse_line(line)
    assert isinstance(event, TextOutputEvent)
    assert event.output_tokens == 5
    assert event.text == ""


def test_parse_assistant_no_content_no_tokens_returns_none():
    """Assistant message with empty content and no tokens → None."""
    line = json.dumps({"type": "assistant", "message": {"content": []}})
    assert parse_line(line) is None


def test_parse_never_raises_on_unexpected_structure():
    """No matter how weird the structure, parse_line must not raise."""
    weird_inputs = [
        json.dumps({"type": "assistant", "message": None}),
        json.dumps({"type": "assistant", "message": {"content": None}}),
        json.dumps({"type": "tool_result", "message": None}),
        json.dumps({"type": "usage"}),  # missing keys
        json.dumps({"type": "assistant", "message": {"content": [None, 42, "str"]}}),
    ]
    for raw in weird_inputs:
        result = parse_line(raw)  # must not raise
        assert result is None or result is not None  # just ensuring no exception
