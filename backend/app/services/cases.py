from __future__ import annotations

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import Unprocessable
from app.db.models import Case, CaseMember, Link, Review, Run, Source, User
from app.services.access import audit, case_for, permitted_actions
from app.services.pagination import clamp_limit, decode_cursor, encode_cursor

CASE_STATUSES = {"open", "in_review", "closed"}


def create_case(db: Session, user: User, title: str, description: str | None, request_id: str):
    if user.role not in ("analyst", "administrator"):
        # Reviewers check assigned cases; they don't open new ones.
        raise Unprocessable("Only analysts can create cases.", "ROLE_CANNOT_CREATE_CASE")
    case = Case(title=title.strip(), description=(description or "").strip() or None,
                created_by=user.id)
    db.add(case)
    db.flush()
    db.add(CaseMember(case_id=case.id, user_id=user.id, permission="analyst"))
    audit(db, user, "case.create", case.id, request_id)
    return case


def list_cases(db: Session, user: User, status: str | None, limit: int | None, cursor: str | None):
    limit = clamp_limit(limit)
    if status is not None and status not in CASE_STATUSES:
        raise Unprocessable("Unknown status filter.", "FILTER_INVALID", [{"field": "status"}])
    q = (select(Case, CaseMember.permission).join(CaseMember, CaseMember.case_id == Case.id)
         .where(CaseMember.user_id == user.id))
    if status:
        q = q.where(Case.status == status)
    if cursor:
        ts, cid = decode_cursor(cursor)
        q = q.where(or_(Case.created_at < ts, and_(Case.created_at == ts, Case.id < cid)))
    rows = db.execute(q.order_by(Case.created_at.desc(), Case.id.desc()).limit(limit + 1)).all()
    page = rows[:limit]
    next_cursor = encode_cursor(page[-1][0].created_at, page[-1][0].id) if len(rows) > limit else None
    return page, next_cursor


def case_detail(db: Session, user: User, case_id: str):
    case, member = case_for(db, user, case_id, "view")
    source_count = db.scalar(select(func.count()).select_from(Source).where(Source.case_id == case.id))
    latest_run = db.scalars(select(Run).where(Run.case_id == case.id)
                            .order_by(Run.created_at.desc()).limit(1)).first()
    return case, member, permitted_actions(member), source_count or 0, latest_run


def add_member(db: Session, user: User, case_id: str, member_id: str, permission: str, rid: str):
    case, _ = case_for(db, user, case_id, "assign")
    if permission not in ("analyst", "reviewer"):
        raise Unprocessable("Permission must be analyst or reviewer.", "PERMISSION_INVALID",
                            [{"field": "permission"}])
    target = db.get(User, member_id)
    if target is None:
        raise Unprocessable("That user does not exist.", "USER_UNKNOWN", [{"field": "user_id"}])
    existing = db.get(CaseMember, (case.id, member_id))
    if existing:
        existing.permission = permission
    else:
        db.add(CaseMember(case_id=case.id, user_id=member_id, permission=permission))
    audit(db, user, "case.member_set", case.id, rid)


def dashboard_counts(db: Session, user: User) -> dict:
    member_cases = select(CaseMember.case_id).where(CaseMember.user_id == user.id)
    open_cases = db.scalar(select(func.count()).select_from(Case)
                           .where(Case.id.in_(member_cases), Case.status == "open")) or 0
    incomplete = db.scalar(select(func.count()).select_from(Run)
                           .where(Run.case_id.in_(member_cases),
                                  Run.state.in_(("queued", "running", "partial", "failed")))) or 0
    # Links needing a human: disputed or uncertain, no review yet.
    reviewed = select(Review.link_id)
    awaiting = db.scalar(select(func.count(func.distinct(Link.case_id))).select_from(Link)
                         .where(Link.case_id.in_(member_cases),
                                Link.status.in_(("needs_review", "insufficient", "rejected")),
                                Link.id.not_in(reviewed))) or 0
    return {"open_cases": open_cases, "cases_awaiting_review": awaiting, "incomplete_runs": incomplete}
