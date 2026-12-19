"""Verification agent: runs the domain verifier over candidate pairs.

It may ask a local model to draft a plain-language explanation. The verifier owns the
status; a model can never change it. Drafted text is checked against the facts and
discarded if it names identifiers that are not in the records.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import timedelta

from app.adapters.model_client import ModelClient, ModelUnavailable
from app.domain.correlation import CandidatePair, propose_candidates
from app.domain.evidence import NormalizedEvent
from app.domain.verification import VerificationResult, verify_link


@dataclass
class VerifiedPair:
    pair: CandidatePair
    result: VerificationResult
    explanation: str
    explanation_generated: bool


def deterministic_explanation(pair: CandidatePair, result: VerificationResult) -> str:
    lead = {
        "supported": "Supported.",
        "rejected": "Rejected.",
        "insufficient": "Not enough evidence.",
        "needs_review": "Needs human review.",
    }[result.status.value]
    details = " ".join(r.message for r in result.reasons if r.kind in ("conflict", "support"))
    missing = [r.message for r in result.reasons if r.kind == "missing"]
    text = f"{lead} {result.summary} {details}".strip()
    if missing and result.status.value != "supported":
        text += " Missing: " + " ".join(missing)
    return text


ID_TOKEN = re.compile(r"\b[A-Za-z]+_[A-Za-z0-9]+\b")


def explanation_is_grounded(text: str, pair: CandidatePair) -> bool:
    """Reject drafted text that mentions identifier-like tokens absent from both records."""
    known = set()
    for event in (pair.left, pair.right):
        known.add(event.external_id)
        known.update(v.split(":", 1)[-1] for v in event.identifiers.values())
    for token in ID_TOKEN.findall(text):
        if token not in known and not token.endswith(("_id", "_session", "_account")):
            return False
    return True


@dataclass
class VerificationRun:
    pairs: list[VerifiedPair]
    model_failed: bool = False
    discarded_drafts: int = 0


def run(
    events: list[NormalizedEvent],
    window: timedelta,
    model: ModelClient | None = None,
) -> VerificationRun:
    outcome = VerificationRun(pairs=[])
    for pair in propose_candidates(events, window):
        result = verify_link(pair, window.total_seconds())
        explanation = deterministic_explanation(pair, result)
        generated = False
        if model is not None and not outcome.model_failed:
            try:
                drafted = model.draft_explanation(pair, result)
            except ModelUnavailable:
                outcome.model_failed = True  # keep deterministic facts, flag the stage
                drafted = None
            if drafted:
                if explanation_is_grounded(drafted, pair):
                    explanation, generated = drafted, True
                else:
                    outcome.discarded_drafts += 1
        outcome.pairs.append(VerifiedPair(pair, result, explanation, generated))
    return outcome
