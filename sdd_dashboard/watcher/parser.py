"""JSONL transcript line parser.

Each line in a Claude Code transcript is a JSON object.  This module converts
raw text lines into typed event dataclasses.  Any line that cannot be parsed
(bad JSON, missing required fields, unknown type) returns ``None`` — the caller
is never expected to handle exceptions from ``parse_line``.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Union

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Typed event dataclasses
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class TextOutputEvent:
    """Extracted text from an ``assistant`` message."""

    text: str
    output_tokens: int = 0


@dataclass(frozen=True)
class ToolUseEvent:
    """A tool-use block inside an ``assistant`` message."""

    tool_name: str
    tool_input: dict  # type: ignore[type-arg]


@dataclass(frozen=True)
class ToolResultEvent:
    """A ``tool_result`` message (user turn returning tool output)."""

    tool_use_id: str
    content: str


@dataclass(frozen=True)
class UsageUpdateEvent:
    """Standalone usage accounting row (e.g. ``type == "usage"`` lines)."""

    output_tokens: int
    input_tokens: int = 0


@dataclass(frozen=True)
class PromptEvent:
    """The initial user prompt sent to a subagent (first ``user`` message)."""

    text: str


# Union alias used throughout the package
TranscriptEvent = Union[TextOutputEvent, ToolUseEvent, ToolResultEvent, UsageUpdateEvent, PromptEvent]


# ---------------------------------------------------------------------------
# Public parser
# ---------------------------------------------------------------------------


def parse_line_multi(line: str) -> list[TranscriptEvent]:
    """Like ``parse_line`` but returns ALL events found in a single JSONL line.

    An assistant message may contain both a text block and one or more tool_use
    blocks.  ``parse_line`` returns only the first; this function returns all of
    them so callers that need full fidelity (e.g. the transcript watcher) can
    process every event.

    Never raises — all exceptions are swallowed identically to ``parse_line``.
    """
    stripped = line.strip()
    if not stripped:
        return []

    try:
        obj: dict = json.loads(stripped)  # type: ignore[type-arg]
    except (json.JSONDecodeError, ValueError) as exc:
        logger.debug("parse_line_multi: invalid JSON — %s | line=%r", exc, line[:120])
        return []

    if not isinstance(obj, dict):
        return []

    msg_type: str | None = obj.get("type")

    try:
        if msg_type == "assistant":
            return _parse_assistant_multi(obj)
        if msg_type == "user":
            event = _parse_user(obj)
            return [event] if event is not None else []
        if msg_type == "tool_result":
            event = _parse_tool_result(obj)
            return [event] if event is not None else []
        if msg_type == "usage":
            event = _parse_usage(obj)
            return [event] if event is not None else []
    except Exception as exc:  # noqa: BLE001
        logger.debug("parse_line_multi: unexpected error processing type=%r — %s", msg_type, exc)

    return []


def parse_line(line: str) -> TranscriptEvent | None:
    """Parse a single JSONL line and return a typed event, or ``None``.

    Never raises — all exceptions are swallowed and logged at DEBUG level so
    a single bad line cannot take down the watcher loop.
    """
    stripped = line.strip()
    if not stripped:
        return None

    try:
        obj: dict = json.loads(stripped)  # type: ignore[type-arg]
    except (json.JSONDecodeError, ValueError) as exc:
        logger.debug("parse_line: invalid JSON — %s | line=%r", exc, line[:120])
        return None

    if not isinstance(obj, dict):
        logger.debug("parse_line: top-level value is not a dict — %r", type(obj))
        return None

    msg_type: str | None = obj.get("type")

    try:
        if msg_type == "user":
            return _parse_user(obj)
        if msg_type == "assistant":
            return _parse_assistant(obj)
        if msg_type == "tool_result":
            return _parse_tool_result(obj)
        if msg_type == "usage":
            return _parse_usage(obj)
    except Exception as exc:  # noqa: BLE001
        logger.debug("parse_line: unexpected error processing type=%r — %s", msg_type, exc)
        return None

    # Unknown or unsupported type — not an error, just silently skip
    return None


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _parse_assistant(obj: dict) -> TranscriptEvent | None:  # type: ignore[type-arg]
    """Handle ``type == "assistant"`` messages.

    An assistant message may contain:
    - ``content[]`` with ``type == "text"`` blocks → ``TextOutputEvent``
    - ``content[]`` with ``type == "tool_use"`` blocks → ``ToolUseEvent``

    When BOTH text and tool_use are present in the same message, text takes
    priority and is returned first.  Tool-use blocks are not returned from this
    call (the loop processes one event per line; future enhancement could yield
    multiple events, but for now the first meaningful block wins).

    Token usage is extracted from ``usage.output_tokens`` when present.
    """
    message: dict | None = obj.get("message")  # type: ignore[type-arg]
    if not isinstance(message, dict):
        # Some lines may place content directly on obj
        message = obj

    content = message.get("content") or []
    if not isinstance(content, list):
        content = []

    usage: dict = message.get("usage") or {}  # type: ignore[type-arg]
    output_tokens: int = int(usage.get("output_tokens") or 0)

    # Scan content blocks
    for block in content:
        if not isinstance(block, dict):
            continue
        block_type = block.get("type")

        if block_type == "text":
            text = block.get("text") or ""
            return TextOutputEvent(text=str(text), output_tokens=output_tokens)

        if block_type == "tool_use":
            tool_name = str(block.get("name") or "")
            tool_input: dict = block.get("input") or {}  # type: ignore[type-arg]
            if not isinstance(tool_input, dict):
                tool_input = {}
            return ToolUseEvent(tool_name=tool_name, tool_input=tool_input)

    # Assistant message with no recognised content blocks
    # Still emit a TextOutputEvent with empty text so token accounting works
    if output_tokens:
        return TextOutputEvent(text="", output_tokens=output_tokens)

    return None


def _parse_user(obj: dict) -> PromptEvent | None:  # type: ignore[type-arg]
    """Handle ``type == "user"`` messages — extract the initial prompt text."""
    message: dict = obj.get("message") or obj  # type: ignore[type-arg]
    if not isinstance(message, dict):
        return None

    content = message.get("content") or []
    if isinstance(content, str):
        text = content.strip()
        return PromptEvent(text=text) if text else None

    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                text = str(block.get("text") or "").strip()
                if text:
                    return PromptEvent(text=text)

    return None


def _parse_tool_result(obj: dict) -> ToolResultEvent | None:  # type: ignore[type-arg]
    """Handle ``type == "tool_result"`` messages."""
    # Tool result may be nested under a ``message`` key or be flat
    message: dict = obj.get("message") or obj  # type: ignore[type-arg]
    if not isinstance(message, dict):
        message = obj

    tool_use_id = str(message.get("tool_use_id") or obj.get("tool_use_id") or "")

    raw_content = message.get("content") or obj.get("content") or ""
    if isinstance(raw_content, list):
        # Extract text from content array if present
        parts = [
            block.get("text", "")
            for block in raw_content
            if isinstance(block, dict) and block.get("type") == "text"
        ]
        content = " ".join(parts)
    else:
        content = str(raw_content)

    return ToolResultEvent(tool_use_id=tool_use_id, content=content)


def _parse_usage(obj: dict) -> UsageUpdateEvent | None:  # type: ignore[type-arg]
    """Handle standalone ``type == "usage"`` accounting lines."""
    output_tokens = int(obj.get("output_tokens") or 0)
    input_tokens = int(obj.get("input_tokens") or 0)
    return UsageUpdateEvent(output_tokens=output_tokens, input_tokens=input_tokens)


def _parse_assistant_multi(obj: dict) -> list[TranscriptEvent]:  # type: ignore[type-arg]
    """Handle ``type == "assistant"`` messages returning ALL events.

    Unlike ``_parse_assistant``, this collects every text block and every
    tool_use block found in the content array, so callers receive both a
    ``TextOutputEvent`` and any ``ToolUseEvent`` entries from the same turn.
    """
    message: dict | None = obj.get("message")  # type: ignore[type-arg]
    if not isinstance(message, dict):
        message = obj

    content = message.get("content") or []
    if not isinstance(content, list):
        content = []

    usage: dict = message.get("usage") or {}  # type: ignore[type-arg]
    output_tokens: int = int(usage.get("output_tokens") or 0)

    events: list[TranscriptEvent] = []
    text_seen = False

    for block in content:
        if not isinstance(block, dict):
            continue
        block_type = block.get("type")

        if block_type == "text" and not text_seen:
            text = block.get("text") or ""
            events.append(TextOutputEvent(text=str(text), output_tokens=output_tokens))
            text_seen = True

        elif block_type == "tool_use":
            tool_name = str(block.get("name") or "")
            tool_input: dict = block.get("input") or {}  # type: ignore[type-arg]
            if not isinstance(tool_input, dict):
                tool_input = {}
            events.append(ToolUseEvent(tool_name=tool_name, tool_input=tool_input))

    if not events and output_tokens:
        events.append(TextOutputEvent(text="", output_tokens=output_tokens))

    return events
