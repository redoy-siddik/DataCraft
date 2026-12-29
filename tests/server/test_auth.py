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


def test_login_transparently_rehashes_outdated_argon2_hash(app_client: CsrfClient) -> None:
    from argon2 import PasswordHasher

    from datacraft.server.db import connect

    assert app_client.register("rehashuser", "password123").status_code == 201
    # Store a weaker-cost argon2id hash so check_needs_rehash returns True.
    weak_hash = PasswordHasher(time_cost=1, memory_cost=8192, parallelism=1).hash("password123")
    db_path = app_client.raw.app.state.paths.db_path
    conn = connect(db_path)
    try:
        conn.execute(
            "UPDATE users SET password_hash = ? WHERE username = 'rehashuser';",
            (weak_hash,),
        )
        conn.commit()
    finally:
        conn.close()

    assert app_client.login("rehashuser", "password123").status_code == 200
    check = connect(db_path)
    try:
        row = check.execute(
            "SELECT password_hash FROM users WHERE username = 'rehashuser';"
        ).fetchone()
        assert row["password_hash"] != weak_hash
        audit = check.execute(
            "SELECT action FROM events WHERE action = 'password_rehash';"
        ).fetchone()
        assert audit is not None
    finally:
        check.close()


def test_idle_timeout_exposed_on_me_and_idle_js_contract(
    app_client: CsrfClient,
    monkeypatch,
) -> None:
    from pathlib import Path

    monkeypatch.setenv("DATACRAFT_IDLE_MINUTES", "15")
    assert app_client.register("idleuser", "password123").status_code == 201
    me = app_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["idle_minutes"] == 30  # captured at app lifespan startup

    idle_resp = app_client.get("/assets/js/idle.js")
    assert idle_resp.status_code == 200
    assert idle_resp.headers["cache-control"] == "no-cache"
    idle_path = Path(__file__).resolve().parents[2] / "web" / "assets" / "js" / "idle.js"
    idle_src = idle_path.read_text(encoding="utf-8")
    assert "export function createIdleController" in idle_src
    assert "beginActiveJob" in idle_src
    assert "endActiveJob" in idle_src
    assert "isBusy()" in idle_src
    assert "onWarn()" in idle_src
    assert "onLogout()" in idle_src
