"""Standardized API error type, serialization, and FastAPI exception handlers."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from datacraft.server.logging_config import LOGGER_NAME


class ApiError(Exception):
    """Structured HTTP error serialized as ``{"error": {code, message, fields?}}``."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        fields: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.fields = fields


def format_validation_errors(errors: Sequence[Any]) -> list[dict[str, Any]]:
    """Convert Pydantic / FastAPI validation errors into JSON-safe dicts."""
    formatted: list[dict[str, Any]] = []
    for err in errors:
        item: dict[str, Any] = {
            "loc": [str(part) for part in err.get("loc", ())],
            "msg": str(err.get("msg", "")),
            "type": str(err.get("type", "")),
        }
        ctx = err.get("ctx")
        if ctx:
            item["ctx"] = {str(k): str(v) for k, v in ctx.items()}
        formatted.append(item)
    return formatted


def error_response(
    status_code: int,
    code: str,
    message: str,
    fields: list[dict[str, Any]] | None = None,
) -> JSONResponse:
    """Build a JSONResponse conforming to the server error contract."""
    payload: dict[str, Any] = {"code": code, "message": message}
    if fields is not None:
        payload["fields"] = fields
    return JSONResponse(status_code=status_code, content={"error": payload})


def register_exception_handlers(app: FastAPI) -> None:
    """Register unified exception handlers on ``app``."""
    logger = logging.getLogger(LOGGER_NAME)

    @app.exception_handler(ApiError)
    async def handle_api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.status_code, exc.code, exc.message, exc.fields)

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        return error_response(exc.status_code, f"http_{exc.status_code}", str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        return error_response(
            422,
            "validation_error",
            "Request validation failed",
            format_validation_errors(exc.errors()),
        )

    @app.exception_handler(Exception)
    async def handle_unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s: %s", request.method, request.url.path, exc)
        return error_response(
            500,
            "internal_error",
            "An unexpected internal error occurred",
        )
