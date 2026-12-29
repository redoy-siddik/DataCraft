"""DataCraft FastAPI application factory."""

from __future__ import annotations

import hashlib
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from datacraft import __version__
from datacraft.resources import get_branding_dir, get_web_dir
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


_HTML_ASSET_RE = re.compile(
    r'((?:href|src)="/assets/[^"?]+\.(?:css|js))(")',
    re.IGNORECASE,
)
_JS_IMPORT_RE = re.compile(
    r'(from\s+["\'])(\.{1,2}/[^"\'?]+\.js)(["\'])',
)


class HTMLCSPMiddleware(BaseHTTPMiddleware):
    """Apply strict offline CSP and cache policy headers to HTML and static assets."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        response = await call_next(request)
        content_type = response.headers.get("content-type", "")
        if "text/html" in content_type:
            if "content-security-policy" not in response.headers:
                response.headers["Content-Security-Policy"] = APP_CSP
                response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        elif request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "no-cache"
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

    web_dir = get_web_dir()
    assets_dir = web_dir / "assets"
    js_dir = (assets_dir / "js").resolve()
    branding_dir = get_branding_dir()
    index_html = web_dir / "index.html"

    @app.get("/", include_in_schema=False)
    def serve_index() -> HTMLResponse:
        raw_html = index_html.read_text(encoding="utf-8")
        busted = _HTML_ASSET_RE.sub(rf"\1?v={__version__}\2", raw_html)
        return HTMLResponse(
            content=busted,
            headers={
                "Cache-Control": "no-store",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )

    @app.get("/assets/js/version.js", include_in_schema=False)
    def serve_version_js() -> Response:
        body = f'export const UI_VERSION = "{__version__}";\n'.encode()
        etag = f'"{hashlib.md5(body, usedforsecurity=False).hexdigest()}"'
        return Response(
            content=body,
            media_type="text/javascript; charset=utf-8",
            headers={"ETag": etag, "Cache-Control": "no-cache"},
        )

    @app.get("/assets/js/{js_path:path}", include_in_schema=False)
    def serve_js_module(js_path: str, request: Request) -> Response:
        candidate = (js_dir / js_path).resolve()
        if not candidate.is_relative_to(js_dir) or not candidate.is_file():
            return Response(status_code=404)
        raw_js = candidate.read_text(encoding="utf-8")
        busted = _JS_IMPORT_RE.sub(rf"\1\2?v={__version__}\3", raw_js)
        body = busted.encode("utf-8")
        etag = f'"{hashlib.md5(body, usedforsecurity=False).hexdigest()}"'
        if request.headers.get("if-none-match") == etag:
            return Response(
                status_code=304,
                headers={"ETag": etag, "Cache-Control": "no-cache"},
            )
        return Response(
            content=body,
            media_type="text/javascript; charset=utf-8",
            headers={"ETag": etag, "Cache-Control": "no-cache"},
        )

    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")
    if branding_dir.is_dir():
        app.mount("/branding", StaticFiles(directory=str(branding_dir)), name="branding")

    return app
