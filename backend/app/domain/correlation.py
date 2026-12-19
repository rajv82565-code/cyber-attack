"""Candidate link generation.

Proposes pairs of events for the verifier to judge. Candidate generation is deliberately
generous: the verifier owns the final status. Work is bounded by a sorted sliding window
so cost grows with events-per-window rather than all pairs.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from app.domain.evidence import COMPARABLE_IDENTIFIERS, NormalizedEvent


@dataclass(frozen=True)
class CandidatePair:
    left: NormalizedEvent
    right: NormalizedEvent
    shared_identifiers: tuple[str, ...]
    gap_seconds: float


def ordered(a: NormalizedEvent, b: NormalizedEvent) -> tuple[NormalizedEvent, NormalizedEvent]:
    """Order an undirected pair consistently: earlier first, then by key."""
    return (a, b) if (a.occurred_at, a.key) <= (b.occurred_at, b.key) else (b, a)


def shared_identifiers(a: NormalizedEvent, b: NormalizedEvent) -> tuple[str, ...]:
    shared = []
    for name in COMPARABLE_IDENTIFIERS:
        left, right = a.identifiers.get(name), b.identifiers.get(name)
        if left is not None and right is not None and left == right:
            shared.append(name)
    return tuple(shared)


def same_provenance(a: NormalizedEvent, b: NormalizedEvent) -> bool:
    return a.ref.provenance_key() == b.ref.provenance_key()


def propose_candidates(
    events: list[NormalizedEvent],
    window: timedelta,
    require_shared_identifier: bool = False,
) -> list[CandidatePair]:
    """Return pairs whose timestamps fall within `window`.

    With ``require_shared_identifier`` only pairs sharing at least one comparable
    identifier (including weak ones like a gateway) are returned.
    """
    ordered_events = sorted(events, key=lambda e: (e.occurred_at, e.key))
    pairs: list[CandidatePair] = []
    start = 0
    for i, current in enumerate(ordered_events):
        while ordered_events[start].occurred_at < current.occurred_at - window:
            start += 1
        for j in range(start, i):
            earlier = ordered_events[j]
            if same_provenance(earlier, current):
                continue  # one source row observed twice is one observation
            shared = shared_identifiers(earlier, current)
            if require_shared_identifier and not shared:
                continue
            left, right = ordered(earlier, current)
            gap = (right.occurred_at - left.occurred_at).total_seconds()
            pairs.append(CandidatePair(left, right, shared, gap))
    return pairs
