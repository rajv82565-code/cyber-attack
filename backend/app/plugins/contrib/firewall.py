"""Example third-party plugin: firewall logs.

Written only against the public plugin API (`app.plugins.base`, the evidence types and the
finding contract). It is loaded the same way an external package would be, through the
EXTRA_PLUGINS setting, and could equally be published as its own package with an entry point
in the `sentinelmesh.source_plugins` group. See docs/plugins.md.

Format: CSV with event_id, occurred_at, device_id, action; optional session_id,
destination, port.
"""

from __future__ import annotations

import csv
import io

from app.agents.contracts import AgentFinding, EvidenceRefModel
from app.domain.evidence import (
    NormalizedEvent,
    ParseResult,
    RowError,
    SourceRef,
    TimestampError,
    namespaced,
    parse_timestamp,
)
from app.plugins.base import SourcePlugin

REQUIRED = ("event_id", "occurred_at", "device_id", "action")
RISKY_PORTS = {"22", "23", "445", "3389", "4444"}


class FirewallPlugin(SourcePlugin):
    kind = "firewall"
    label = "Firewall log (CSV)"
    description = "CSV with event_id, occurred_at, device_id, action; optional session_id, destination, port."
    extensions = (".csv", ".log")
    version = "1.0.0"

    def parse(self, text: str, source_id: str, namespace: str) -> ParseResult:
        reader = csv.DictReader(io.StringIO(text))
        columns = [c.strip() for c in reader.fieldnames or []]
        missing = [c for c in REQUIRED if c not in columns]
        if missing:
            return ParseResult([], [RowError(0, missing[0], f"CSV header is missing: {', '.join(missing)}.",
                                             "CSV_COLUMNS_MISSING")], 0)
        events, errors, total = [], [], 0
        for n, raw in enumerate(reader, start=1):
            total += 1
            row = {(k or "").strip(): (v or "").strip() for k, v in raw.items()}
            empty = [c for c in REQUIRED if not row.get(c)]
            if empty:
                errors.append(RowError(n, empty[0], f"Row {n} needs {empty[0]}.", "FIELD_REQUIRED"))
                continue
            try:
                occurred = parse_timestamp(row["occurred_at"])
            except TimestampError as exc:
                errors.append(RowError(n, "occurred_at", f"Row {n}: {exc}", exc.code))
                continue
            ids = {"device_id": namespaced(namespace, row["device_id"]),
                   "session_id": namespaced(namespace, row.get("session_id"))}
            events.append(NormalizedEvent(
                external_id=row["event_id"], kind=self.kind, occurred_at=occurred,
                original_timestamp=row["occurred_at"], ref=SourceRef(source_id, row=n),
                identifiers={k: v for k, v in ids.items() if v},
                attributes={"action": row["action"].lower(), "destination": row.get("destination") or None,
                            "port": row.get("port") or None},
            ))
        return ParseResult(events, errors, total)

    def excerpt(self, text, ref):
        lines = text.splitlines()
        row = ref.get("row")
        if not isinstance(row, int) or row < 1 or row >= len(lines):
            return None
        return f"{lines[0]}\n{lines[row]}"

    def analyze(self, events, run_id, next_id) -> list[AgentFinding]:
        findings = []
        for e in events:
            action, port = e.attributes.get("action"), e.attributes.get("port")
            device = e.identifiers.get("device_id", "unknown").split(":", 1)[-1]
            indicators = []
            if action in ("blocked", "deny", "denied", "drop"):
                indicators.append("blocked_connection")
            if port in RISKY_PORTS:
                indicators.append(f"sensitive_port_{port}")
            severity = "high" if len(indicators) >= 2 else "medium" if indicators else "info"
            target = f" to {e.attributes['destination']}" if e.attributes.get("destination") else ""
            port_text = f" on port {port}" if port else ""
            findings.append(AgentFinding(
                run_id=run_id, agent=self.kind, agent_version=self.version, finding_id=next_id(),
                event_ids=[e.key],
                observation=f"Firewall {action} a connection from device {device}{target}{port_text}.",
                evidence_refs=[EvidenceRefModel(**e.ref.as_dict())],
                missing_fields=[] if e.identifiers.get("session_id") else ["session_id"],
                assessment="suspicious" if severity == "high" else
                           "needs_review" if severity == "medium" else "benign",
                severity=severity, indicators=indicators,
            ))
        return findings
