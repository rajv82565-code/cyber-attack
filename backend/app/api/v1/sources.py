from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.orm import Session

from app.adapters.storage import PrivateStorage
from app.api.dependencies import csrf_guard, current_user, get_db, get_storage, request_id
from app.api.v1.serializers import event_out, source_out
from app.core.errors import PayloadTooLarge
from app.core.settings import Settings, get_settings
from app.db.models import User
from app.schemas import api as s
from app.services import sources as svc

router = APIRouter(tags=["sources"])


@router.post("/cases/{case_id}/sources", status_code=201, response_model=s.SourceOut,
             dependencies=[Depends(csrf_guard)])
async def upload(case_id: str, kind: str = Form(...), namespace: str = Form("case"),
                 file: UploadFile = File(...), user: User = Depends(current_user),
                 db: Session = Depends(get_db), storage: PrivateStorage = Depends(get_storage),
                 settings: Settings = Depends(get_settings), rid: str = Depends(request_id)):
    data = await file.read(settings.max_upload_bytes + 1)
    await file.close()  # temporary spool file is cleaned up even on rejection
    if len(data) > settings.max_upload_bytes:
        raise PayloadTooLarge(f"Files can be up to {settings.max_upload_bytes // 1048576} MB.",
                              "UPLOAD_TOO_LARGE", extra={"max_bytes": settings.max_upload_bytes})
    source, _ = svc.upload_source(db, storage, user, case_id, kind, file.filename or "", data,
                                  namespace, settings.max_upload_bytes, rid)
    return source_out(source)


@router.get("/cases/{case_id}/sources", response_model=list[s.SourceOut])
def list_sources(case_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [source_out(x) for x in svc.list_sources(db, user, case_id)]


@router.get("/cases/{case_id}/events", response_model=s.EventPage)
def list_events(case_id: str, source_id: str | None = None, start: datetime | None = None,
                end: datetime | None = None, limit: int | None = Query(None),
                cursor: str | None = None, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    page, nxt = svc.list_events(db, user, case_id, source_id, start, end, limit, cursor)
    return s.EventPage(items=[event_out(e) for e in page], next_cursor=nxt)


@router.get("/cases/{case_id}/events/{event_id}", response_model=s.EvidenceExcerpt)
def get_event(case_id: str, event_id: str, user: User = Depends(current_user),
              db: Session = Depends(get_db), storage: PrivateStorage = Depends(get_storage),
              rid: str = Depends(request_id)):
    event, source, snippet = svc.event_detail(db, storage, user, case_id, event_id, rid)
    return s.EvidenceExcerpt(event=event_out(event),
                             source_filename=source.filename if source else None,
                             excerpt=snippet, available=snippet is not None)
