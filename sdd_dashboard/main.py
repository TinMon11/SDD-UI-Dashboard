import importlib.resources
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from sdd_dashboard.api import hooks, session
from sdd_dashboard.ws.manager import manager as ws_manager, router as ws_router
from sdd_dashboard.watcher.transcript import watcher


@asynccontextmanager
async def lifespan(app: FastAPI):
    watcher.set_event_callback(ws_manager.handle_watcher_event)
    yield
    await watcher.stop_all()


app = FastAPI(title="SDD Dashboard", version="0.1.0", lifespan=lifespan)

app.include_router(hooks.router)
app.include_router(session.router)
app.include_router(ws_router)

_static_dir = importlib.resources.files("sdd_dashboard").joinpath("static")
if _static_dir.is_dir():
    app.mount("/assets", StaticFiles(directory=str(_static_dir / "assets")), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        return FileResponse(str(_static_dir / "index.html"))
