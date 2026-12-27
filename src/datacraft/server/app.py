"""DataCraft FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from pydantic import BaseModel

from datacraft import __version__
from datacraft.server.auth import router as auth_router
from datacraft.server.db import connect, recover_interrupted_work
from datacraft.server.errors import register_exception_handlers
from datacraft.server.jobs import JobWorker, WorkerMode
from datacraft.server.jobs import router as jobs_router
from datacraft.server.logging_config import configure_logging
from datacraft.server.routers.datasets import router as datasets_router
from datacraft.server.routers.reports import router as reports_router
from datacraft.server.routers.runs import router as runs_router
from datacraft.server.security import CSRFMiddleware
from datacraft.server.settings import load_settings


class HealthResponse(BaseModel):
    """Response payload for ``GET /api/health``."""

    status: str
    version: str


def create_app(worker_mode: WorkerMode = "threaded") -> FastAPI:
    """Create and configure the DataCraft FastAPI application.

    ``worker_mode="inline"`` executes submitted jobs synchronously in the
    calling thread for deterministic testing. Default is ``"threaded"``.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        settings = load_settings()
        configure_logging(settings.paths.logs)

        conn = connect(settings.paths.db_path)
        try:
            recover_interrupted_work(conn)
        finally:
            conn.close()

        worker = JobWorker(
            db_path=settings.paths.db_path,
            paths=settings.paths,
            mode=worker_mode,
        )
        worker.start()

        app.state.settings = settings
        app.state.paths = settings.paths
        app.state.worker = worker

        try:
            yield
        finally:
            worker.stop()

    app = FastAPI(title="DataCraft", version=__version__, lifespan=lifespan)
    app.add_middleware(CSRFMiddleware)
    register_exception_handlers(app)

    @app.get("/api/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(status="ok", version=__version__)

    app.include_router(auth_router)
    app.include_router(datasets_router)
    app.include_router(runs_router)
    app.include_router(reports_router)
    app.include_router(jobs_router)

    return app
