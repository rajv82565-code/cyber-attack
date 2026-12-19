"""Sign-in agent: summarises outcome and whether the device is familiar for the account.

Device history comes only from earlier sign-ins in the case. Missing history is labelled
explicitly rather than treated as "unfamiliar".
"""

from __future__ import annotations

from app.agents.contracts import AgentFinding, EvidenceRefModel
from app.domain.evidence import NormalizedEvent
from app.domain.scoring import sign_in_severity

AGENT_VERSION = "1.0.0"


def analyze_all(events: list[NormalizedEvent], run_id: str, next_id) -> list[AgentFinding]:
    findings = []
    history: dict[str, set[str]] = {}
    for event in sorted(events, key=lambda e: (e.occurred_at, e.key)):
        account = event.identifiers.get("account_id")
        device = event.identifiers.get("device_id")
        outcome = str(event.attributes.get("outcome", "unknown"))
        seen = history.get(account or "", set())
        missing: list[str] = []
        if not device:
            device_known = None
            missing.append("device_id")
        elif not seen:
            device_known = None
            missing.append("previous_device_history")
        else:
            device_known = device in seen
        short_acct = (account or "unknown").split(":", 1)[-1]
        short_dev = (device or "an unrecorded device").split(":", 1)[-1]
        parts = [f"Account {short_acct} sign-in {outcome} on device {short_dev}."]
        if device_known is False:
            parts.append("This device was not seen for the account earlier in the case.")
        if not event.identifiers.get("session_id"):
            missing.append("session_id")
        severity = sign_in_severity(outcome, device_known)
        assessment = ("suspicious" if outcome != "success" and device_known is False
                      else "needs_review" if severity.value in ("medium", "low") else "benign")
        findings.append(AgentFinding(
            run_id=run_id, agent="sign_in", agent_version=AGENT_VERSION, finding_id=next_id(),
            event_ids=[event.key], observation=" ".join(parts),
            evidence_refs=[EvidenceRefModel(**event.ref.as_dict())], missing_fields=missing,
            assessment=assessment, severity=severity.value,
            indicators=[i for i, on in (("failed_outcome", outcome != "success"),
                                        ("unfamiliar_device", device_known is False)) if on],
        ))
        if account and device:
            history.setdefault(account, set()).add(device)
    return findings
