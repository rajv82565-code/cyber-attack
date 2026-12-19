"""Explicit ORM -> response mappings (one place, so field names stay consistent)."""

from __future__ import annotations

from app.db.models import Event, Link, Review, Run, Source
from app.schemas import api as s


def event_out(e: Event) -> s.EventOut:
    return s.EventOut(id=e.id, external_id=e.external_id, source_id=e.source_id, kind=e.kind,
                      occurred_at=e.occurred_at, original_timestamp=e.original_timestamp,
                      identifiers=e.identifiers, source_ref=e.source_ref,
                      attributes={k: v for k, v in e.attributes.items() if k != "body"})


def source_out(src: Source) -> s.SourceOut:
    return s.SourceOut(id=src.id, kind=src.kind, filename=src.filename, namespace=src.namespace,
                       content_hash=src.content_hash, parser_version=src.parser_version,
                       total_rows=src.total_rows, accepted_rows=src.accepted_rows,
                       rejected_count=src.rejected_count,
                       rejected=[s.RowErrorOut(**r) for r in src.rejected],
                       created_at=src.created_at)


def run_summary(r: Run) -> s.RunSummary:
    return s.RunSummary(id=r.id, state=r.state, mode=r.mode, created_at=r.created_at,
                        finished_at=r.finished_at)


def run_out(r: Run, source_ids: list[str]) -> s.RunOut:
    return s.RunOut(**run_summary(r).model_dump(), config_version=r.config_version,
                    model_version=r.model_version, config=r.config, stages=r.stages,
                    coverage=r.coverage or {}, failure_reason=r.failure_reason,
                    source_ids=source_ids)


def review_out(r: Review) -> s.ReviewOut:
    return s.ReviewOut(id=r.id, link_id=r.link_id, reviewer_id=r.reviewer_id,
                       decision=r.decision, rationale=r.rationale, revision=r.revision,
                       created_at=r.created_at)


def link_out(link: Link, events: dict[str, Event], latest: Review | None) -> s.LinkOut:
    def ev(eid: str) -> s.LinkEventOut:
        e = events[eid]
        return s.LinkEventOut(id=e.id, external_id=e.external_id, kind=e.kind,
                              occurred_at=e.occurred_at)

    return s.LinkOut(id=link.id, run_id=link.run_id, left=ev(link.left_event_id),
                     right=ev(link.right_event_id), relation=link.relation, status=link.status,
                     reasons=link.reasons, explanation=link.explanation,
                     explanation_generated=link.explanation_generated,
                     verifier_version=link.verifier_version,
                     latest_review=review_out(latest) if latest else None,
                     revision=latest.revision if latest else 0)
