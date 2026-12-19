"""Stable cursor pagination on (timestamp, id)."""

from __future__ import annotations

import base64
import json
from datetime import datetime

from app.core.errors import Unprocessable

DEFAULT_LIMIT = 25
MAX_LIMIT = 100


def clamp_limit(limit: int | None) -> int:
    if limit is None:
        return DEFAULT_LIMIT
    if limit < 1 or limit > MAX_LIMIT:
        raise Unprocessable(f"limit must be between 1 and {MAX_LIMIT}.", "LIMIT_OUT_OF_RANGE",
                            [{"field": "limit"}])
    return limit


def encode_cursor(ts: datetime, row_id: str) -> str:
    raw = json.dumps([ts.isoformat(), row_id]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        ts, row_id = json.loads(base64.urlsafe_b64decode(padded))
        return datetime.fromisoformat(ts), str(row_id)
    except (ValueError, TypeError) as exc:
        raise Unprocessable("The cursor is not valid.", "CURSOR_INVALID",
                            [{"field": "cursor"}]) from exc
