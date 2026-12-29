"""Consistent JSON error responses. Internal exception details are logged, never returned."""

from __future__ import annotations

import logging
from typing import Any

from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import JSONResponse

from ..http import SourceError

log = logging.getLogger("animeverse.api")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: Any = None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details


def error_response(status: int, code: str, message: str, details: Any = None) -> JSONResponse:
    body: dict[str, Any] = {"error": {"code": code, "message": message}}
    if details is not None:
        body["error"]["details"] = details
    return JSONResponse(body, status_code=status)


async def handle_api_error(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return error_response(exc.status, exc.code, exc.message, exc.details)


async def handle_validation_error(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ValidationError)
    details = [{"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in exc.errors()[:10]]
    return error_response(422, "invalid_request", "The request is invalid.", details)


async def handle_source_error(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, SourceError)
    status = {"not_found": 404, "rate_limited": 503, "timeout": 504}.get(exc.kind, 502)
    return error_response(status, f"source_{exc.kind}", f"{exc.provider}: {exc.message}", exc.public())


async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
    log.exception("unhandled error on %s %s", request.method, request.url.path)
    return error_response(500, "internal_error", "Something went wrong on the local server. See the server log.")
