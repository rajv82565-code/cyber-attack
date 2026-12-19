"""Network agent: summarises recorded activity per device and session.

It reads existing records only and never contacts recorded destinations.
"""

from __future__ import annotations

from app.agents.contracts import AgentFinding, EvidenceRefModel
from app.domain.evidence import NormalizedEvent
from app.domain.scoring import network_severity

AGENT_VERSION = "1.0.0"


def analyze(event: NormalizedEvent, run_id: str, finding_id: str) -> AgentFinding:
    event_type = str(event.attributes.get("event_type"))
    device = event.identifiers.get("device_id", "unknown").split(":", 1)[-1]
    session = event.identifiers.get("session_id")
    severity = network_severity(event_type)
    where = f" in session {session.split(':', 1)[-1]}" if session else ""
    label = event_type.replace("_", " ")
    article = "an" if label[:1].lower() in "aeiou" else "a"
    observation = f"Device {device} recorded {article} {label} event{where}."
    if event.attributes.get("bytes"):
        observation += f" {event.attributes['bytes']:,} bytes were recorded."
    return AgentFinding(
        run_id=run_id, agent="network", agent_version=AGENT_VERSION, finding_id=finding_id,
        event_ids=[event.key], observation=observation,
        evidence_refs=[EvidenceRefModel(**event.ref.as_dict())],
        missing_fields=[] if session else ["session_id"],
        assessment="suspicious" if severity.value == "high" else
                   "needs_review" if severity.value == "medium" else "benign",
        severity=severity.value, indicators=[event_type] if severity.value != "info" else [],
    )
