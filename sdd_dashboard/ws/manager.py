"""WebSocket connection manager and /ws endpoint.

``ConnectionManager`` is a module-level singleton that:
- Maintains the pool of active WebSocket connections.
- Sends a session snapshot to each client on connect.
- Broadcasts typed messages to all clients when the transcript watcher fires
  an event or when hook handlers report agent lifecycle changes.

Usage (wired in main.py startup)::

    watcher.set_event_callback(manager.handle_watcher_event)
"""

from __future__ import annotations

import asyncio
import json
import logging
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

import sdd_dashboard.state.session as _state_module
from sdd_dashboard.state.session import state_lock, session_state
from sdd_dashboard.watcher.parser import (
    PromptEvent,
    TextOutputEvent,
    ToolUseEvent,
    TranscriptEvent,
    UsageUpdateEvent,
)

logger = logging.getLogger(__name__)


def _format_tool_call(event: ToolUseEvent) -> str:
    """Format a tool call as 'ToolName(key_arg)' for display."""
    inp = event.tool_input or {}
    for key in ("file_path", "command", "pattern", "query", "description", "url", "path"):
        if key in inp:
            val = str(inp[key])[:120]
            return f"  {event.tool_name}({val})"
    return f"  {event.tool_name}()"


class ConnectionManager:
    """Manage all active WebSocket connections and message broadcasting."""

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        """Accept a new WebSocket and send the current session snapshot."""
        await websocket.accept()
        self._connections.add(websocket)
        logger.debug("ws: client connected — pool size=%d", len(self._connections))

        async with state_lock:
            snapshot = session_state.model_dump()

        await self._send_safe(websocket, {"type": "session_snapshot", **snapshot})

    def disconnect(self, websocket: WebSocket) -> None:
        """Remove a WebSocket from the connection pool (sync — no await needed)."""
        self._connections.discard(websocket)
        logger.debug("ws: client disconnected — pool size=%d", len(self._connections))

    async def _broadcast(self, message: dict) -> None:
        """Send a message to every connected client.

        Iterates a snapshot of the pool so late mutations during iteration are
        safe.  Each send is guarded by a 5-second timeout; failed or timed-out
        connections are silently discarded.
        """
        if not self._connections:
            return

        dead: set[WebSocket] = set()
        payload = json.dumps(message)

        for ws in self._connections.copy():
            try:
                await asyncio.wait_for(ws.send_text(payload), timeout=5.0)
            except Exception:
                dead.add(ws)

        for ws in dead:
            self._connections.discard(ws)

    async def _send_safe(self, websocket: WebSocket, message: dict) -> None:
        """Send a message to a single client, discarding it on failure."""
        try:
            await asyncio.wait_for(
                websocket.send_text(json.dumps(message)), timeout=5.0
            )
        except Exception:
            self._connections.discard(websocket)

    async def handle_watcher_event(self, agent_id: str, event: TranscriptEvent) -> None:
        """Translate a parsed transcript event into a typed WebSocket message.

        Dispatches by isinstance:
        - ``TextOutputEvent``  → ``agent_output``
        - ``UsageUpdateEvent`` → ``session_update``
        - All other types     → no-op (ToolUseEvent, ToolResultEvent)
        """
        if isinstance(event, TextOutputEvent):
            async with state_lock:
                started_at = _state_module.session_state.started_at

            elapsed = round(time.time() - started_at, 2) if started_at is not None else 0.0

            await self._broadcast(
                {
                    "type": "agent_output",
                    "agent_id": agent_id,
                    "content": event.text,
                    "tokens": event.output_tokens,
                    "elapsed_seconds": elapsed,
                }
            )

        elif isinstance(event, UsageUpdateEvent):
            async with state_lock:
                total_tokens = _state_module.session_state.total_tokens
                started_at = _state_module.session_state.started_at

            elapsed = round(time.time() - started_at, 2) if started_at is not None else 0.0

            await self._broadcast(
                {
                    "type": "session_update",
                    "total_tokens": total_tokens,
                    "elapsed_seconds": elapsed,
                }
            )

        elif isinstance(event, ToolUseEvent):
            async with state_lock:
                agent = _state_module.session_state.agents.get(agent_id)
                started_at = _state_module.session_state.started_at
            elapsed = round(time.time() - started_at, 2) if started_at is not None else 0.0
            is_orch = agent is not None and "orchestrator" in (agent.agent_type or "").lower()

            if is_orch and event.tool_name == "Agent":
                # Orchestrator dispatching a subagent — show label + prompt preview
                description = str(event.tool_input.get("description", ""))[:120]
                subagent_type = str(event.tool_input.get("subagent_type", "agent"))
                prompt_preview = (
                    str(event.tool_input.get("prompt", ""))
                    .replace("\n", " ")
                    .strip()[:250]
                )
                content = f"→ Sending to {subagent_type}: {description}"
                if prompt_preview:
                    content = f"{content}\n▸ {prompt_preview}"
                await self._broadcast({
                    "type": "agent_output",
                    "agent_id": agent_id,
                    "content": content,
                    "tokens": 0,
                    "elapsed_seconds": elapsed,
                })
            else:
                # Non-orchestrator tool call — send as agent_tool
                await self._broadcast({
                    "type": "agent_tool",
                    "agent_id": agent_id,
                    "tool": _format_tool_call(event),
                })

        elif isinstance(event, PromptEvent):
            async with state_lock:
                agent = _state_module.session_state.agents.get(agent_id)
            if agent is not None:
                is_orch = "orchestrator" in (agent.agent_type or "").lower()
                if not is_orch and event.text:
                    await self._broadcast({
                        "type": "agent_output",
                        "agent_id": agent_id,
                        "content": f"▸ {event.text[:150]}{'...' if len(event.text) > 150 else ''}",
                        "tokens": 0,
                        "elapsed_seconds": 0,
                    })

        # ToolResultEvent is intentionally ignored.

    async def broadcast_hook_event(self, event_type: str, data: dict) -> None:
        """Broadcast a lifecycle event originating from hooks.py."""
        await self._broadcast({"type": event_type, **data})


# ---------------------------------------------------------------------------
# Module-level singleton — imported by main.py and hooks.py
# ---------------------------------------------------------------------------

manager = ConnectionManager()

# ---------------------------------------------------------------------------
# WebSocket router — included in the FastAPI app by main.py
# ---------------------------------------------------------------------------

router = APIRouter()


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            # Block until the client sends a message or disconnects.
            # We do not act on incoming messages, but this loop is necessary
            # for WebSocketDisconnect to be raised on client close.
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
