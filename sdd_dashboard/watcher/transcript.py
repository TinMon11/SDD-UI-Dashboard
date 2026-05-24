"""Per-agent transcript watcher.

``TranscriptWatcher`` manages one asyncio task per agent.  Each task tails
the agent's JSONL transcript file using ``watchfiles``, parses every new line,
and updates the shared session state (token accumulator + elapsed time).

Phase 3 (WebSocket broadcasting) can register an event callback via
``set_event_callback``.  The callback receives ``(agent_id, event)`` tuples
for every parsed ``TranscriptEvent``.

Design constraints:
- Pure asyncio — no threads (consistent with FastAPI async runtime)
- Graceful on missing files — waits until the file exists before tailing
- ``stop_watching`` cancels the task and awaits it silently
"""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

import sdd_dashboard.state.session as _state_module
from sdd_dashboard.watcher.parser import (
    TextOutputEvent,
    TranscriptEvent,
    UsageUpdateEvent,
    parse_line,
)

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

# Type alias for the optional Phase-3 callback
EventCallback = Callable[["str", TranscriptEvent], Awaitable[None]]

# How long to wait (seconds) between polls when the transcript file doesn't exist yet
_FILE_WAIT_INTERVAL = 0.5

# How long to sleep between polling rounds when using the fallback tail loop
_POLL_INTERVAL = 0.1


class TranscriptWatcher:
    """Manage per-agent transcript tailing tasks.

    Usage::

        watcher = TranscriptWatcher()
        watcher.start_watching("agent-123", "/path/to/transcript.jsonl")
        # ... later ...
        await watcher.stop_watching("agent-123")
    """

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task] = {}  # type: ignore[type-arg]
        self._event_callback: EventCallback | None = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def set_event_callback(self, callback: EventCallback) -> None:
        """Register a coroutine called for each parsed event.

        Phase 3 uses this to push events over WebSockets.  The callback
        signature is ``async def cb(agent_id: str, event: TranscriptEvent)``.
        """
        self._event_callback = callback

    def start_watching(self, agent_id: str, transcript_path: str) -> None:
        """Spawn an asyncio task that tails *transcript_path* for *agent_id*.

        If a task already exists for this agent it is cancelled first so there
        is at most one watcher per agent at any time.
        """
        if agent_id in self._tasks:
            logger.warning(
                "start_watching: agent_id=%s already being watched — replacing task",
                agent_id,
            )
            self._tasks[agent_id].cancel()

        task = asyncio.create_task(
            self._tail(agent_id, transcript_path),
            name=f"watcher-{agent_id}",
        )
        self._tasks[agent_id] = task
        logger.debug("start_watching: started task for agent_id=%s path=%s", agent_id, transcript_path)

    async def stop_watching(self, agent_id: str) -> None:
        """Cancel the watcher task for *agent_id* and await its completion."""
        task = self._tasks.pop(agent_id, None)
        if task is None:
            logger.debug("stop_watching: no active task for agent_id=%s", agent_id)
            return
        task.cancel()
        try:
            await task
        except (asyncio.CancelledError, Exception):
            pass
        logger.debug("stop_watching: task cancelled for agent_id=%s", agent_id)

    async def stop_all(self) -> None:
        """Cancel all active watcher tasks (called during app shutdown)."""
        agent_ids = list(self._tasks.keys())
        for agent_id in agent_ids:
            await self.stop_watching(agent_id)

    # ------------------------------------------------------------------
    # Internal tailing logic
    # ------------------------------------------------------------------

    async def _tail(self, agent_id: str, transcript_path: str) -> None:
        """Tail *transcript_path* until cancelled.

        Strategy:
        1. Wait for the file to appear (it may be created after the hook fires).
        2. Read all existing content line-by-line (catch-up pass).
        3. Use ``watchfiles.awatch`` to receive change notifications and read
           any new lines appended since the last read position.

        Falls back to a simple asyncio poll loop if ``watchfiles`` is not
        available (useful in test environments).
        """
        # ----------------------------------------------------------
        # Phase 1: wait for file to exist
        # ----------------------------------------------------------
        while not os.path.exists(transcript_path):
            logger.debug(
                "_tail: file not found yet — waiting agent_id=%s path=%s",
                agent_id,
                transcript_path,
            )
            try:
                await asyncio.sleep(_FILE_WAIT_INTERVAL)
            except asyncio.CancelledError:
                return

        logger.debug("_tail: file found, starting tail agent_id=%s", agent_id)

        # ----------------------------------------------------------
        # Phase 2: catch-up — read everything already in the file
        # ----------------------------------------------------------
        file_position: int = 0
        try:
            with open(transcript_path, "r", encoding="utf-8", errors="replace") as fh:
                for raw_line in fh:
                    await self._process_line(agent_id, raw_line, transcript_path)
                file_position = fh.tell()
        except OSError as exc:
            logger.warning("_tail: catch-up read failed — %s", exc)

        # ----------------------------------------------------------
        # Phase 3: watch for new content
        # ----------------------------------------------------------
        try:
            await self._watch_loop(agent_id, transcript_path, file_position)
        except asyncio.CancelledError:
            pass
        except Exception as exc:  # noqa: BLE001
            logger.error("_tail: unexpected error — %s", exc, exc_info=True)

    async def _watch_loop(
        self, agent_id: str, transcript_path: str, start_position: int
    ) -> None:
        """Inner loop: watch for changes and read new lines.

        Tries ``watchfiles.awatch`` first; falls back to polling when
        watchfiles is not importable (test environments without the package).
        """
        try:
            from watchfiles import awatch  # type: ignore[import]

            await self._watchfiles_loop(agent_id, transcript_path, start_position, awatch)
        except ImportError:
            logger.debug(
                "_watch_loop: watchfiles not available — using poll loop for agent_id=%s",
                agent_id,
            )
            await self._poll_loop(agent_id, transcript_path, start_position)

    async def _watchfiles_loop(
        self,
        agent_id: str,
        transcript_path: str,
        start_position: int,
        awatch: object,
    ) -> None:
        """Tail using watchfiles change notifications."""
        file_position = start_position
        async for _changes in awatch(transcript_path):  # type: ignore[call-overload]
            file_position = await self._read_new_lines(
                agent_id, transcript_path, file_position
            )

    async def _poll_loop(
        self, agent_id: str, transcript_path: str, start_position: int
    ) -> None:
        """Tail by polling the file size at regular intervals (fallback)."""
        file_position = start_position
        while True:
            await asyncio.sleep(_POLL_INTERVAL)
            file_position = await self._read_new_lines(
                agent_id, transcript_path, file_position
            )

    async def _read_new_lines(
        self, agent_id: str, transcript_path: str, from_position: int
    ) -> int:
        """Read any lines added since *from_position*, return new file position."""
        try:
            with open(transcript_path, "r", encoding="utf-8", errors="replace") as fh:
                fh.seek(from_position)
                for raw_line in fh:
                    await self._process_line(agent_id, raw_line, transcript_path)
                return fh.tell()
        except OSError as exc:
            logger.warning(
                "_read_new_lines: could not read agent_id=%s — %s", agent_id, exc
            )
            return from_position

    # ------------------------------------------------------------------
    # Event processing
    # ------------------------------------------------------------------

    async def _process_line(
        self, agent_id: str, raw_line: str, transcript_path: str
    ) -> None:
        """Parse one raw line, update state, and fire the event callback."""
        event = parse_line(raw_line)
        if event is None:
            return

        await self._update_state(agent_id, event, transcript_path)

        if self._event_callback is not None:
            try:
                await self._event_callback(agent_id, event)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "_process_line: event callback raised — %s", exc, exc_info=True
                )

    async def _update_state(
        self, agent_id: str, event: TranscriptEvent, transcript_path: str
    ) -> None:
        """Accumulate token counts and elapsed time into session state."""
        output_tokens: int = 0

        if isinstance(event, TextOutputEvent):
            output_tokens = event.output_tokens
        elif isinstance(event, UsageUpdateEvent):
            output_tokens = event.output_tokens

        if output_tokens == 0 and not isinstance(event, (TextOutputEvent, UsageUpdateEvent)):
            return

        async with _state_module.state_lock:
            # Accumulate on the global session total
            _state_module.session_state.total_tokens += output_tokens

            # Also track on the individual agent if it exists
            agent = _state_module.session_state.agents.get(agent_id)
            if agent is not None:
                # AgentState is a Pydantic model (mutable) — update in place
                # elapsed_seconds is not part of Phase 1 model, so we track
                # tokens on session_state.total_tokens (already done above).
                # If the agent model gains per-agent token fields in a future
                # phase, update them here.
                pass


# ---------------------------------------------------------------------------
# Module-level singleton — imported by hooks.py
# ---------------------------------------------------------------------------

watcher: TranscriptWatcher = TranscriptWatcher()
