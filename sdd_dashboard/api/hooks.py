import logging
import time
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

import sdd_dashboard.state.session as _state_module
from sdd_dashboard.state.session import AgentState, AgentStatus
from sdd_dashboard.watcher.transcript import watcher as _watcher
from sdd_dashboard.ws.manager import manager as _ws_manager

logger = logging.getLogger(__name__)


class HookPayload(BaseModel):
    hook_event_name: str
    session_id: str | None = None
    agent_id: str | None = None
    agent_type: str | None = None
    transcript_path: str | None = None          # present in SubagentStart
    agent_transcript_path: str | None = None    # present in SubagentStop
    cwd: str | None = None
    model_config = ConfigDict(extra="allow")    # tolerate unknown fields from future Claude versions


async def _handle_start(payload: HookPayload) -> None:
    """Register a new agent (or overwrite an existing one) with status=running."""
    # Detect session change
    new_session_id = payload.session_id or ""
    async with _state_module.state_lock:
        known_session_id = _state_module.session_state.current_session_id

    if new_session_id and known_session_id and new_session_id != known_session_id:
        # New Claude Code session detected — reset all state
        async with _state_module.state_lock:
            project_name = ""
            if payload.cwd:
                from pathlib import Path
                project_name = Path(payload.cwd).name
            _state_module.session_state = _state_module.SessionState(
                current_session_id=new_session_id,
                project_name=project_name,
            )
        await _watcher.stop_all()
        await _ws_manager.broadcast_hook_event("session_reset", {"project_name": project_name})
        # Continue to register the new agent below
    elif not known_session_id and new_session_id:
        # First agent ever — set session info
        async with _state_module.state_lock:
            _state_module.session_state.current_session_id = new_session_id
            if payload.cwd and not _state_module.session_state.project_name:
                from pathlib import Path
                _state_module.session_state.project_name = Path(payload.cwd).name

    agent_id = payload.agent_id
    if not agent_id:
        agent_id = str(uuid.uuid4())
        logger.warning(
            "SubagentStart payload missing agent_id — generated fallback UUID: %s",
            agent_id,
        )

    agent_type = payload.agent_type or "unknown"
    session_id = payload.session_id or ""

    transcript_path: str | None = payload.transcript_path

    new_state = AgentState(
        agent_id=agent_id,
        agent_type=agent_type,
        session_id=session_id,
        status=AgentStatus.running,
        transcript_path=transcript_path,
        started_at=time.time(),
    )

    # Always dereference via module so tests can replace the singleton
    async with _state_module.state_lock:
        if agent_id in _state_module.session_state.agents:
            logger.warning(
                "Duplicate SubagentStart for agent_id=%s — overwriting existing entry",
                agent_id,
            )
        _state_module.session_state.agents[agent_id] = new_state
        if _state_module.session_state.started_at is None:
            _state_module.session_state.started_at = time.time()

    # Start watching the transcript file if a path was provided.
    # The watcher is module-level; tests can replace _watcher with a stub.
    if transcript_path:
        _watcher.start_watching(agent_id, transcript_path)

    await _ws_manager.broadcast_hook_event(
        "agent_start",
        {
            "agent_id": agent_id,
            "agent_type": agent_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


async def _handle_stop(payload: HookPayload) -> None:
    """Mark an agent as completed. Uses best-effort matching if agent_id is absent."""
    agent_id = payload.agent_id

    if not agent_id:
        logger.warning(
            "SubagentStop payload missing agent_id — no state mutation performed"
        )
        return

    agent_transcript_path: str | None = payload.agent_transcript_path

    # resolved_id is the id we actually use to stop the watcher; it may
    # differ from agent_id when the fallback path matches a different key.
    resolved_id: str = agent_id

    # Always dereference via module so tests can replace the singleton
    async with _state_module.state_lock:
        agent = _state_module.session_state.agents.get(agent_id)

        if agent is None:
            # Best-effort fallback: match by session_id + agent_type (first running match)
            session_id = payload.session_id or ""
            agent_type = payload.agent_type or ""
            matched_id: str | None = None
            for aid, a in _state_module.session_state.agents.items():
                if (
                    a.status == AgentStatus.running
                    and a.session_id == session_id
                    and a.agent_type == agent_type
                ):
                    matched_id = aid
                    break

            if matched_id is None:
                logger.warning(
                    "SubagentStop for unknown agent_id=%s — no matching agent found, ignoring",
                    agent_id,
                )
                return

            logger.warning(
                "SubagentStop agent_id=%s not found — matched via session_id+agent_type to %s",
                agent_id,
                matched_id,
            )
            agent = _state_module.session_state.agents[matched_id]
            resolved_id = matched_id

        agent.status = AgentStatus.completed
        agent.stopped_at = time.time()
        agent.agent_transcript_path = agent_transcript_path
        _stop_total_tokens = _state_module.session_state.total_tokens
        _stop_started_at = _state_module.session_state.started_at

    # Stop watching the transcript — done outside the lock to avoid holding it
    # longer than necessary (stop_watching is async but non-blocking in practice).
    await _watcher.stop_watching(resolved_id)

    _elapsed = (
        round(time.time() - _stop_started_at, 2)
        if _stop_started_at is not None
        else 0.0
    )
    await _ws_manager.broadcast_hook_event(
        "agent_stop",
        {
            "agent_id": resolved_id,
            "tokens": _stop_total_tokens,
            "elapsed_seconds": _elapsed,
        },
    )


router = APIRouter()


@router.post("/api/hook")
async def handle_hook(payload: HookPayload) -> dict:
    """Receive a Claude Code HTTP hook and dispatch to the appropriate handler."""
    event = payload.hook_event_name

    if event == "SubagentStart":
        await _handle_start(payload)
    elif event == "SubagentStop":
        await _handle_stop(payload)
    else:
        logger.warning("Unknown hook_event_name=%r — ignoring", event)

    return {"status": "ok"}
