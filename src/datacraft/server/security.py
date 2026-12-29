"""Password hashing (argon2id), signed session cookies, and CSRF double-submit middleware."""

from __future__ import annotations

import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Request, Response
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from datacraft.server.errors import error_response

SESSION_COOKIE = "datacraft_session"
CSRF_COOKIE = "datacraft_csrf"
CSRF_HEADER = "X-CSRF-Token"
SESSION_MAX_AGE = 7 * 24 * 60 * 60
_SESSION_SALT = "datacraft-session-v1"
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_CSRF_EXEMPT_PATHS = frozenset({"/api/health"})

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a plaintext password using argon2id."""
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against an argon2id hash."""
    try:
        return bool(_hasher.verify(password_hash, password))
    except (VerifyMismatchError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """Return ``True`` when an argon2 hash should be upgraded to current parameters."""
    try:
        return bool(_hasher.check_needs_rehash(password_hash))
    except InvalidHashError:
        return False


def _serializer(secret_key: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(secret_key, salt=_SESSION_SALT)


def make_session_token(secret_key: str, user_id: int, session_id: str) -> str:
    """Create a timed signed session token containing ``uid`` and ``sid``."""
    return _serializer(secret_key).dumps({"uid": int(user_id), "sid": session_id})


def parse_session_token(secret_key: str, token: str) -> tuple[int, str] | None:
    """Verify and unpack a signed session token, returning ``(uid, sid)`` or ``None``."""
    try:
        data = _serializer(secret_key).loads(token, max_age=SESSION_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None
    if not isinstance(data, dict):
        return None
    uid = data.get("uid")
    sid = data.get("sid")
    if isinstance(uid, int) and isinstance(sid, str) and sid:
        return uid, sid
    return None


def set_session_cookie(response: Response, token: str) -> None:
    """Attach the HttpOnly SameSite=Lax session cookie to ``response``."""
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    """Delete the session cookie from the client."""
    response.delete_cookie(key=SESSION_COOKIE, path="/", samesite="lax")


def _set_csrf_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=CSRF_COOKIE,
        value=token,
        httponly=False,
        samesite="lax",
        path="/",
    )


class CSRFMiddleware(BaseHTTPMiddleware):
    """Double-submit CSRF protection for all mutating API requests.

    Sets ``datacraft_csrf`` (readable by JS, ``SameSite=Lax``) when absent.
    All ``POST``, ``PUT``, ``PATCH``, and ``DELETE`` requests (except
    ``/api/health``) must supply a matching ``X-CSRF-Token`` header or get 403.
    """

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        cookie_token = request.cookies.get(CSRF_COOKIE)
        needs_csrf_cookie = not cookie_token

        if request.method not in _SAFE_METHODS and request.url.path not in _CSRF_EXEMPT_PATHS:
            header_token = request.headers.get(CSRF_HEADER)
            if (
                not cookie_token
                or not header_token
                or not hmac.compare_digest(
                    cookie_token.encode("utf-8"),
                    header_token.encode("utf-8"),
                )
            ):
                resp = error_response(
                    403,
                    "csrf_failed",
                    "Missing or invalid CSRF token",
                )
                if needs_csrf_cookie:
                    _set_csrf_cookie(resp, secrets.token_hex(32))
                return resp

        response = await call_next(request)
        if needs_csrf_cookie:
            _set_csrf_cookie(response, secrets.token_hex(32))
        return response
