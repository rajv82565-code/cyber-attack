"""Evidence verification: the single owner of link status.

The same `verify_link` function is used by the background worker, replays and the
evaluation dashboard.

Decision order (see docs/decisions/0002-verification-rules.md):
1. Conflict check first. A strong identifier present on both sides with different
   values is a contradiction.
   - Contradiction and no strong agreement  -> rejected
   - Contradiction plus strong agreement     -> needs_review
2. Session and device both agree             -> supported
3. Anything weaker (one strong identifier, a shared gateway, or nearby time only)
   -> insufficient, listing the evidence that is missing.

A shared campus gateway can never establish identity on its own: many people use it.
A relationship never implies that one event caused the other.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from app.domain.correlation import CandidatePair
from app.domain.evidence import STRONG_IDENTIFIERS, WEAK_IDENTIFIERS

VERIFIER_VERSION = "1.0.0"

CLAIM_FOR_FIELD = {
    "session_id": "same_session",
    "device_id": "same_device",
    "account_id": "same_account",
    "gateway": "shared_gateway",
}


class LinkStatus(StrEnum):
    SUPPORTED = "supported"
    REJECTED = "rejected"
    INSUFFICIENT = "insufficient"
    NEEDS_REVIEW = "needs_review"


@dataclass(frozen=True)
class Reason:
    kind: str  # "support" | "conflict" | "missing" | "context"
    claim: str
    field: str | None
    message: str
    left_value: str | None = None
    right_value: str | None = None

    def as_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v is not None}


@dataclass
class VerificationResult:
    status: LinkStatus
    relation: str
    reasons: list[Reason] = field(default_factory=list)
    verifier_version: str = VERIFIER_VERSION

    @property
    def summary(self) -> str:
        return SUMMARIES[self.status]


SUMMARIES = {
    LinkStatus.SUPPORTED: "Session and device records agree, with no contradicting record.",
    LinkStatus.REJECTED: "The records contradict this connection.",
    LinkStatus.INSUFFICIENT: "There is not enough identity or session evidence to connect these.",
    LinkStatus.NEEDS_REVIEW: "Some identifiers agree but a trusted record conflicts.",
}


def _short(value: str | None) -> str | None:
    return value.split(":", 1)[1] if value and ":" in value else value


def verify_link(
    pair: CandidatePair,
    window_seconds: float,
    alias_map: dict[str, str] | None = None,
) -> VerificationResult:
    """Judge one candidate pair. Pure function: no I/O."""
    alias_map = alias_map or {}
    left, right = pair.left, pair.right
    supports: list[Reason] = []
    conflicts: list[Reason] = []
    missing: list[Reason] = []
    context: list[Reason] = []

    def resolve(value: str | None) -> str | None:
        return alias_map.get(value, value) if value else None

    for name in STRONG_IDENTIFIERS:
        claim = CLAIM_FOR_FIELD[name]
        lv, rv = resolve(left.identifiers.get(name)), resolve(right.identifiers.get(name))
        label = name.replace("_id", "").replace("_", " ")
        if lv is not None and rv is not None:
            if lv == rv:
                supports.append(Reason("support", claim, name,
                                       f"Both records show {label} {_short(lv)}.", _short(lv), _short(rv)))
            else:
                tail = " and no alias mapping links them." if name == "account_id" else "."
                conflicts.append(Reason("conflict", claim, name,
                                        f"The {label} differs: {_short(lv)} vs {_short(rv)}{tail}",
                                        _short(lv), _short(rv)))
        elif lv is None and rv is None:
            missing.append(Reason("missing", claim, name, f"Neither record has a {label} ID."))
        else:
            side = "first" if lv is None else "second"
            missing.append(Reason("missing", claim, name, f"The {side} record has no {label} ID."))

    for name in WEAK_IDENTIFIERS:
        lv, rv = left.identifiers.get(name), right.identifiers.get(name)
        if lv is not None and lv == rv:
            context.append(Reason("context", CLAIM_FOR_FIELD[name], name,
                                  f"Both passed through gateway {_short(lv)}; a shared gateway "
                                  "does not identify a person or device.", _short(lv), _short(rv)))

    if pair.gap_seconds <= window_seconds:
        context.append(Reason("context", "nearby_time", "occurred_at",
                              f"{int(pair.gap_seconds // 60)} min {int(pair.gap_seconds % 60)} s apart; "
                              "timing alone does not establish a connection."))
    else:
        conflicts.append(Reason("conflict", "nearby_time", "occurred_at",
                                "The timestamps fall outside the correlation window."))

    support_fields = {r.field for r in supports}

    if conflicts:
        relation = next((c.claim for c in conflicts), "related")
        status = LinkStatus.NEEDS_REVIEW if supports else LinkStatus.REJECTED
        return VerificationResult(status, relation, conflicts + supports + context + missing)

    if {"session_id", "device_id"} <= support_fields:
        return VerificationResult(LinkStatus.SUPPORTED, "same_session", supports + context)

    relation = supports[0].claim if supports else "related"
    return VerificationResult(LinkStatus.INSUFFICIENT, relation, supports + missing + context)


def baseline_link(pair: CandidatePair, window_seconds: float) -> VerificationResult:
    """Variant A: time-window rule alone. Kept for comparison, never used for verdicts."""
    if pair.gap_seconds <= window_seconds:
        return VerificationResult(LinkStatus.SUPPORTED, "nearby_time", [
            Reason("context", "nearby_time", "occurred_at", "Within the time window.")])
    return VerificationResult(LinkStatus.INSUFFICIENT, "nearby_time", [])


def shared_identifier_link(pair: CandidatePair, window_seconds: float) -> VerificationResult:
    """Variant C: specialised agents + candidate correlation, no independent verification.

    Supports any nearby pair sharing an identifier, including a weak gateway match.
    """
    if pair.gap_seconds <= window_seconds and pair.shared_identifiers:
        return VerificationResult(LinkStatus.SUPPORTED, "shared_identifier", [])
    return VerificationResult(LinkStatus.INSUFFICIENT, "shared_identifier", [])
