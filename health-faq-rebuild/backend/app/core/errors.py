"""Unified error schema and FastAPI exception handlers matching openapi.yaml."""

from __future__ import annotations

import logging
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_request_id

logger = logging.getLogger("app.errors")

ErrorCode = Literal[
    "validation_error",
    "rate_limited",
    "not_found",
    "unauthorized",
    "unsupported_language",
    "provider_unavailable",
    "internal_error",
]


class ErrorDetail(BaseModel):
    """Inner error structure matching ErrorResponse in openapi.yaml."""

    code: ErrorCode
    message: str
    request_id: str | None = None


class ErrorResponse(BaseModel):
    """Top-level API error envelope."""

    error: ErrorDetail


class AppError(Exception):
    """Domain exception serialized via ErrorResponse."""

    def __init__(
        self,
        status_code: int,
        code: ErrorCode,
        message: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code: ErrorCode = code
        self.message = message
        self.headers = headers


def _extract_request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None) or get_request_id()


def _error_json(
    status_code: int,
    code: ErrorCode,
    message: str,
    request_id: str | None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorDetail(code=code, message=message, request_id=request_id)
    ).model_dump()
    return JSONResponse(status_code=status_code, content=body, headers=headers)


def _map_http_code(status_code: int) -> ErrorCode:
    mapping: dict[int, ErrorCode] = {
        401: "unauthorized",
        404: "not_found",
        422: "validation_error",
        429: "rate_limited",
        503: "provider_unavailable",
    }
    return mapping.get(status_code, "internal_error")


def register_exception_handlers(app: FastAPI) -> None:
    """Register consistent JSON exception handlers on FastAPI app."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        req_id = _extract_request_id(request)
        logger.warning("app_error code=%s message=%s", exc.code, exc.message)
        return _error_json(exc.status_code, exc.code, exc.message, req_id, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        req_id = _extract_request_id(request)
        first = exc.errors()[0]["msg"] if exc.errors() else "Invalid request payload."
        return _error_json(422, "validation_error", str(first), req_id)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        req_id = _extract_request_id(request)
        code = _map_http_code(exc.status_code)
        return _error_json(exc.status_code, code, str(exc.detail), req_id)

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        req_id = _extract_request_id(request)
        logger.exception("unhandled_exception request_id=%s", req_id, exc_info=exc)
        return _error_json(500, "internal_error", "An unexpected server error occurred.", req_id)
