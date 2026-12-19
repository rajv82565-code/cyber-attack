"""Redacted, versioned reports. The stored run report is combined with current human
decisions at read time, so a reload always shows both the system's and the reviewer's view."""

from __future__ import annotations

import html

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Conflict
from app.db.models import Link, Review, User
from app.services.access import audit, case_for
from app.services.runs import get_run


def build_report(db: Session, user: User, case_id: str, run_id: str, request_id: str) -> dict:
    case_for(db, user, case_id, "report")
    run = get_run(db, user, case_id, run_id)
    if run.report is None:
        raise Conflict("The report is not ready yet. Wait for the run to finish.",
                       "REPORT_NOT_READY", extra={"state": run.state})
    link_ids = db.scalars(select(Link.id).where(Link.run_id == run.id)).all()
    reviews = db.scalars(select(Review).where(Review.link_id.in_(link_ids))
                         .order_by(Review.link_id, Review.revision)).all()
    decisions = [{"link_id": r.link_id, "revision": r.revision, "decision": r.decision,
                  "rationale": r.rationale, "reviewer_id": r.reviewer_id,
                  "created_at": r.created_at.isoformat(), "author": "human"} for r in reviews]
    latest = {}
    for d in decisions:
        latest[d["link_id"]] = d
    report = dict(run.report)
    report["run_state"] = run.state
    report["links"] = [{**link, "human_decision": latest.get(link["link_id"])}
                       for link in report["links"]]
    report["review_history"] = decisions
    report["report_version"] = f"{run.id}.r{len(decisions)}"
    audit(db, user, "report.export", case_id, request_id)
    return report


STATUS_LABEL = {"supported": "Supported", "rejected": "Rejected",
                "insufficient": "Insufficient evidence", "needs_review": "Needs review"}


def _cell(value) -> str:
    # Escape, and neutralise spreadsheet formula prefixes in case the HTML is pasted elsewhere.
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@"):
        text = "'" + text
    return html.escape(text)


def render_html(report: dict) -> str:
    rows = "".join(
        f"<tr><td>{_cell(link['left'])} &harr; {_cell(link['right'])}</td>"
        f"<td>{_cell(STATUS_LABEL.get(link['status'], 'Unknown'))}</td>"
        f"<td>{_cell(link['explanation'])}<br><small>Written by: {_cell(link['author'])}</small></td>"
        f"<td>{_cell((link.get('human_decision') or {}).get('decision', 'No decision yet'))}"
        f"<br><small>{_cell((link.get('human_decision') or {}).get('rationale', ''))}</small></td></tr>"
        for link in report["links"])
    obs = "".join(f"<li><b>{_cell(o['severity'].upper())}</b> [{_cell(o['agent'])}] "
                  f"{_cell(o['observation'])} <small>(written by {_cell(o['author'])})</small></li>"
                  for o in report["key_observations"])
    checks = "".join(f"<li>{_cell(c)}</li>" for c in report["suggested_next_checks"])
    stages = ", ".join(report["incomplete_stages"])
    incomplete = f"<p class='warn'>Incomplete stages: {_cell(stages)}</p>" if stages else ""
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>SentinelMesh report {_cell(report['case_id'])}</title>
<style>body{{font:14px system-ui;max-width:960px;margin:2rem auto;color:#111}}
table{{border-collapse:collapse;width:100%}}
td,th{{border:1px solid #ccc;padding:6px;vertical-align:top;text-align:left}}
.warn{{background:#fff4d6;padding:8px}}</style></head><body>
<h1>{_cell(report['case_title'])}</h1>
<p>Case {_cell(report['case_id'])} · Run {_cell(report['run_id'])} ({_cell(report['run_state'])}) ·
Report {_cell(report['report_version'])} · Generated {_cell(report['generated_at'])}</p>
{incomplete}
<h2>Key observations</h2><ul>{obs}</ul>
<h2>Links</h2><table>
<tr><th>Events</th><th>System status</th><th>Explanation</th><th>Human decision</th></tr>
{rows}</table>
<h2>Missing evidence</h2><p>{_cell(', '.join(report['missing_evidence']) or 'None recorded')}</p>
<h2>Suggested next checks</h2><ul>{checks}</ul>
<h2>Versions</h2><pre>{_cell(report['versions'])}</pre>
</body></html>"""
