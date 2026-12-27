"""Minimal FastAPI application factory for Phase 0."""

from __future__ import annotations

from fastapi import FastAPI
from pydantic import BaseModel

from datacraft import __version__


class HealthResponse(BaseModel):
    """Response payload for ``GET /api/health``."""

    status: str
    version: str


def create_app() -> FastAPI:
    """Create and configure the DataCraft FastAPI application."""
    app = FastAPI(title="DataCraft", version=__version__)

    @app.get("/api/health", response_model=HealthResponse)
    def health() -> HealthResponse:
        return HealthResponse(status="ok", version=__version__)

    return app
