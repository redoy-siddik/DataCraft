"""Tests for auth flows, argon2 hashing, session rotation, and CSRF protection."""

from __future__ import annotations

from fastapi.testclient import TestClient

from datacraft.server.app import create_app
from datacraft.server.security import SESSION_COOKIE

from .conftest import CsrfClient


def test_auth_full_flow_and_validation(app_client: CsrfClient) -> None:
    # Unauthenticated /me -> 401.
    assert app_client.get("/api/auth/me").status_code == 401

    # Short username / password -> 422 with structured error.
    bad_user = app_client.post(
        "/api/auth/register",
        json={"username": "ab", "password": "longpassword"},
    )
    assert bad_user.status_code == 422
    assert bad_user.json()["error"]["code"] == "validation_error"
    assert bad_user.json()["error"]["fields"]

    bad_pw = app_client.post("/api/auth/register", json={"username": "alice", "password": "short"})
    assert bad_pw.status_code == 422

    # Register succeeds -> 201.
    reg = app_client.register("alice", "password123")
    assert reg.status_code == 201
    assert reg.json()["username"] == "alice"

    # Duplicate username -> 409.
    dup = app_client.register("alice", "otherpass123")
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "username_exists"

    # Authenticated /me returns user.
    me = app_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["username"] == "alice"

    # Logout invalidates session cookie server-side.
    old_cookie = app_client.raw.cookies.get(SESSION_COOKIE)
    assert old_cookie
    assert app_client.post("/api/auth/logout").status_code == 200
    assert app_client.get("/api/auth/me").status_code == 401
    assert (
        app_client.get("/api/auth/me", cookies={SESSION_COOKIE: old_cookie}).status_code
        == 401
    )

    # Wrong password -> 401.
    assert app_client.login("alice", "wrongpassword").status_code == 401

    # Valid login succeeds.
    assert app_client.login("alice", "password123").status_code == 200
    assert app_client.get("/api/auth/me").status_code == 200


def test_password_change_invalidates_old_session_cookie() -> None:
    with TestClient(create_app(worker_mode="inline")) as raw:
        client = CsrfClient(raw)
        client.prime_csrf()
        assert client.register("bobuser", "oldpassword1").status_code == 201
        old_session = raw.cookies.get(SESSION_COOKIE)
        assert old_session

        # Wrong current password -> 401.
        bad = client.post(
            "/api/auth/password",
            json={"current_password": "nope", "new_password": "newpassword2"},
        )
        assert bad.status_code == 401

        # Valid change rotates session_id and refreshes cookie.
        changed = client.post(
            "/api/auth/password",
            json={"current_password": "oldpassword1", "new_password": "newpassword2"},
        )
        assert changed.status_code == 200
        new_session = raw.cookies.get(SESSION_COOKIE)
        assert new_session
        assert new_session != old_session

        # Current cookie still works.
        assert client.get("/api/auth/me").status_code == 200

        # Old cookie is immediately rejected by a separate client.
        with TestClient(raw.app) as other:
            other.cookies.set(SESSION_COOKIE, old_session)
            assert other.get("/api/auth/me").status_code == 401


def test_csrf_enforced_on_mutating_endpoints() -> None:
    with TestClient(create_app(worker_mode="inline")) as raw:
        # Missing CSRF cookie & header on register -> 403.
        resp = raw.post(
            "/api/auth/register",
            json={"username": "charlie", "password": "password123"},
        )
        assert resp.status_code == 403
        assert resp.json()["error"]["code"] == "csrf_failed"

        # GET /api/health is exempt and sets datacraft_csrf cookie.
        assert raw.get("/api/health").status_code == 200
        assert "datacraft_csrf" in raw.cookies

        # Mismatched header -> 403.
        bad = raw.post(
            "/api/auth/register",
            headers={"X-CSRF-Token": "wrong-token"},
            json={"username": "charlie", "password": "password123"},
        )
        assert bad.status_code == 403

        # Non-ASCII CSRF header must yield 403 (never 500 TypeError from compare_digest).
        non_ascii = raw.post(
            "/api/auth/register",
            headers=[(b"X-CSRF-Token", b"t\xf6k\xe9n-non-ascii")],
            json={"username": "charlie", "password": "password123"},
        )
        assert non_ascii.status_code == 403
        assert non_ascii.json()["error"]["code"] == "csrf_failed"
