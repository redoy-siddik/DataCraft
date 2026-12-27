"""Shared fixtures and helpers for FastAPI server integration tests."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from datacraft.server.app import create_app
from datacraft.server.security import CSRF_COOKIE, CSRF_HEADER


class CsrfClient:
    """Thin wrapper around ``TestClient`` that manages the double-submit CSRF header."""

    def __init__(self, client: TestClient) -> None:
        self.raw = client

    def prime_csrf(self) -> str:
        resp = self.raw.get("/api/health")
        assert resp.status_code == 200
        token = self.raw.cookies.get(CSRF_COOKIE)
        assert token
        return token

    def csrf_headers(self) -> dict[str, str]:
        token = self.raw.cookies.get(CSRF_COOKIE) or self.prime_csrf()
        return {CSRF_HEADER: token}

    def get(self, url: str, **kwargs: Any) -> Any:
        return self.raw.get(url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> Any:
        headers = {**self.csrf_headers(), **kwargs.pop("headers", {})}
        return self.raw.post(url, headers=headers, **kwargs)

    def delete(self, url: str, **kwargs: Any) -> Any:
        headers = {**self.csrf_headers(), **kwargs.pop("headers", {})}
        return self.raw.delete(url, headers=headers, **kwargs)

    def register(self, username: str, password: str = "secretpass1") -> Any:
        return self.post(
            "/api/auth/register",
            json={"username": username, "password": password},
        )

    def login(self, username: str, password: str = "secretpass1") -> Any:
        return self.post(
            "/api/auth/login",
            json={"username": username, "password": password},
        )

    def upload_csv(self, path: Path, filename: str | None = None) -> Any:
        name = filename or path.name
        return self.post(
            "/api/datasets",
            files={"file": (name, path.read_bytes(), "text/csv")},
        )


@pytest.fixture
def app_client() -> Iterator[CsrfClient]:
    """Yield a ``CsrfClient`` backed by an inline-worker FastAPI app."""
    with TestClient(create_app(worker_mode="inline")) as client:
        wrapped = CsrfClient(client)
        wrapped.prime_csrf()
        yield wrapped


def make_user_client(app: Any, username: str, password: str = "secretpass1") -> CsrfClient:
    """Create a fresh ``TestClient`` session registered as ``username``."""
    client = TestClient(app)
    client.__enter__()
    wrapped = CsrfClient(client)
    wrapped.prime_csrf()
    resp = wrapped.register(username, password)
    assert resp.status_code == 201, resp.text
    return wrapped
