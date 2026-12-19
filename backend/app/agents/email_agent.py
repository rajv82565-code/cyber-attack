"""Email agent: extracts suspicious language and metadata.

Message content is untrusted data. Links are reported as text only and never opened.
"""

from __future__ import annotations

import re

from app.agents.contracts import AgentFinding, EvidenceRefModel
from app.domain.evidence import NormalizedEvent
from app.domain.scoring import email_severity

AGENT_VERSION = "1.0.0"

INDICATORS: dict[str, re.Pattern[str]] = {
    "urgency": re.compile(r"\b(urgent|immediately|within 24 hours|act now|asap)\b", re.I),
    "credential_request": re.compile(r"\b(password|verify your (account|identity)|log ?in|sign ?in)\b", re.I),
    "account_threat": re.compile(r"\b(suspend(ed)?|locked|deactivat\w+|disabled)\b", re.I),
    "payment_request": re.compile(r"\b(gift card|wire transfer|bank details|invoice attached)\b", re.I),
    "embedded_link": re.compile(r"https?://\S+", re.I),
    "attachment_lure": re.compile(r"\b(open the attachment|see attached|enable macros)\b", re.I),
}


def analyze(event: NormalizedEvent, run_id: str, finding_id: str) -> AgentFinding:
    body = str(event.attributes.get("body") or "")
    subject = str(event.attributes.get("subject") or "")
    text = f"{subject}\n{body}"
    found = [name for name, pattern in INDICATORS.items() if pattern.search(text)]
    severity = email_severity(len(found))
    recipient = event.identifiers.get("account_id", "unknown").split(":", 1)[-1]
    if found:
        observation = (f"Message to account {recipient} shows {len(found)} suspicious "
                       f"indicator(s): {', '.join(i.replace('_', ' ') for i in found)}.")
        assessment = "suspicious" if len(found) >= 2 else "needs_review"
    else:
        observation = f"Message to account {recipient} shows no suspicious language."
        assessment = "benign"
    missing = [] if event.attributes.get("sender") else ["sender"]
    return AgentFinding(
        run_id=run_id, agent="email", agent_version=AGENT_VERSION, finding_id=finding_id,
        event_ids=[event.key], observation=observation,
        evidence_refs=[EvidenceRefModel(**event.ref.as_dict())], missing_fields=missing,
        assessment=assessment, severity=severity.value, indicators=found,
    )
