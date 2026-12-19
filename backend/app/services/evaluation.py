"""Offline evaluation on labelled synthetic cases.

Uses the same correlation and verification functions as live runs. Results are kept
separate from live case counts and are never written into case tables.

Variants (section 13):
  A  time-window rules alone
  C  specialised agents + candidate correlation (any shared identifier, no verification)
  D  C plus independent evidence verification
B (single model) and E (reliability weighting) need a model and adjudicated history; they
are reported as "not run" rather than estimated.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

from app.domain.correlation import propose_candidates
from app.domain.evidence import NormalizedEvent, SourceRef
from app.domain.verification import (
    LinkStatus,
    baseline_link,
    shared_identifier_link,
    verify_link,
)

VARIANTS = {
    "A": ("Time-window rules alone", baseline_link),
    "C": ("Agents + candidate correlation", shared_identifier_link),
    "D": ("C + independent verification", verify_link),
}
NOT_RUN = {
    "B": "Single model over the same records: needs a local model; not part of deterministic CI.",
    "E": "D + reliability weighting: needs adjudicated review history; not enough data yet.",
}


def default_dataset_path() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "evaluation" / "datasets" / "synthetic_v1.json"
        if candidate.exists():
            return candidate
    return Path("/srv/evaluation/datasets/synthetic_v1.json")


def to_events(case: dict) -> list[NormalizedEvent]:
    return [NormalizedEvent(
        external_id=e["external_id"], kind=e["kind"],
        occurred_at=datetime.fromisoformat(e["occurred_at"]), original_timestamp=e["occurred_at"],
        ref=SourceRef(e["source_id"], row=e["row"]), identifiers=e["identifiers"],
    ) for e in case["events"]]


def ratio(num: int, den: int) -> float | None:
    return None if den == 0 else round(num / den, 4)


def evaluate_variant(cases: list[dict], judge, window: timedelta) -> dict:
    tp = fp = fn = tn = review = 0
    evaluated = 0
    errors = []
    for case in cases:
        events = to_events(case)
        canonical = {e.external_id: e.external_id.removesuffix("-dup") for e in events}
        true_pairs = {tuple(p) for p in case["labels"]["true_pairs"]}
        predicted, uncertain, seen = set(), set(), set()
        for pair in propose_candidates(events, window):
            key = tuple(sorted((canonical[pair.left.external_id],
                                canonical[pair.right.external_id])))
            if key[0] == key[1] or key in seen:
                continue
            seen.add(key)
            status = judge(pair, window.total_seconds()).status
            if status == LinkStatus.SUPPORTED:
                predicted.add(key)
            elif status in (LinkStatus.NEEDS_REVIEW, LinkStatus.INSUFFICIENT):
                uncertain.add(key)
        # Pair set: every candidate pair plus any true pair the generator missed.
        pair_set = seen | true_pairs
        evaluated += len(pair_set)
        review += len(uncertain)
        for key in pair_set:
            is_true, is_pred = key in true_pairs, key in predicted
            tp += is_true and is_pred
            fp += (not is_true) and is_pred
            fn += is_true and not is_pred
            tn += (not is_true) and not is_pred
            if is_true != is_pred and len(errors) < 8:
                errors.append({"case_id": case["case_id"], "family": case["family"], "pair": key,
                               "error": "false_positive" if is_pred else "false_negative"})
    precision, recall = ratio(tp, tp + fp), ratio(tp, tp + fn)
    f1 = (None if not precision or not recall
          else round(2 * precision * recall / (precision + recall), 4))
    return {"counts": {"true_positive": tp, "false_positive": fp, "false_negative": fn,
                       "true_negative": tn, "evaluated_pairs": evaluated, "review_pairs": review},
            "precision": precision, "recall": recall, "f1": f1,
            "false_positive_rate": ratio(fp, fp + tn), "review_rate": ratio(review, evaluated),
            "example_errors": errors}


def per_family(cases: list[dict], judge, window: timedelta) -> dict:
    fams = sorted({c["family"] for c in cases})
    return {f: evaluate_variant([c for c in cases if c["family"] == f], judge, window)["counts"]
            for f in fams}


@lru_cache(maxsize=4)
def run_evaluation(path: str, split: str = "test") -> dict:
    data = json.loads(Path(path).read_text())
    window = timedelta(minutes=data["correlation_window_minutes"])
    cases = [c for c in data["cases"] if c["split"] == split]
    return {
        "dataset": f"{data['dataset']}_{data['version']}", "split": split, "cases": len(cases),
        "label_definition": data["label_definition"],
        "window_minutes": data["correlation_window_minutes"],
        "variants": {k: {"name": name, **evaluate_variant(cases, judge, window),
                         "by_family": per_family(cases, judge, window)}
                     for k, (name, judge) in VARIANTS.items()},
        "not_run": NOT_RUN,
        "note": "Synthetic data. These numbers show how the pipeline behaves on designed "
                "scenarios; they are not a measure of real-world accuracy.",
    }
