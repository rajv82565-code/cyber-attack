"""Analysis workflow: agents -> verify -> report.

Each stage is a pure-ish function of the run's source snapshot. Stage results are saved
by the worker in the same transaction that marks the job done, guarded by its lease token.
An independent stage failure produces a `partial` run rather than hiding the failure.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.model_client import ModelClient
from app.agents import verification_agent
from app.agents.contracts import AgentFinding, ContractViolation, validate_finding
from app.db.models import Case, Event, Finding, FindingEvent, Link, Run, RunSource, Source
from app.domain.correlation import propose_candidates
from app.domain.evidence import NormalizedEvent, SourceRef
from app.domain.verification import baseline_link
from app.plugins.registry import get_registry

CORE_KINDS = ("email", "sign_in", "network")  # reported as "not provided" when absent


def load_run_events(db: Session, run: Run) -> tuple[list[NormalizedEvent], list[Source]]:
    sources = db.scalars(select(Source).join(RunSource, RunSource.source_id == Source.id)
                         .where(RunSource.run_id == run.id)).all()
    rows = db.scalars(select(Event).where(Event.source_id.in_([s.id for s in sources]),
                                          Event.case_id == run.case_id)
                      .order_by(Event.occurred_at, Event.id)).all()
    events = [NormalizedEvent(
        external_id=r.external_id, kind=r.kind, occurred_at=r.occurred_at,
        original_timestamp=r.original_timestamp, ref=SourceRef(**r.source_ref),
        identifiers=r.identifiers, attributes=r.attributes, event_id=r.id) for r in rows]
    return events, list(sources)


@dataclass
class StageOutput:
    findings: list[AgentFinding] = field(default_factory=list)
    links: list[dict] = field(default_factory=list)
    stage_status: dict[str, str] = field(default_factory=dict)
    coverage: dict | None = None
    report: dict | None = None
    notes: list[str] = field(default_factory=list)


def stage_agents(db: Session, run: Run) -> StageOutput:
    events, sources = load_run_events(db, run)
    out = StageOutput()
    counter = itertools.count(1)

    def next_id() -> str:
        return f"{run.id}_f{next(counter):03d}"

    by_kind: dict[str, list[NormalizedEvent]] = {}
    for e in events:
        by_kind.setdefault(e.kind, []).append(e)
    known_events = {e.key for e in events}
    known_sources = {s.id for s in sources}
    present = {s.kind for s in sources}
    registry = get_registry()
    coverage = {"sources": [], "agents": {}}
    for s in sources:
        coverage["sources"].append({"source_id": s.id, "kind": s.kind, "filename": s.filename,
                                    "accepted_rows": s.accepted_rows,
                                    "rejected_rows": s.rejected_count})

    for kind in CORE_KINDS:
        if kind not in present:
            coverage["agents"][kind] = "not_provided"
    for kind in sorted(present):
        agent = kind
        plugin = registry.source(kind)
        if plugin is None:
            # Evidence exists but its plugin was removed: say so instead of hiding it.
            coverage["agents"][agent] = "failed"
            out.notes.append(f"No plugin is installed for '{kind}' records; they were not analyzed.")
            continue
        try:
            produced = plugin.analyze(by_kind.get(kind, []), run.id, next_id)
            accepted = []
            for f in produced:
                if f.agent != kind:
                    raise ContractViolation("A plugin reported findings for another type.",
                                            "FINDING_WRONG_AGENT")
                accepted.append(validate_finding(f, run.id, known_events, known_sources))
            out.findings.extend(accepted)  # all or nothing per plugin
            coverage["agents"][agent] = "completed"
        except Exception as exc:  # noqa: BLE001 - plugin code is outside our control
            # One agent failing must not hide the others' results.
            coverage["agents"][agent] = "failed"
            out.notes.append(f"{agent} agent failed: {getattr(exc, 'code', type(exc).__name__)}")
    out.coverage = coverage
    failed = any(v == "failed" for v in coverage["agents"].values())
    out.stage_status = {"agents": "partial" if failed else "completed"}
    return out


def stage_verify(db: Session, run: Run, model: ModelClient | None) -> StageOutput:
    events, _ = load_run_events(db, run)
    window = timedelta(minutes=run.config["correlation_window_minutes"])
    out = StageOutput()
    if run.mode == "baseline":
        for pair in propose_candidates(events, window):
            result = baseline_link(pair, window.total_seconds())
            out.links.append(_link_row(run, pair, result, "Grouped by time window only (baseline).",
                                       False))
        out.stage_status = {"verify": "completed"}
        return out
    outcome = verification_agent.run(events, window, model)
    for v in outcome.pairs:
        out.links.append(_link_row(run, v.pair, v.result, v.explanation, v.explanation_generated))
    status = {"verify": "completed"}
    if model is not None:
        status["model"] = "failed" if outcome.model_failed else "completed"
        if outcome.model_failed:
            out.notes.append("The local model was unavailable; deterministic explanations kept.")
    out.stage_status = status
    return out


def _link_row(run, pair, result, explanation, generated) -> dict:
    return dict(run_id=run.id, case_id=run.case_id, left_event_id=pair.left.event_id,
                right_event_id=pair.right.event_id, relation=result.relation,
                status=result.status.value, reasons=[r.as_dict() for r in result.reasons],
                explanation=explanation, explanation_generated=generated,
                verifier_version=result.verifier_version)


SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2, "info": 3}


def stage_report(db: Session, run: Run) -> StageOutput:
    case = db.get(Case, run.case_id)
    findings = db.scalars(select(Finding).where(Finding.run_id == run.id)).all()
    links = db.scalars(select(Link).where(Link.run_id == run.id)).all()
    event_ids = {i for link in links for i in (link.left_event_id, link.right_event_id)}
    fe = db.execute(select(FindingEvent.finding_id, FindingEvent.event_id)
                    .where(FindingEvent.finding_id.in_([f.id for f in findings]))).all()
    event_ids |= {e for _, e in fe}
    ext = dict(db.execute(select(Event.id, Event.external_id).where(Event.id.in_(event_ids))).all())
    finding_events: dict[str, list[str]] = {}
    for fid, eid in fe:
        finding_events.setdefault(fid, []).append(ext.get(eid, eid))

    incomplete = [k for k, v in run.stages.items() if v in ("failed", "partial")]
    missing = sorted({m for f in findings for m in (f.missing_fields or [])})
    next_checks = []
    if "session_id" in missing:
        next_checks.append("Request session records for the affected devices to confirm or "
                           "rule out same-session links.")
    if "previous_device_history" in missing:
        next_checks.append("Collect earlier sign-in history so unfamiliar devices can be judged.")
    if any(link.status == "rejected" for link in links):
        next_checks.append("Review suspicious findings on their own: a rejected link does not "
                           "make either event benign.")
    agents = (run.coverage or {}).get("agents", {})
    for agent, state in agents.items():
        if state == "not_provided":
            next_checks.append(f"No {agent.replace('_', '-')} records were provided; "
                               "cross-source conclusions involving them are not possible.")

    report = {
        "report_schema": 1,
        "case_id": case.id, "case_title": case.title, "run_id": run.id, "mode": run.mode,
        "run_created_at": run.created_at.isoformat(),
        "generated_at": datetime.now(UTC).isoformat(),
        "source_coverage": run.coverage,
        "incomplete_stages": incomplete,
        "key_observations": [
            {"finding_id": f.id, "agent": f.agent, "severity": f.severity,
             "observation": f.observation, "events": finding_events.get(f.id, []),
             "author": "model" if f.generated else "system"}
            for f in sorted(findings, key=lambda f: SEVERITY_ORDER.get(f.severity, 9))
        ],
        "links": [
            {"link_id": link.id, "left": ext.get(link.left_event_id),
             "right": ext.get(link.right_event_id), "relation": link.relation,
             "status": link.status, "explanation": link.explanation,
             "author": "model" if link.explanation_generated else "system"}
            for link in links
        ],
        "missing_evidence": missing,
        "versions": {**run.config, "model_version": run.model_version,
                     "config_version": run.config_version,
                     "agent_versions": sorted({f"{f.agent}@{f.agent_version}" for f in findings})},
        "suggested_next_checks": next_checks,
    }
    out = StageOutput(report=report)
    out.stage_status = {"report": "completed"}
    return out


def persist(db: Session, run: Run, stage: str, output: StageOutput) -> None:
    """Write a stage's results. Called inside the worker's lease-checked transaction."""
    if stage == "agents":
        for f in output.findings:
            row = Finding(id=f.finding_id, run_id=run.id, agent=f.agent,
                          agent_version=f.agent_version, observation=f.observation,
                          assessment=f.assessment, severity=f.severity, indicators=f.indicators,
                          missing_fields=f.missing_fields,
                          evidence_refs=[r.model_dump(exclude_none=True) for r in f.evidence_refs],
                          generated=f.generated)
            db.add(row)
            db.flush()
            db.add_all([FindingEvent(finding_id=row.id, event_id=e) for e in f.event_ids])
        run.coverage = output.coverage or {}
    elif stage == "verify":
        db.add_all([Link(**row) for row in output.links])
    elif stage == "report":
        run.report = output.report
    run.stages = {**run.stages, **output.stage_status}
    if output.notes:
        run.stages = {**run.stages, "notes": [*run.stages.get("notes", []), *output.notes]}
