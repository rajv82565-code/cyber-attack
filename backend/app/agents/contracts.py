"""Structured agent output contract and its validation.

An agent returns observations only. It cannot change permissions, set a link status
or call arbitrary tools. Any claim that references an unknown record is discarded.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Assessment = Literal["benign", "suspicious", "needs_review"]


class EvidenceRefModel(BaseModel):
    source_id: str
    row: int | None = None
    start: int | None = None
    end: int | None = None


class AgentFinding(BaseModel):
    schema_version: Literal[1] = 1
    run_id: str
    agent: str = Field(pattern=r"^[a-z][a-z0-9_]{1,29}$")  # the source plugin kind
    agent_version: str
    finding_id: str
    event_ids: list[str] = Field(min_length=1)
    observation: str = Field(min_length=1, max_length=600)
    evidence_refs: list[EvidenceRefModel] = Field(min_length=1)
    missing_fields: list[str] = []
    assessment: Assessment
    severity: Literal["info", "low", "medium", "high"]
    indicators: list[str] = []
    generated: bool = False  # True when text was drafted by a language model


class ContractViolation(ValueError):
    def __init__(self, message: str, code: str):
        super().__init__(message)
        self.code = code


def validate_finding(
    finding: AgentFinding,
    run_id: str,
    known_event_ids: set[str],
    known_source_ids: set[str],
) -> AgentFinding:
    """Confirm every reference belongs to this case and run."""
    if finding.run_id != run_id:
        raise ContractViolation("Finding belongs to a different run.", "FINDING_WRONG_RUN")
    unknown_events = [e for e in finding.event_ids if e not in known_event_ids]
    if unknown_events:
        raise ContractViolation(f"Unknown event IDs: {unknown_events}", "FINDING_UNKNOWN_EVENT")
    unknown_sources = [r.source_id for r in finding.evidence_refs if r.source_id not in known_source_ids]
    if unknown_sources:
        raise ContractViolation(f"Unknown source IDs: {unknown_sources}", "FINDING_UNKNOWN_SOURCE")
    return finding
