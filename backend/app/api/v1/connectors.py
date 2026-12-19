from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import csrf_guard, current_user, get_db, request_id
from app.core.settings import Settings, get_settings
from app.db.models import Connector, User
from app.plugins.registry import get_registry
from app.schemas import api as s
from app.services import connectors as svc

router = APIRouter(tags=["connectors"])
BUILTIN_SOURCES = {"email", "sign_in", "network"}


@router.get("/plugins", response_model=s.PluginsOut)
def list_plugins(user: User = Depends(current_user)):
    registry = get_registry()
    return s.PluginsOut(
        sources=[s.SourceTypeOut(kind=p.kind, label=p.label, description=p.description,
                                 extensions=list(p.extensions), version=p.version,
                                 builtin=p.kind in BUILTIN_SOURCES)
                 for p in registry.sources.values()],
        connectors=[s.ConnectorTypeOut(kind=p.kind, label=p.label, description=p.description,
                                       version=p.version) for p in registry.connectors.values()],
        problems=registry.problems if user.role == "administrator" else [],
    )


def connector_out(c: Connector, stats: dict, settings: Settings) -> s.ConnectorOut:
    plugin = get_registry().connector(c.kind)
    return s.ConnectorOut(
        id=c.id, kind=c.kind, label=plugin.label if plugin else c.kind, config=c.config,
        enabled=c.enabled, location=svc.location_hint(c, settings), created_by=c.created_by,
        created_at=c.created_at, last_polled_at=c.last_polled_at, last_status=c.last_status,
        last_error=c.last_error, poll_pending=c.poll_requested_at is not None,
        imported_count=stats.get("imported", 0), rejected_count=stats.get("rejected", 0))


@router.post("/cases/{case_id}/connectors", status_code=201, response_model=s.ConnectorOut,
             dependencies=[Depends(csrf_guard)])
def create(case_id: str, body: s.ConnectorCreate, user: User = Depends(current_user),
           db: Session = Depends(get_db), settings: Settings = Depends(get_settings),
           rid: str = Depends(request_id)):
    connector = svc.create_connector(db, user, case_id, body.kind, body.config, rid)
    return connector_out(connector, {}, settings)


@router.get("/cases/{case_id}/connectors", response_model=list[s.ConnectorOut])
def list_(case_id: str, user: User = Depends(current_user), db: Session = Depends(get_db),
          settings: Settings = Depends(get_settings)):
    connectors, stats = svc.list_connectors(db, user, case_id)
    return [connector_out(c, stats.get(c.id, {}), settings) for c in connectors]


@router.put("/cases/{case_id}/connectors/{connector_id}", response_model=s.ConnectorOut,
            dependencies=[Depends(csrf_guard)])
def update(case_id: str, connector_id: str, body: s.ConnectorUpdate,
           user: User = Depends(current_user), db: Session = Depends(get_db),
           settings: Settings = Depends(get_settings), rid: str = Depends(request_id)):
    c = svc.set_enabled(db, user, case_id, connector_id, body.enabled, rid)
    _, stats = svc.list_connectors(db, user, case_id)
    return connector_out(c, stats.get(c.id, {}), settings)


@router.post("/cases/{case_id}/connectors/{connector_id}/poll", status_code=202,
             response_model=s.ConnectorOut, dependencies=[Depends(csrf_guard)])
def poll(case_id: str, connector_id: str, user: User = Depends(current_user),
         db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    c = svc.request_poll(db, user, case_id, connector_id)
    _, stats = svc.list_connectors(db, user, case_id)
    return connector_out(c, stats.get(c.id, {}), settings)


@router.get("/cases/{case_id}/connectors/{connector_id}/files",
            response_model=list[s.ConnectorFileOut])
def files(case_id: str, connector_id: str, limit: int | None = Query(None),
          user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [s.ConnectorFileOut(id=f.id, file_key=f.file_key, kind=f.kind, status=f.status,
                               message=f.message, size=f.size, source_id=f.source_id,
                               run_id=f.run_id, created_at=f.created_at)
            for f in svc.list_files(db, user, case_id, connector_id, limit)]
