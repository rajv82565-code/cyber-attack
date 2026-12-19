"""Normalized evidence types shared by parsers, agents, correlation and verification.

Domain modules never import HTTP, database or model code. Everything here runs in
plain unit tests.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


class SourceKind(StrEnum):
    EMAIL = "email"
    SIGN_IN = "sign_in"
    NETWORK = "network"


# Identity fields that can link events across sources. Order matters only for display.
STRONG_IDENTIFIERS = ("session_id", "device_id", "account_id")
WEAK_IDENTIFIERS = ("gateway",)
COMPARABLE_IDENTIFIERS = STRONG_IDENTIFIERS + WEAK_IDENTIFIERS


@dataclass(frozen=True)
class SourceRef:
    """Stable pointer back into the original upload."""

    source_id: str
    row: int | None = None  # 1-based data row for CSV / line for JSONL
    start: int | None = None  # character range for email text
    end: int | None = None

    def provenance_key(self) -> tuple:
        return (self.source_id, self.row, self.start, self.end)

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in self.__dict__.items() if v is not None}


@dataclass(frozen=True)
class NormalizedEvent:
    """One observation in time.

    `identifiers` holds namespaced values such as ``campus:device_b``. A missing
    identifier is simply absent: two missing values never match.
    """

    external_id: str
    kind: str  # a source plugin kind; built-ins are SourceKind values
    occurred_at: datetime
    original_timestamp: str
    ref: SourceRef
    identifiers: dict[str, str] = field(default_factory=dict)
    attributes: dict[str, Any] = field(default_factory=dict)
    event_id: str | None = None  # database ID once stored

    @property
    def key(self) -> str:
        return self.event_id or self.external_id


@dataclass
class RowError:
    row: int
    field: str | None
    message: str
    code: str

    def as_dict(self) -> dict[str, Any]:
        return {"row": self.row, "field": self.field, "message": self.message, "code": self.code}


@dataclass
class ParseResult:
    events: list[NormalizedEvent]
    errors: list[RowError]
    total_rows: int


class TimestampError(ValueError):
    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code


def parse_timestamp(raw: str) -> datetime:
    """Parse an ISO 8601 timestamp that carries an explicit offset; return UTC.

    Ambiguous (offset-free) timestamps are rejected rather than guessed.
    """
    value = (raw or "").strip()
    if not value:
        raise TimestampError("Timestamp is missing.", "TIMESTAMP_MISSING")
    if value.endswith(("Z", "z")):
        value = value[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise TimestampError(
            f"'{raw}' is not an ISO 8601 timestamp.", "TIMESTAMP_INVALID"
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise TimestampError(
            "Timestamp needs a timezone offset, for example 2026-03-02T09:00:00+00:00.",
            "TIMESTAMP_OFFSET_MISSING",
        )
    return parsed.astimezone(UTC)


def namespaced(namespace: str, value: str | None) -> str | None:
    """Prefix an identifier with its namespace; blank values stay unknown."""
    if value is None:
        return None
    cleaned = str(value).strip()
    if not cleaned:
        return None
    return f"{namespace}:{cleaned}"
