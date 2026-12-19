"""Append-only human decisions against one version of a link."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, Unprocessable
from app.db.models import Link, Review, User
from app.services.access import audit, case_for

DECISIONS = ("confirm", "reject", "uncertain")


def link_history(db: Session, user: User, case_id: str, link_id: str):
    case, _ = case_for(db, user, case_id, "view")
    link = db.scalars(select(Link).where(Link.id == link_id, Link.case_id == case.id)).first()
    if link is None:
        raise NotFound("Link not found in this case.", "LINK_NOT_FOUND")
    reviews = db.scalars(select(Review).where(Review.link_id == link.id)
                         .order_by(Review.revision)).all()
    return link, reviews


def append_review(db: Session, user: User, case_id: str, link_id: str, decision: str,
                  rationale: str, expected_revision: int, request_id: str) -> Review:
    case, _ = case_for(db, user, case_id, "review")
    link = db.scalars(select(Link).where(Link.id == link_id, Link.case_id == case.id)
                      .with_for_update()).first()
    if link is None:
        raise NotFound("Link not found in this case.", "LINK_NOT_FOUND")
    if decision not in DECISIONS:
        raise Unprocessable("Decision must be confirm, reject or uncertain.", "DECISION_INVALID",
                            [{"field": "decision"}])
    if len(rationale.strip()) < 5:
        raise Unprocessable("Give a short reason for the decision.", "RATIONALE_REQUIRED",
                            [{"field": "rationale"}])
    current = db.scalar(select(func.max(Review.revision)).where(Review.link_id == link.id)) or 0
    if expected_revision != current:
        latest = db.scalars(select(Review).where(Review.link_id == link.id,
                                                 Review.revision == current)).first()
        raise Conflict(
            "Someone recorded a newer decision on this link. Compare it with your draft.",
            "REVIEW_REVISION_CONFLICT",
            extra={"latest": None if latest is None else {
                "revision": latest.revision, "decision": latest.decision,
                "rationale": latest.rationale, "reviewer_id": latest.reviewer_id,
                "created_at": latest.created_at.isoformat()}})
    review = Review(link_id=link.id, reviewer_id=user.id, decision=decision,
                    rationale=rationale.strip(), revision=current + 1)
    db.add(review)
    try:
        db.flush()
    except IntegrityError as exc:  # concurrent writer won the race on (link_id, revision)
        raise Conflict("Someone recorded a decision at the same time. Reload and try again.",
                       "REVIEW_REVISION_CONFLICT") from exc
    audit(db, user, "review.append", case.id, request_id)
    return review
