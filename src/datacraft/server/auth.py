"""Authentication endpoints and current-user dependency."""

from __future__ import annotations

import hmac
import shutil
import sqlite3
from pathlib import Path
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, field_validator

from datacraft.server.db import get_db, log_event
from datacraft.server.errors import ApiError
from datacraft.server.security import (
    SESSION_COOKIE,
    clear_session_cookie,
    hash_password,
    make_session_token,
    needs_rehash,
    parse_session_token,
    set_session_cookie,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    """Credentials for creating a new local account (username + password only)."""

    username: str = Field(..., min_length=3, max_length=64)
    password: str = Field(..., min_length=8, max_length=256)

    @field_validator("username")
    @classmethod
    def _strip_and_check(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 3:
            raise ValueError("username must be at least 3 characters")
        return stripped


class LoginRequest(BaseModel):
    """Credentials for logging into an existing account."""

    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)


class PasswordChangeRequest(BaseModel):
    """Payload for rotating the authenticated user's password and session ID."""

    current_password: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=8, max_length=256)


def _public_user(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "username": str(row["username"]),
        "created_at": str(row["created_at"]),
    }


def _safe_remove_file(path: Path) -> None:
    try:
        if path.is_file() or path.is_symlink():
            path.unlink()
    except OSError:
        pass


def _safe_remove_dir(path: Path) -> None:
    try:
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)
    except OSError:
        pass


def get_current_user(
    request: Request,
    conn: Annotated[sqlite3.Connection, Depends(get_db)],
) -> sqlite3.Row:
    """Validate signed session cookie against ``users.session_id`` in SQLite."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise ApiError(401, "unauthorized", "Authentication required")

    secret_key: str = request.app.state.settings.secret_key
    parsed = parse_session_token(secret_key, token)
    if parsed is None:
        raise ApiError(401, "unauthorized", "Invalid or expired session")

    uid, sid = parsed
    row = conn.execute(
        "SELECT id, username, password_hash, session_id, created_at FROM users WHERE id = ?;",
        (uid,),
    ).fetchone()
    if row is None:
        raise ApiError(401, "unauthorized", "Invalid or expired session")

    db_sid = row["session_id"]
    if not db_sid or not hmac.compare_digest(str(db_sid), sid):
        raise ApiError(401, "unauthorized", "Invalid or expired session")

    return row


CurrentUser = Annotated[sqlite3.Row, Depends(get_current_user)]
DbConn = Annotated[sqlite3.Connection, Depends(get_db)]


@router.post("/register", status_code=201)
def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    conn: DbConn,
) -> dict[str, Any]:
    """Create a new user account with argon2id hashing and start a session."""
    pw_hash = hash_password(body.password)
    sid = uuid4().hex
    try:
        cur = conn.execute(
            """
            INSERT INTO users (username, password_hash, session_id)
            VALUES (?, ?, ?);
            """,
            (body.username, pw_hash, sid),
        )
        user_id = int(cur.lastrowid)
        log_event(
            conn,
            user_id=user_id,
            entity="user",
            entity_id=user_id,
            action="register",
            message=f"Registered user '{body.username}'",
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        raise ApiError(409, "username_exists", "Username is already taken") from exc

    row = conn.execute(
        "SELECT id, username, created_at FROM users WHERE id = ?;",
        (user_id,),
    ).fetchone()
    token = make_session_token(request.app.state.settings.secret_key, user_id, sid)
    set_session_cookie(response, token)
    return _public_user(row)


@router.post("/login")
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    conn: DbConn,
) -> dict[str, Any]:
    """Authenticate credentials, rotate ``session_id``, and issue a new cookie."""
    row = conn.execute(
        "SELECT id, username, password_hash, created_at FROM users WHERE username = ?;",
        (body.username.strip(),),
    ).fetchone()
    if row is None or not verify_password(str(row["password_hash"]), body.password):
        raise ApiError(401, "invalid_credentials", "Invalid username or password")

    user_id = int(row["id"])
    sid = uuid4().hex
    if needs_rehash(str(row["password_hash"])):
        new_hash = hash_password(body.password)
        conn.execute(
            "UPDATE users SET password_hash = ?, session_id = ? WHERE id = ?;",
            (new_hash, sid, user_id),
        )
        log_event(
            conn,
            user_id=user_id,
            entity="user",
            entity_id=user_id,
            action="password_rehash",
            message="Upgraded password hash parameters transparently on login",
        )
    else:
        conn.execute("UPDATE users SET session_id = ? WHERE id = ?;", (sid, user_id))
    log_event(
        conn,
        user_id=user_id,
        entity="user",
        entity_id=user_id,
        action="login",
        message="User logged in",
    )
    conn.commit()

    token = make_session_token(request.app.state.settings.secret_key, user_id, sid)
    set_session_cookie(response, token)
    return _public_user(row)


@router.post("/logout")
def logout(response: Response, user: CurrentUser, conn: DbConn) -> dict[str, str]:
    """Invalidate the current session server-side and clear the session cookie."""
    user_id = int(user["id"])
    conn.execute("UPDATE users SET session_id = NULL WHERE id = ?;", (user_id,))
    log_event(
        conn,
        user_id=user_id,
        entity="user",
        entity_id=user_id,
        action="logout",
        message="User logged out",
    )
    conn.commit()
    clear_session_cookie(response)
    return {"status": "ok"}


@router.get("/me")
def me(request: Request, user: CurrentUser) -> dict[str, Any]:
    """Return the authenticated user's public profile and idle timeout policy."""
    profile = _public_user(user)
    profile["idle_minutes"] = int(request.app.state.settings.idle_minutes)
    return profile


@router.post("/password")
def change_password(
    body: PasswordChangeRequest,
    request: Request,
    response: Response,
    user: CurrentUser,
    conn: DbConn,
) -> dict[str, str]:
    """Verify current password, update hash, rotate ``session_id``, and refresh cookie."""
    if not verify_password(str(user["password_hash"]), body.current_password):
        raise ApiError(401, "invalid_credentials", "Current password is incorrect")

    user_id = int(user["id"])
    new_hash = hash_password(body.new_password)
    new_sid = uuid4().hex
    conn.execute(
        "UPDATE users SET password_hash = ?, session_id = ? WHERE id = ?;",
        (new_hash, new_sid, user_id),
    )
    log_event(
        conn,
        user_id=user_id,
        entity="user",
        entity_id=user_id,
        action="password_change",
        message="Password changed and session rotated",
    )
    conn.commit()

    token = make_session_token(request.app.state.settings.secret_key, user_id, new_sid)
    set_session_cookie(response, token)
    return {"status": "ok"}


@router.delete("/me")
def delete_account(
    request: Request,
    response: Response,
    user: CurrentUser,
    conn: DbConn,
) -> dict[str, str]:
    """Cascade-delete the account and remove all associated user files on disk."""
    user_id = int(user["id"])
    uploads_raw: Path = request.app.state.paths.uploads_raw

    dataset_rows = conn.execute(
        "SELECT stored_name FROM datasets WHERE user_id = ?;",
        (user_id,),
    ).fetchall()
    run_rows = conn.execute(
        "SELECT output_dir FROM runs WHERE user_id = ? AND output_dir IS NOT NULL;",
        (user_id,),
    ).fetchall()
    report_rows = conn.execute(
        "SELECT path FROM reports WHERE user_id = ?;",
        (user_id,),
    ).fetchall()

    raw_files = [uploads_raw / str(row["stored_name"]) for row in dataset_rows]
    run_dirs = [Path(str(row["output_dir"])) for row in run_rows if row["output_dir"]]
    report_files = [Path(str(row["path"])) for row in report_rows if row["path"]]

    conn.execute("DELETE FROM users WHERE id = ?;", (user_id,))
    log_event(
        conn,
        user_id=None,
        entity="user",
        entity_id=user_id,
        action="account_deleted",
        message="User account and owned resources deleted",
    )
    conn.commit()

    for file_path in raw_files:
        _safe_remove_file(file_path)
    for run_dir in run_dirs:
        _safe_remove_dir(run_dir)
    for report_path in report_files:
        _safe_remove_file(report_path)

    clear_session_cookie(response)
    return {"status": "deleted"}
