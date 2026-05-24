import sdd_dashboard.state.session as _state_module
from fastapi import APIRouter

router = APIRouter()


@router.get("/api/session")
async def get_session() -> dict:
    """Return a snapshot of the current session state.

    Always returns HTTP 200. When no hooks have been received,
    the response is the empty-state object (agents={}, total_tokens=0, started_at=null).
    """
    # Dereference via module so tests can replace the singleton
    async with _state_module.state_lock:
        return _state_module.session_state.model_dump()
