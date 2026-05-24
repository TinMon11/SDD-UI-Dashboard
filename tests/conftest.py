import asyncio

import pytest_asyncio
from httpx import ASGITransport, AsyncClient

import sdd_dashboard.state.session as state_module
from sdd_dashboard.main import app
from sdd_dashboard.state.session import SessionState


@pytest_asyncio.fixture
async def client():
    """AsyncClient wired to the FastAPI app — resets session state before each test."""
    # Reset module-level singletons so each test starts with a clean slate.
    # Both the state object AND the lock must be replaced so there's no cross-test
    # bleed (a held lock from a prior test would deadlock the next one).
    state_module.session_state = SessionState()
    state_module.state_lock = asyncio.Lock()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        yield ac
