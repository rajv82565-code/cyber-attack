from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.dependencies import csrf_guard, current_user, get_db, request_id
from app.api.v1.serializers import run_summary
from app.db.models import User
from app.schemas import api as s
from app.services import cases as svc

router = APIRouter(tags=["cases"])


@router.get("/dashboard", response_model=s.DashboardOut)
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return s.DashboardOut(**svc.dashboard_counts(db, user))


@router.post("/cases", status_code=201, response_model=s.CaseOut,
             dependencies=[Depends(csrf_guard)])
def create_case(body: s.CaseCreate, user: User = Depends(current_user),
                db: Session = Depends(get_db), rid: str = Depends(request_id)):
    case = svc.create_case(db, user, body.title, body.description, rid)
    return s.CaseOut(id=case.id, title=case.title, description=case.description,
                     status=case.status, created_at=case.created_at, my_permission="analyst")


@router.get("/cases", response_model=s.CasePage)
def list_cases(status: str | None = None, limit: int | None = Query(None),
               cursor: str | None = None, user: User = Depends(current_user),
               db: Session = Depends(get_db)):
    page, nxt = svc.list_cases(db, user, status, limit, cursor)
    return s.CasePage(items=[s.CaseOut(id=c.id, title=c.title, description=c.description,
                                       status=c.status, created_at=c.created_at,
                                       my_permission=perm) for c, perm in page],
                      next_cursor=nxt)


@router.get("/cases/{case_id}", response_model=s.CaseDetail)
def get_case(case_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    case, member, actions, n_sources, latest = svc.case_detail(db, user, case_id)
    return s.CaseDetail(id=case.id, title=case.title, description=case.description,
                        status=case.status, created_at=case.created_at,
                        my_permission=member.permission, permitted_actions=actions,
                        source_count=n_sources,
                        latest_run=run_summary(latest) if latest else None)


@router.put("/cases/{case_id}/members", status_code=204, dependencies=[Depends(csrf_guard)])
def set_member(case_id: str, body: s.MemberIn, user: User = Depends(current_user),
               db: Session = Depends(get_db), rid: str = Depends(request_id)):
    svc.add_member(db, user, case_id, body.user_id, body.permission, rid)
