"""Case-level authorization. Checked on every request, including excerpts, exports and runs."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.db.models import AuditEvent, Case, CaseMember, User

ACTIONS_BY_PERMISSION = {
    "analyst": {"view", "upload", "run", "report", "assign"},
    "reviewer": {"view", "review", "report"},
}


def case_for(db: Session, user: User, case_id: str, action: str) -> tuple[Case, CaseMember]:
    """Return the case if the caller holds `action` on it.

    Non-members and members lacking the action both get the same 404, so the API never
    reveals whether a private case exists. Administrators need explicit membership too.
    """
    row = db.execute(
        select(Case, CaseMember)
        .join(CaseMember, CaseMember.case_id == Case.id)
        .where(Case.id == case_id, CaseMember.user_id == user.id)
    ).first()
    if row is None or action not in ACTIONS_BY_PERMISSION.get(row[1].permission, set()):
        raise NotFound("Case not found or not available to you.", "CASE_NOT_FOUND")
    return row[0], row[1]


def permitted_actions(member: CaseMember) -> list[str]:
    return sorted(ACTIONS_BY_PERMISSION.get(member.permission, set()))


def audit(db: Session, actor: User, action: str, case_id: str | None, request_id: str | None):
    db.add(AuditEvent(actor_id=actor.id, case_id=case_id, action=action, request_id=request_id))
