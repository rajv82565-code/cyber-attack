"""Single mapping layer from errors to RFC 9457 problem details."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.errors import AppError

logger = logging.getLogger("sentinelmesh.api")
PROBLEM = "application/problem+json"


def problem(request: Request, status: int, title: str, detail: str, code: str,
            errors=None, extra=None, headers=None) -> JSONResponse:
    body = {"type": "about:blank", "title": title, "status": status, "detail": detail,
            "code": code, "request_id": getattr(request.state, "request_id", "unknown")}
    if errors:
        body["errors"] = errors
    if extra:
        body.update(extra)
    return JSONResponse(body, status_code=status, media_type=PROBLEM, headers=headers)


def install(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(request: Request, exc: AppError):
        headers = None
        if exc.status == 429:
            headers = {"Retry-After": str(exc.extra.get("retry_after_seconds", 10))}
        return problem(request, exc.status, exc.title, exc.detail, exc.code, exc.errors,
                       exc.extra, headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        errors = [{"field": ".".join(str(p) for p in e["loc"][1:]) or None, "message": e["msg"]}
                  for e in exc.errors()[:20]]
        first = errors[0] if errors else {"field": None, "message": "Invalid request."}
        detail = f"{first['field']}: {first['message']}" if first["field"] else first["message"]
        return problem(request, 422, "Unprocessable Content", detail, "REQUEST_INVALID", errors)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(exc.status_code, "HTTP_ERROR")
        return problem(request, exc.status_code, str(exc.detail), str(exc.detail), code)

    @app.exception_handler(OperationalError)
    async def db_unavailable(request: Request, exc: OperationalError):
        logger.error("database_unavailable", extra={"error_type": type(exc).__name__})
        return problem(request, 503, "Service Unavailable",
                       "The database is unavailable. Your changes were not saved; try again.",
                       "DATABASE_UNAVAILABLE")

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception):
        logger.exception("unhandled_error", extra={"error_type": type(exc).__name__})
        return problem(request, 500, "Internal Server Error",
                       "Something went wrong. Quote the request ID if you report this.",
                       "INTERNAL_ERROR")
