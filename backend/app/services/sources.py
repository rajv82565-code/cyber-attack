"""Upload validation, parsing and evidence storage."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.adapters.parsers import MAX_RETURNED_ERRORS
from app.adapters.storage import PrivateStorage
from app.core.errors import NotFound, PayloadTooLarge, Unprocessable, UnsupportedMedia
from app.db.models import Event, Source, User
from app.plugins.registry import get_registry
from app.services.access import audit, case_for
from app.services.pagination import clamp_limit, decode_cursor, encode_cursor

ARCHIVE_SIGNATURES = (b"PK\x03\x04", b"\x1f\x8b", b"7z\xbc\xaf", b"Rar!", b"%PDF")
NAMESPACE_RE = re.compile(r"^[a-z0-9_-]{1,60}$")


def upload_source(
    db: Session, storage: PrivateStorage, user: User, case_id: str, kind: str, filename: str,
    data: bytes, namespace: str, max_bytes: int, request_id: str,
):
    case, _ = case_for(db, user, case_id, "upload")
    registry = get_registry()
    plugin = registry.source(kind)
    if plugin is None:
        raise UnsupportedMedia(
            f"Unknown source type. Available: {', '.join(sorted(registry.sources))}.",
            "SOURCE_KIND_UNSUPPORTED")
    if len(data) > max_bytes:
        raise PayloadTooLarge(f"Files can be up to {max_bytes // 1024 // 1024} MB.",
                              "UPLOAD_TOO_LARGE", extra={"max_bytes": max_bytes})
    if not data.strip():
        raise Unprocessable("The file is empty.", "UPLOAD_EMPTY")
    safe_name = (filename or "upload").replace("\\", "/").rsplit("/", 1)[-1][:255]
    if not safe_name.lower().endswith(plugin.extensions):
        raise UnsupportedMedia(
            f"A {plugin.label} source must be a {' or '.join(plugin.extensions)} file.",
            "UPLOAD_FORMAT_UNSUPPORTED")
    if data.startswith(ARCHIVE_SIGNATURES) or b"\x00" in data[:4096]:
        raise UnsupportedMedia("Archives and binary files are not accepted.", "UPLOAD_BINARY")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UnsupportedMedia("Files must be UTF-8 text.", "UPLOAD_ENCODING") from exc
    namespace = (namespace or "case").strip().lower()
    if not NAMESPACE_RE.match(namespace):
        raise Unprocessable("Identity namespace may use lowercase letters, digits, - and _.",
                            "NAMESPACE_INVALID", [{"field": "namespace"}])

    source = Source(case_id=case.id, kind=plugin.kind, filename=safe_name,
                    namespace=namespace, content_hash=hashlib.sha256(data).hexdigest(),
                    storage_key="pending", parser_version=f"{plugin.kind}@{plugin.version}", total_rows=0,
                    accepted_rows=0, uploaded_by=user.id)
    db.add(source)
    db.flush()
    result = plugin.parse(text, source.id, namespace)
    errors = [e.as_dict() for e in result.errors]
    if not result.events:
        raise Unprocessable(
            "No valid records were found." + (f" {errors[0]['message']}" if errors else ""),
            "UPLOAD_NO_VALID_ROWS", errors[:MAX_RETURNED_ERRORS],
            extra={"total_errors": len(errors)})

    source.storage_key = storage.save(data)
    source.total_rows, source.accepted_rows = result.total_rows, len(result.events)
    source.rejected, source.rejected_count = errors[:MAX_RETURNED_ERRORS], len(errors)
    for e in result.events:
        db.add(Event(case_id=case.id, source_id=source.id, external_id=e.external_id,
                     kind=str(e.kind), source_ref=e.ref.as_dict(), occurred_at=e.occurred_at,
                     original_timestamp=e.original_timestamp, identifiers=e.identifiers,
                     attributes=e.attributes))
    audit(db, user, "source.upload", case.id, request_id)
    return source, result


def list_sources(db: Session, user: User, case_id: str):
    case, _ = case_for(db, user, case_id, "view")
    return db.scalars(select(Source).where(Source.case_id == case.id)
                      .order_by(Source.created_at)).all()


def list_events(db: Session, user: User, case_id: str, source_id: str | None,
                start: datetime | None, end: datetime | None, limit: int | None,
                cursor: str | None):
    case, _ = case_for(db, user, case_id, "view")
    limit = clamp_limit(limit)
    q = select(Event).where(Event.case_id == case.id)
    if source_id:
        q = q.where(Event.source_id == source_id)
    if start:
        q = q.where(Event.occurred_at >= start)
    if end:
        q = q.where(Event.occurred_at <= end)
    if cursor:
        ts, eid = decode_cursor(cursor)
        q = q.where(or_(Event.occurred_at > ts, and_(Event.occurred_at == ts, Event.id > eid)))
    rows = db.scalars(q.order_by(Event.occurred_at, Event.id).limit(limit + 1)).all()
    page = rows[:limit]
    nxt = encode_cursor(page[-1].occurred_at, page[-1].id) if len(rows) > limit else None
    return page, nxt


PUBLIC_ATTRIBUTES = {"sender", "subject", "outcome", "event_type", "destination", "bytes"}


def event_detail(db: Session, storage: PrivateStorage, user: User, case_id: str, event_id: str,
                 request_id: str):
    case, _ = case_for(db, user, case_id, "view")
    event = db.scalars(select(Event).where(Event.id == event_id, Event.case_id == case.id)).first()
    if event is None:
        raise NotFound("Event not found in this case.", "EVENT_NOT_FOUND")
    source = db.get(Source, event.source_id)
    text = storage.read_text(source.storage_key) if source else None
    plugin = get_registry().source(event.kind)
    snippet = (plugin.excerpt(text, event.source_ref)
               if text is not None and plugin is not None else None)
    audit(db, user, "event.excerpt_view", case.id, request_id)
    return event, source, snippet
