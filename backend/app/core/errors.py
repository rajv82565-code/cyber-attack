"""Typed application errors. The API layer maps them to RFC 9457 problem details."""

from __future__ import annotations

from typing import Any


class AppError(Exception):
    status = 400
    title = "Bad Request"

    def __init__(self, detail: str, code: str, errors: list[dict[str, Any]] | None = None,
                 extra: dict[str, Any] | None = None):
        super().__init__(detail)
        self.detail, self.code, self.errors, self.extra = detail, code, errors, extra or {}


class NotAuthenticated(AppError):
    status, title = 401, "Unauthorized"


class Forbidden(AppError):
    status, title = 403, "Forbidden"


class NotFound(AppError):
    status, title = 404, "Not Found"


class Conflict(AppError):
    status, title = 409, "Conflict"


class PayloadTooLarge(AppError):
    status, title = 413, "Content Too Large"


class UnsupportedMedia(AppError):
    status, title = 415, "Unsupported Media Type"


class Unprocessable(AppError):
    status, title = 422, "Unprocessable Content"


class RateLimited(AppError):
    status, title = 429, "Too Many Requests"


class ServiceUnavailable(AppError):
    status, title = 503, "Service Unavailable"
