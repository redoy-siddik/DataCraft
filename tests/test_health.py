"""Tests for the minimal Phase 0 health endpoint."""

from __future__ import annotations

from fastapi.testclient import TestClient

from datacraft import __version__
from datacraft.server.app import create_app


def test_health_endpoint() -> None:
    client = TestClient(create_app())
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}
