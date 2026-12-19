"""Connected sources: configure connectors and import what they find.

The connector plugin only *finds* files. Everything else is core and identical to a manual
upload: size and format checks, parsing, private storage, audit, and access checks against
the user who created the connector (re-checked on every poll).
"""

from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.adapters.storage import PrivateStorage
from app.core.errors import AppError, Conflict, NotFound, Unprocessable
from app.core.settings import Settings
from app.db.models import Connector, ConnectorFile, Source, User
from app.plugins.base import ConnectorConfigError, IncomingFile
from app.plugins.registry import get_registry
from app.services import runs as runs_service
from app.services import sources as sources_service
from app.services.access import audit, case_for
from app.services.pagination import clamp_limit

logger = logging.getLogger("sentinelmesh.connectors")


def now() -> datetime:
    return datetime.now(UTC)


# ---- configuration ----------------------------------------------------------------------

def create_connector(db: Session, user: User, case_id: str, kind: str, config: dict,
                     request_id: str) -> Connector:
    case, _ = case_for(db, user, case_id, "upload")
    registry = get_registry()
    plugin = registry.connector(kind)
    if plugin is None:
        raise Unprocessable(f"Unknown connector type. Available: {', '.join(sorted(registry.connectors))}.",
                            "CONNECTOR_KIND_UNKNOWN", [{"field": "kind"}])
    try:
        clean = plugin.validate_config(config or {}, case.id)
    except ConnectorConfigError as exc:
        raise Unprocessable(str(exc), "CONNECTOR_CONFIG_INVALID", [{"field": exc.field}]) from exc
    if clean.get("kind") and registry.source(clean["kind"]) is None:
        raise Unprocessable("That source type is not installed.", "SOURCE_KIND_UNSUPPORTED",
                            [{"field": "kind"}])
    target = str(clean.get("folder") or clean.get("target") or case.id)
    if db.scalar(select(Connector.id).where(Connector.kind == kind, Connector.target == target)):
        raise Conflict("Another connector already uses that folder. Choose a different name.",
                       "CONNECTOR_TARGET_TAKEN")
    try:
        plugin.prepare(clean)
    except ConnectorConfigError as exc:
        raise Unprocessable(str(exc), "CONNECTOR_CONFIG_INVALID", [{"field": exc.field}]) from exc
    except OSError as exc:
        raise Unprocessable("The inbox folder could not be created on the server.",
                            "CONNECTOR_PREPARE_FAILED") from exc
    connector = Connector(case_id=case.id, kind=kind, target=target, config=clean,
                          created_by=user.id, poll_requested_at=now())
    db.add(connector)
    try:
        db.flush()
    except IntegrityError as exc:
        raise Conflict("Another connector already uses that folder.", "CONNECTOR_TARGET_TAKEN") from exc
    audit(db, user, "connector.create", case.id, request_id)
    return connector


def _get(db: Session, user: User, case_id: str, connector_id: str, action: str) -> Connector:
    case, _ = case_for(db, user, case_id, action)
    connector = db.scalars(select(Connector).where(Connector.id == connector_id,
                                                   Connector.case_id == case.id)).first()
    if connector is None:
        raise NotFound("Connector not found in this case.", "CONNECTOR_NOT_FOUND")
    return connector


def list_connectors(db: Session, user: User, case_id: str):
    case, _ = case_for(db, user, case_id, "view")
    connectors = db.scalars(select(Connector).where(Connector.case_id == case.id)
                            .order_by(Connector.created_at)).all()
    counts = dict.fromkeys([c.id for c in connectors])
    rows = db.execute(select(ConnectorFile.connector_id, ConnectorFile.status, func.count())
                      .where(ConnectorFile.connector_id.in_(list(counts)))
                      .group_by(ConnectorFile.connector_id, ConnectorFile.status)).all()
    stats = {cid: {"imported": 0, "rejected": 0} for cid in counts}
    for cid, status, n in rows:
        stats[cid][status] = n
    return connectors, stats


def set_enabled(db: Session, user: User, case_id: str, connector_id: str, enabled: bool,
                request_id: str) -> Connector:
    connector = _get(db, user, case_id, connector_id, "upload")
    connector.enabled = enabled
    if enabled:
        connector.poll_requested_at = now()
        connector.last_status, connector.last_error = "waiting", None
    audit(db, user, "connector.enable" if enabled else "connector.disable", case_id, request_id)
    return connector


def request_poll(db: Session, user: User, case_id: str, connector_id: str) -> Connector:
    connector = _get(db, user, case_id, connector_id, "upload")
    if not connector.enabled:
        raise Conflict("Turn the connector on before checking for files.", "CONNECTOR_DISABLED")
    connector.poll_requested_at = now()
    return connector


def list_files(db: Session, user: User, case_id: str, connector_id: str, limit: int | None):
    connector = _get(db, user, case_id, connector_id, "view")
    return db.scalars(select(ConnectorFile).where(ConnectorFile.connector_id == connector.id)
                      .order_by(ConnectorFile.created_at.desc()).limit(clamp_limit(limit))).all()


def location_hint(connector: Connector, settings: Settings) -> str:
    if connector.kind == "folder_watch":
        return f"{settings.watch_root.rstrip('/')}/{connector.config.get('folder')}"
    return connector.target


# ---- polling (worker) -------------------------------------------------------------------

def due_connectors(db: Session, settings: Settings, limit: int = 10) -> list[Connector]:
    """Lock connectors that are due. SKIP LOCKED lets several workers share the work."""
    cutoff = now() - timedelta(seconds=settings.connector_poll_seconds)
    return list(db.scalars(
        select(Connector).where(Connector.enabled.is_(True)).where(or_(
            Connector.poll_requested_at.is_not(None),
            Connector.last_polled_at.is_(None),
            Connector.last_polled_at < cutoff,
        )).order_by(Connector.last_polled_at.nulls_first()).limit(limit)
        .with_for_update(skip_locked=True)
    ))


def _already_seen(db: Session, connector: Connector, f: IncomingFile) -> bool:
    return db.scalar(select(ConnectorFile.id).where(
        ConnectorFile.connector_id == connector.id, ConnectorFile.file_key == f.key,
        ConnectorFile.size == f.size, ConnectorFile.modified_at == f.modified_at)) is not None


def _record(db: Session, connector: Connector, f: IncomingFile, digest: str, status: str,
            message: str, source_id: str | None = None) -> ConnectorFile | None:
    row = ConnectorFile(connector_id=connector.id, file_key=f.key[:500], content_hash=digest,
                        size=f.size, modified_at=f.modified_at, kind=f.kind, status=status,
                        message=message[:1000], source_id=source_id)
    try:
        with db.begin_nested():
            db.add(row)
    except IntegrityError:
        return None  # same version already recorded (e.g. touched without changes)
    return row


def poll_connector(db: Session, connector: Connector, settings: Settings,
                   storage: PrivateStorage) -> dict:
    """Import new files for one connector. Runs inside the caller's transaction."""
    registry = get_registry()
    result = {"imported": 0, "rejected": 0}
    connector.last_polled_at = now()
    connector.poll_requested_at = None
    plugin = registry.connector(connector.kind)
    if plugin is None:
        connector.last_status, connector.last_error = "error", "The connector plugin is not installed."
        return result
    creator = db.get(User, connector.created_by)
    try:
        case_for(db, creator, connector.case_id, "upload")
    except NotFound:
        # Access is re-checked on every poll: a removed analyst's connector stops importing.
        connector.enabled = False
        connector.last_status = "error"
        connector.last_error = "Turned off: its creator no longer has upload access to this case."
        return result

    imported: list[ConnectorFile] = []
    try:
        incoming = list(plugin.discover(connector.config, registry.sources))
    except Exception as exc:  # noqa: BLE001 - plugin code; report, don't crash the worker
        connector.last_status = "error"
        connector.last_error = f"Could not read the inbox ({type(exc).__name__})."
        return result

    for f in incoming:
        if _already_seen(db, connector, f):
            continue
        if f.size > settings.max_upload_bytes:
            if _record(db, connector, f, f"unread:{f.size}:{f.modified_at}", "rejected",
                       f"File is larger than {settings.max_upload_bytes // 1048576} MB."):
                result["rejected"] += 1
            continue
        try:
            data = f.read()
        except OSError:
            continue  # vanished or locked; try again next poll
        digest = hashlib.sha256(data).hexdigest()
        if db.scalar(select(ConnectorFile.id).where(ConnectorFile.connector_id == connector.id,
                                                    ConnectorFile.file_key == f.key,
                                                    ConnectorFile.content_hash == digest)):
            continue  # same content, new timestamp
        if f.kind is None:
            if _record(db, connector, f, digest, "rejected",
                       "Could not tell the record type. Put the file in a subfolder named after "
                       f"its type ({', '.join(sorted(registry.sources))})."):
                result["rejected"] += 1
            continue
        try:
            with db.begin_nested():
                source, _ = sources_service.upload_source(
                    db, storage, creator, connector.case_id, f.kind, f.filename, data,
                    connector.config.get("namespace", "case"), settings.max_upload_bytes,
                    f"conn_{connector.id[-12:]}")
        except AppError as exc:
            if _record(db, connector, f, digest, "rejected", exc.detail):
                result["rejected"] += 1
            continue
        message = f"{source.accepted_rows} of {source.total_rows} records accepted"
        if source.rejected_count:
            message += f"; {source.rejected_count} rejected"
        row = _record(db, connector, f, digest, "imported", message + ".", source.id)
        if row:
            imported.append(row)
            result["imported"] += 1

    connector.last_status, connector.last_error = "ok", None
    if imported and connector.config.get("auto_run", True):
        _start_run(db, connector, creator, settings, imported)
    if result["imported"] or result["rejected"]:
        logger.info("connector_polled", extra={"job_id": connector.id, "result_code": str(result)})
    return result


def _start_run(db: Session, connector: Connector, creator: User, settings: Settings,
               imported: list[ConnectorFile]) -> None:
    source_ids = list(db.scalars(select(Source.id).where(Source.case_id == connector.case_id)))
    batch = hashlib.sha256("|".join(sorted(r.id for r in imported)).encode()).hexdigest()[:24]
    try:
        with db.begin_nested():
            run, _ = runs_service.create_run(db, settings, creator, connector.case_id, source_ids,
                                             "verified", f"connector:{connector.id}:{batch}",
                                             f"conn_{connector.id[-12:]}")
    except AppError as exc:
        connector.last_error = f"Files imported, but analysis was not started: {exc.detail}"
        return
    for row in imported:
        row.run_id = run.id
