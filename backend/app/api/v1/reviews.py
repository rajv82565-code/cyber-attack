from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import csrf_guard, current_user, get_db, request_id
from app.api.v1.serializers import link_out, review_out
from app.db.models import Event, User
from app.schemas import api as s
from app.services import reviews as svc

router = APIRouter(tags=["reviews"])


@router.get("/cases/{case_id}/links/{link_id}", response_model=s.LinkDetail)
def get_link(case_id: str, link_id: str, user: User = Depends(current_user),
             db: Session = Depends(get_db)):
    link, history = svc.link_history(db, user, case_id, link_id)
    events = {e.id: e for e in db.scalars(select(Event).where(
        Event.id.in_([link.left_event_id, link.right_event_id])))}
    base = link_out(link, events, history[-1] if history else None)
    return s.LinkDetail(**base.model_dump(), history=[review_out(r) for r in history])


@router.post("/cases/{case_id}/links/{link_id}/reviews", status_code=201,
             response_model=s.ReviewOut, dependencies=[Depends(csrf_guard)])
def add_review(case_id: str, link_id: str, body: s.ReviewCreate,
               user: User = Depends(current_user), db: Session = Depends(get_db),
               rid: str = Depends(request_id)):
    review = svc.append_review(db, user, case_id, link_id, body.decision, body.rationale,
                               body.expected_revision, rid)
    return review_out(review)
