"""HTTP request and response types. Field names are snake_case and stay unchanged in the
generated TypeScript client."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

RunState = Literal["queued", "running", "completed", "partial", "failed", "cancelled"]
LinkStatusT = Literal["supported", "rejected", "insufficient", "needs_review"]


class UserOut(BaseModel):
    id: str
    display_name: str
    role: str


class SessionIn(BaseModel):
    user_id: str = Field(min_length=1, max_length=40)


class CaseCreate(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=2000)


class CaseOut(BaseModel):
    id: str
    title: str
    description: str | None
    status: str
    created_at: datetime
    my_permission: str


class CasePage(BaseModel):
    items: list[CaseOut]
    next_cursor: str | None


class RunSummary(BaseModel):
    id: str
    state: RunState
    mode: str
    created_at: datetime
    finished_at: datetime | None


class CaseDetail(CaseOut):
    permitted_actions: list[str]
    source_count: int
    latest_run: RunSummary | None


class MemberIn(BaseModel):
    user_id: str
    permission: Literal["analyst", "reviewer"]


class RowErrorOut(BaseModel):
    row: int
    field: str | None
    message: str
    code: str


class SourceOut(BaseModel):
    id: str
    kind: str
    filename: str
    namespace: str
    content_hash: str
    parser_version: str
    total_rows: int
    accepted_rows: int
    rejected_count: int
    rejected: list[RowErrorOut]
    created_at: datetime


class EventOut(BaseModel):
    id: str
    external_id: str
    source_id: str
    kind: str
    occurred_at: datetime
    original_timestamp: str
    identifiers: dict[str, str]
    attributes: dict[str, Any]
    source_ref: dict[str, Any]


class EventPage(BaseModel):
    items: list[EventOut]
    next_cursor: str | None


class EvidenceExcerpt(BaseModel):
    event: EventOut
    source_filename: str | None
    excerpt: str | None
    available: bool


class RunCreate(BaseModel):
    source_ids: list[str] = Field(min_length=1, max_length=20)
    mode: Literal["verified", "baseline"] = "verified"


class RunAccepted(BaseModel):
    run_id: str
    state: RunState
    status_url: str
    request_id: str


class RunOut(RunSummary):
    config_version: str
    model_version: str
    config: dict[str, Any]
    stages: dict[str, Any]
    coverage: dict[str, Any]
    failure_reason: str | None
    source_ids: list[str]


class FindingOut(BaseModel):
    id: str
    agent: str
    agent_version: str
    observation: str
    assessment: str
    severity: str
    indicators: list[str]
    missing_fields: list[str]
    evidence_refs: list[dict[str, Any]]
    event_ids: list[str]
    generated: bool


class ReviewOut(BaseModel):
    id: str
    link_id: str
    reviewer_id: str
    decision: Literal["confirm", "reject", "uncertain"]
    rationale: str
    revision: int
    created_at: datetime


class LinkEventOut(BaseModel):
    id: str
    external_id: str
    kind: str
    occurred_at: datetime


class LinkOut(BaseModel):
    id: str
    run_id: str
    left: LinkEventOut
    right: LinkEventOut
    relation: str
    status: LinkStatusT
    reasons: list[dict[str, Any]]
    explanation: str
    explanation_generated: bool
    verifier_version: str
    latest_review: ReviewOut | None
    revision: int


class LinkDetail(LinkOut):
    history: list[ReviewOut]


class ReviewCreate(BaseModel):
    decision: Literal["confirm", "reject", "uncertain"]
    rationale: str = Field(min_length=5, max_length=2000)
    expected_revision: int = Field(ge=0)


class DashboardOut(BaseModel):
    open_cases: int
    cases_awaiting_review: int
    incomplete_runs: int


class Problem(BaseModel):
    type: str = "about:blank"
    title: str
    status: int
    detail: str
    code: str
    request_id: str
    errors: list[dict[str, Any]] | None = None


class SourceTypeOut(BaseModel):
    kind: str
    label: str
    description: str
    extensions: list[str]
    version: str
    builtin: bool


class ConnectorTypeOut(BaseModel):
    kind: str
    label: str
    description: str
    version: str


class PluginsOut(BaseModel):
    sources: list[SourceTypeOut]
    connectors: list[ConnectorTypeOut]
    problems: list[str]  # only shown to administrators


class ConnectorCreate(BaseModel):
    kind: str = Field(min_length=2, max_length=30)
    config: dict[str, Any] = {}


class ConnectorUpdate(BaseModel):
    enabled: bool


class ConnectorOut(BaseModel):
    id: str
    kind: str
    label: str
    config: dict[str, Any]
    enabled: bool
    location: str
    created_by: str
    created_at: datetime
    last_polled_at: datetime | None
    last_status: str
    last_error: str | None
    poll_pending: bool
    imported_count: int
    rejected_count: int


class ConnectorFileOut(BaseModel):
    id: str
    file_key: str
    kind: str | None
    status: Literal["imported", "rejected"]
    message: str
    size: int
    source_id: str | None
    run_id: str | None
    created_at: datetime
