import asyncio
import time
from enum import Enum

from pydantic import BaseModel


class AgentStatus(str, Enum):
    running = "running"
    completed = "completed"
    orphaned = "orphaned"  # future: TTL sets this


class AgentState(BaseModel):
    agent_id: str
    agent_type: str | None = "unknown"
    session_id: str | None = ""
    status: AgentStatus = AgentStatus.running
    transcript_path: str | None = None           # parent transcript, from SubagentStart
    agent_transcript_path: str | None = None     # subagent transcript, from SubagentStop
    started_at: float                            # epoch seconds via time.time()
    stopped_at: float | None = None


class SessionState(BaseModel):
    agents: dict[str, AgentState] = {}
    total_tokens: int = 0
    started_at: float | None = None              # set on first hook received
    current_session_id: str | None = None
    project_name: str = ""


# Module-level singletons — imported directly by routers
session_state: SessionState = SessionState()
state_lock: asyncio.Lock = asyncio.Lock()
