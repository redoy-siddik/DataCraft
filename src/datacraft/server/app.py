"""DataCraft FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from datacraft import __version__
from datacraft.server.auth import router as auth_router
from datacraft.server.db import connect, recover_interrupted_work
from datacraft.server.errors import register_exception_handlers
from datacraft.server.jobs import JobWorker, WorkerMode
from datacraft.server.jobs import router as jobs_router
from datacraft.server.logging_config import configure_logging
from datacraft.server.routers.datasets import router as datasets_router
from datacraft.server.routers.demos import router as demos_router
from datacraft.server.routers.reports import router as reports_router
from datacraft.server.routers.runs import router as runs_router
from datacraft.server.security import CSRFMiddleware
from datacraft.server.settings import load_settings

APP_CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "connect-src 'self'"
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


class HTMLCSPMiddleware(BaseHTTPMiddleware):
    """Apply strict offline Content-Security-Policy to app HTML responses."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        response = await call_next(request)
        content_type = response.headers.get("content-type", "")
        if (
            "text/html" in content_type
            and "content-security-policy" not in response.headers
        ):
            response.headers["Content-Security-Policy"] = APP_CSP
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response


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
    app.add_middleware(HTMLCSPMiddleware)
    app.add_middleware(CSRFMiddleware)
    register_exception_handlers(app)

    @app.get("/api/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(status="ok", version=__version__)

    app.include_router(auth_router)
    app.include_router(datasets_router)
    app.include_router(demos_router)
    app.include_router(runs_router)
    app.include_router(reports_router)
    app.include_router(jobs_router)

    root = _repo_root()
    web_dir = root / "web"
    assets_dir = web_dir / "assets"
    branding_dir = root / "branding"
    index_html = web_dir / "index.html"

    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        return FileResponse(index_html, media_type="text/html")

    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")
    if branding_dir.is_dir():
        app.mount("/branding", StaticFiles(directory=str(branding_dir)), name="branding")

    return app
