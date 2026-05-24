import uvicorn
from fastapi import FastAPI

from sdd_dashboard.api import hooks, session

app = FastAPI(title="SDD Dashboard", version="0.1.0")

app.include_router(hooks.router)
app.include_router(session.router)


def main() -> None:
    """CLI entrypoint — launched via `sdd-dashboard` console script."""
    uvicorn.run(
        "sdd_dashboard.main:app",
        host="0.0.0.0",
        port=3000,
        reload=False,
    )
