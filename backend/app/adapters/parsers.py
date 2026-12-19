"""Source parsers: raw upload text -> normalized events plus row-level errors.

Parsers never execute, open or fetch anything referenced in the content.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections.abc import Callable

from app.domain.evidence import (
    NormalizedEvent,
    ParseResult,
    RowError,
    SourceKind,
    SourceRef,
    TimestampError,
    namespaced,
    parse_timestamp,
)

PARSER_VERSION = "1.0.0"
MAX_RETURNED_ERRORS = 50

EMAIL_SEPARATOR = re.compile(r"^-{5,}\s*$", re.MULTILINE)
HEADER_LINE = re.compile(r"^([A-Za-z][A-Za-z0-9-]*):\s?(.*)$")


def parse_email(text: str, source_id: str, namespace: str) -> ParseResult:
    """Parse one or more plain-text messages separated by a line of five or more dashes.

    Required headers: Message-ID, To, Date. A blank line separates headers from body.
    """
    events: list[NormalizedEvent] = []
    errors: list[RowError] = []
    blocks: list[tuple[int, int]] = []
    cursor = 0
    for match in EMAIL_SEPARATOR.finditer(text):
        blocks.append((cursor, match.start()))
        cursor = match.end()
    blocks.append((cursor, len(text)))
    blocks = [(s, e) for s, e in blocks if text[s:e].strip()]

    for index, (start, end) in enumerate(blocks, start=1):
        block = text[start:end]
        head, sep, body = block.strip("\n").partition("\n\n")
        headers: dict[str, str] = {}
        for line in head.splitlines():
            m = HEADER_LINE.match(line.strip())
            if m:
                headers[m.group(1).lower()] = m.group(2).strip()
        missing = [h for h in ("message-id", "to", "date") if not headers.get(h)]
        if missing:
            errors.append(
                RowError(index, missing[0], f"Message {index} is missing {', '.join(missing)}.",
                         "EMAIL_HEADER_MISSING")
            )
            continue
        if not body.strip():
            errors.append(RowError(index, "body", f"Message {index} has no body.", "EMAIL_BODY_MISSING"))
            continue
        try:
            occurred = parse_timestamp(headers["date"])
        except TimestampError as exc:
            errors.append(RowError(index, "date", str(exc), exc.code))
            continue
        identifiers = {"account_id": namespaced(namespace, headers["to"])}
        events.append(
            NormalizedEvent(
                external_id=headers["message-id"].strip("<>"),
                kind=SourceKind.EMAIL,
                occurred_at=occurred,
                original_timestamp=headers["date"],
                ref=SourceRef(source_id, row=index, start=start, end=end),
                identifiers={k: v for k, v in identifiers.items() if v},
                attributes={
                    "sender": headers.get("from"),
                    "subject": headers.get("subject"),
                    "body": body.strip(),
                },
            )
        )
    return ParseResult(events, errors, len(blocks))


SIGN_IN_REQUIRED = ("event_id", "occurred_at", "account_id", "outcome")


def parse_sign_in(text: str, source_id: str, namespace: str) -> ParseResult:
    reader = csv.DictReader(io.StringIO(text))
    fields = [f.strip() for f in (reader.fieldnames or [])]
    missing_cols = [c for c in SIGN_IN_REQUIRED if c not in fields]
    if missing_cols:
        return ParseResult([], [RowError(0, missing_cols[0],
                           f"CSV header is missing column(s): {', '.join(missing_cols)}.",
                           "CSV_COLUMNS_MISSING")], 0)
    events, errors, total = [], [], 0
    for row_number, raw in enumerate(reader, start=1):
        total += 1
        row = {(k or "").strip(): (v or "").strip() for k, v in raw.items()}
        empty = [c for c in SIGN_IN_REQUIRED if not row.get(c)]
        if empty:
            errors.append(RowError(row_number, empty[0], f"Row {row_number} needs {empty[0]}.",
                                   "FIELD_REQUIRED"))
            continue
        try:
            occurred = parse_timestamp(row["occurred_at"])
        except TimestampError as exc:
            errors.append(RowError(row_number, "occurred_at", f"Row {row_number}: {exc}", exc.code))
            continue
        ids = {
            "account_id": namespaced(namespace, row.get("account_id")),
            "device_id": namespaced(namespace, row.get("device_id")),
            "session_id": namespaced(namespace, row.get("session_id")),
            "gateway": namespaced(namespace, row.get("gateway")),
        }
        events.append(NormalizedEvent(
            external_id=row["event_id"], kind=SourceKind.SIGN_IN, occurred_at=occurred,
            original_timestamp=row["occurred_at"], ref=SourceRef(source_id, row=row_number),
            identifiers={k: v for k, v in ids.items() if v},
            attributes={"outcome": row["outcome"].lower()},
        ))
    return ParseResult(events, errors, total)


NETWORK_REQUIRED = ("event_id", "occurred_at", "device_id", "event_type")


def parse_network(text: str, source_id: str, namespace: str) -> ParseResult:
    events, errors, total = [], [], 0
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        total += 1
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            errors.append(RowError(line_number, None, f"Line {line_number} is not valid JSON.",
                                   "JSON_INVALID"))
            continue
        if not isinstance(record, dict):
            errors.append(RowError(line_number, None, f"Line {line_number} must be a JSON object.",
                                   "JSON_NOT_OBJECT"))
            continue
        empty = [f for f in NETWORK_REQUIRED if not str(record.get(f) or "").strip()]
        if empty:
            errors.append(RowError(line_number, empty[0], f"Line {line_number} needs {empty[0]}.",
                                   "FIELD_REQUIRED"))
            continue
        try:
            occurred = parse_timestamp(str(record["occurred_at"]))
        except TimestampError as exc:
            errors.append(RowError(line_number, "occurred_at", f"Line {line_number}: {exc}",
                                   exc.code))
            continue
        ids = {
            "device_id": namespaced(namespace, record.get("device_id")),
            "session_id": namespaced(namespace, record.get("session_id")),
        }
        byte_count = record.get("bytes")
        events.append(NormalizedEvent(
            external_id=str(record["event_id"]), kind=SourceKind.NETWORK, occurred_at=occurred,
            original_timestamp=str(record["occurred_at"]), ref=SourceRef(source_id, row=line_number),
            identifiers={k: v for k, v in ids.items() if v},
            attributes={
                "event_type": str(record["event_type"]),
                "destination": record.get("destination"),
                "bytes": byte_count if isinstance(byte_count, int) else None,
            },
        ))
    return ParseResult(events, errors, total)


PARSERS: dict[SourceKind, Callable[[str, str, str], ParseResult]] = {
    SourceKind.EMAIL: parse_email,
    SourceKind.SIGN_IN: parse_sign_in,
    SourceKind.NETWORK: parse_network,
}


def parse_source(kind: SourceKind, text: str, source_id: str, namespace: str) -> ParseResult:
    return PARSERS[kind](text, source_id, namespace)


def excerpt(kind: SourceKind, text: str, ref: dict) -> str | None:
    """Return the original text an event came from, or None if it no longer exists."""
    if kind == SourceKind.EMAIL and "start" in ref and "end" in ref:
        return text[ref["start"]:ref["end"]].strip("\n")
    row = ref.get("row")
    if row is None:
        return None
    lines = text.splitlines()
    if kind == SourceKind.SIGN_IN:
        # Row 1 is the first data row; keep the header for context.
        if row < 1 or row >= len(lines):
            return None
        return f"{lines[0]}\n{lines[row]}"
    if 1 <= row <= len(lines):
        return lines[row - 1]
    return None
