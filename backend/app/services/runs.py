"""Starting runs, run history, link listing."""

from __future__ import annotations

import hashlib
import json

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.adapters.model_client import PROMPT_VERSION
from app.adapters.parsers import PARSER_VERSION
from app.core.errors import Conflict, NotFound, RateLimited, Unprocessable
from app.core.settings import Settings
from app.db.models import Event, IdempotencyKey, Job, Link, Review, Run, RunSource, Source, User
from app.domain.scoring import SCORING_VERSION
from app.domain.verification import VERIFIER_VERSION
from app.services.access import audit, case_for

ACTIVE_STATES = ("queued", "running")
TERMINAL_STATES = ("completed", "partial", "failed", "cancelled")
STAGES = ("agents", "verify", "report")
MODES = ("verified", "baseline")


def config_snapshot(settings: Settings, mode: str) -> dict:
    return {
        "mode": mode,
        "correlation_window_minutes": settings.correlation_window_minutes,
        "parser_version": PARSER_VERSION,
        "verifier_version": VERIFIER_VERSION,
        "scoring_version": SCORING_VERSION,
        "prompt_version": PROMPT_VERSION if settings.model_enabled else None,
        "reliability_weights": None,  # not used in v1; recorded for reproducibility
    }


def create_run(db: Session, settings: Settings, user: User, case_id: str, source_ids: list[str],
               mode: str, idempotency_key: str | None, request_id: str) -> tuple[Run, bool]:
    """Create run + source snapshot + first job in one transaction. Returns (run, created)."""
    case, _ = case_for(db, user, case_id, "run")
    if mode not in MODES:
        raise Unprocessable("mode must be verified or baseline.", "MODE_INVALID", [{"field": "mode"}])
    ids = sorted(set(source_ids))
    if not ids:
        raise Unprocessable("Choose at least one source.", "SOURCES_REQUIRED",
                            [{"field": "source_ids"}])
    request_hash = hashlib.sha256(json.dumps([case.id, ids, mode]).encode()).hexdigest()

    if idempotency_key:
        prior = db.get(IdempotencyKey, (user.id, "create_run", idempotency_key))
        if prior:
            if prior.request_hash != request_hash:
                raise Conflict("This Idempotency-Key was already used with a different request.",
                               "IDEMPOTENCY_KEY_REUSED")
            return db.get(Run, prior.resource_id), False

    found = db.scalars(select(Source.id).where(Source.case_id == case.id, Source.id.in_(ids))).all()
    unknown = sorted(set(ids) - set(found))
    if unknown:
        raise Unprocessable("Some sources do not belong to this case.", "SOURCE_NOT_IN_CASE",
                            [{"field": "source_ids", "value": s} for s in unknown])
    active = db.scalar(select(func.count()).select_from(Run)
                       .where(Run.created_by == user.id, Run.state.in_(ACTIVE_STATES))) or 0
    if active >= settings.max_active_runs_per_user:
        raise RateLimited("You have too many runs in progress. Try again when one finishes.",
                          "TOO_MANY_ACTIVE_RUNS", extra={"retry_after_seconds": 10})

    cfg = config_snapshot(settings, mode)
    run = Run(case_id=case.id, mode=mode, created_by=user.id, config=cfg,
              config_version=hashlib.sha256(json.dumps(cfg, sort_keys=True).encode()).hexdigest()[:12],
              model_version=(settings.ollama_model if settings.model_enabled else "disabled"),
              stages={s: "pending" for s in STAGES})
    db.add(run)
    db.flush()
    db.add_all([RunSource(run_id=run.id, source_id=s) for s in ids])
    db.add(Job(run_id=run.id, stage=STAGES[0]))
    if idempotency_key:
        db.add(IdempotencyKey(user_id=user.id, operation="create_run", key=idempotency_key,
                              request_hash=request_hash, resource_id=run.id))
    audit(db, user, "run.create", case.id, request_id)
    return run, True


def list_runs(db: Session, user: User, case_id: str):
    case, _ = case_for(db, user, case_id, "view")
    return db.scalars(select(Run).where(Run.case_id == case.id)
                      .order_by(Run.created_at.desc())).all()


def get_run(db: Session, user: User, case_id: str, run_id: str) -> Run:
    case, _ = case_for(db, user, case_id, "view")
    run = db.scalars(select(Run).where(Run.id == run_id, Run.case_id == case.id)).first()
    if run is None:
        raise NotFound("Run not found in this case.", "RUN_NOT_FOUND")
    return run


def latest_reviews(db: Session, link_ids: list[str]) -> dict[str, Review]:
    if not link_ids:
        return {}
    latest = (select(Review.link_id, func.max(Review.revision).label("rev"))
              .where(Review.link_id.in_(link_ids)).group_by(Review.link_id).subquery())
    rows = db.scalars(select(Review).join(latest, (Review.link_id == latest.c.link_id)
                                          & (Review.revision == latest.c.rev))).all()
    return {r.link_id: r for r in rows}


def run_links(db: Session, user: User, case_id: str, run_id: str):
    run = get_run(db, user, case_id, run_id)
    links = db.scalars(select(Link).where(Link.run_id == run.id).order_by(Link.id)).all()
    event_ids = {e for link in links for e in (link.left_event_id, link.right_event_id)}
    events = {e.id: e for e in db.scalars(select(Event).where(Event.id.in_(event_ids)))}
    return run, links, events, latest_reviews(db, [link.id for link in links])
