from __future__ import annotations

from fastapi import APIRouter, Depends, Header, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import csrf_guard, current_user, get_db, request_id
from app.api.v1.serializers import link_out, run_out
from app.core.settings import Settings, get_settings
from app.db.models import Finding, FindingEvent, RunSource, User
from app.schemas import api as s
from app.services import runs as svc

router = APIRouter(tags=["runs"])


@router.post("/cases/{case_id}/runs", status_code=202, response_model=s.RunAccepted,
             dependencies=[Depends(csrf_guard)])
def start_run(case_id: str, body: s.RunCreate, response: Response,
              idempotency_key: str | None = Header(None, max_length=120),
              user: User = Depends(current_user), db: Session = Depends(get_db),
              settings: Settings = Depends(get_settings), rid: str = Depends(request_id)):
    run, created = svc.create_run(db, settings, user, case_id, body.source_ids, body.mode,
                                  idempotency_key, rid)
    status_url = f"/api/v1/cases/{case_id}/runs/{run.id}"
    response.headers["Location"] = status_url
    if not created:
        response.status_code = 200
    return s.RunAccepted(run_id=run.id, state=run.state, status_url=status_url, request_id=rid)


@router.get("/cases/{case_id}/runs", response_model=list[s.RunOut])
def list_runs(case_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    runs = svc.list_runs(db, user, case_id)
    sources: dict[str, list[str]] = {}
    for run_id, source_id in db.execute(select(RunSource.run_id, RunSource.source_id)
                                        .where(RunSource.run_id.in_([r.id for r in runs]))):
        sources.setdefault(run_id, []).append(source_id)
    return [run_out(r, sorted(sources.get(r.id, []))) for r in runs]


@router.get("/cases/{case_id}/runs/{run_id}", response_model=s.RunOut)
def get_run(case_id: str, run_id: str, user: User = Depends(current_user),
            db: Session = Depends(get_db)):
    run = svc.get_run(db, user, case_id, run_id)
    ids = db.scalars(select(RunSource.source_id).where(RunSource.run_id == run.id)).all()
    return run_out(run, sorted(ids))


@router.get("/cases/{case_id}/runs/{run_id}/findings", response_model=list[s.FindingOut])
def list_findings(case_id: str, run_id: str, user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    run = svc.get_run(db, user, case_id, run_id)
    findings = db.scalars(select(Finding).where(Finding.run_id == run.id)
                          .order_by(Finding.id)).all()
    pairs = db.execute(select(FindingEvent.finding_id, FindingEvent.event_id)
                       .where(FindingEvent.finding_id.in_([f.id for f in findings]))).all()
    by_finding: dict[str, list[str]] = {}
    for fid, eid in pairs:
        by_finding.setdefault(fid, []).append(eid)
    return [s.FindingOut(id=f.id, agent=f.agent, agent_version=f.agent_version,
                         observation=f.observation, assessment=f.assessment, severity=f.severity,
                         indicators=f.indicators, missing_fields=f.missing_fields,
                         evidence_refs=f.evidence_refs, event_ids=by_finding.get(f.id, []),
                         generated=f.generated) for f in findings]


@router.get("/cases/{case_id}/runs/{run_id}/links", response_model=list[s.LinkOut])
def list_links(case_id: str, run_id: str, user: User = Depends(current_user),
               db: Session = Depends(get_db)):
    _, links, events, latest = svc.run_links(db, user, case_id, run_id)
    return [link_out(link, events, latest.get(link.id)) for link in links]
