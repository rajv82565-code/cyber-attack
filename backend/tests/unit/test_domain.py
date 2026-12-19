from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.adapters.model_client import FakeModelClient
from app.adapters.parsers import excerpt, parse_email, parse_network, parse_sign_in
from app.agents import verification_agent
from app.domain.correlation import propose_candidates
from app.domain.evidence import (
    NormalizedEvent,
    SourceKind,
    SourceRef,
    TimestampError,
    parse_timestamp,
)
from app.domain.scoring import reliability_estimate
from app.domain.verification import LinkStatus, baseline_link, verify_link

FIXTURES = Path(__file__).parents[1] / "fixtures" / "demo"
WINDOW = timedelta(minutes=15)
NS = "campus"


def load(name: str) -> str:
    return (FIXTURES / name).read_text()


def demo_events(sign_in="sign_in.csv", network="network.jsonl"):
    events = []
    events += parse_email(load("email.txt"), "src_01", NS).events
    events += parse_sign_in(load(sign_in), "src_02", NS).events
    events += parse_network(load(network), "src_03", NS).events
    return events


def event(eid, minute, row=None, source="s", **ids):
    return NormalizedEvent(
        external_id=eid, kind=SourceKind.SIGN_IN,
        occurred_at=datetime(2026, 3, 2, 9, minute, tzinfo=UTC), original_timestamp="",
        ref=SourceRef(source, row=row if row is not None else minute),
        identifiers={k: f"{NS}:{v}" for k, v in ids.items()},
    )


def statuses(verified):
    return {(v.pair.left.external_id, v.pair.right.external_id): v.result.status for v in verified}


# --- timestamps -------------------------------------------------------------

def test_timestamps_normalize_to_utc_and_keep_original():
    assert parse_timestamp("2026-03-02T14:30:00+05:30") == datetime(2026, 3, 2, 9, 0, tzinfo=UTC)
    assert parse_timestamp("2026-03-02T09:00:00Z").tzinfo is UTC


@pytest.mark.parametrize("raw,code", [
    ("2026-03-02 09:06:00", "TIMESTAMP_OFFSET_MISSING"),
    ("", "TIMESTAMP_MISSING"),
    ("yesterday", "TIMESTAMP_INVALID"),
])
def test_ambiguous_timestamps_are_rejected(raw, code):
    with pytest.raises(TimestampError) as err:
        parse_timestamp(raw)
    assert err.value.code == code


# --- parsers ----------------------------------------------------------------

def test_parsers_return_row_errors_with_reasons():
    result = parse_sign_in(load("sign_in_bad_rows.csv"), "src", NS)
    assert [e.external_id for e in result.events] == ["E2"]
    assert [(e.row, e.code) for e in result.errors] == [
        (2, "TIMESTAMP_OFFSET_MISSING"), (3, "FIELD_REQUIRED")]
    assert result.total_rows == 3


def test_email_parser_keeps_text_range_for_excerpt():
    text = load("email.txt")
    [e1] = parse_email(text, "src_01", NS).events
    assert e1.external_id == "E1"
    assert "Verify your account" in excerpt(SourceKind.EMAIL, text, e1.ref.as_dict())


def test_blank_identifier_stays_unknown():
    [e2] = parse_sign_in(load("sign_in_no_session.csv"), "s", NS).events
    assert "session_id" not in e2.identifiers


# --- correlation and verification ------------------------------------------

def test_baseline_groups_all_three_demo_events():
    pairs = propose_candidates(demo_events(), WINDOW)
    linked = {(p.left.external_id, p.right.external_id) for p in pairs
              if baseline_link(p, WINDOW.total_seconds()).status == LinkStatus.SUPPORTED}
    assert linked == {("E1", "E2"), ("E1", "E3"), ("E2", "E3")}


def test_verifier_keeps_e2_e3_and_separates_e1():
    result = statuses(verification_agent.run(demo_events(), WINDOW).pairs)
    assert result[("E2", "E3")] == LinkStatus.SUPPORTED
    assert result[("E1", "E2")] == LinkStatus.REJECTED  # account A vs account B
    assert result[("E1", "E3")] == LinkStatus.INSUFFICIENT  # nothing comparable


def test_missing_session_makes_e2_e3_uncertain_and_says_why():
    run = verification_agent.run(
        demo_events("sign_in_no_session.csv", "network_no_session.jsonl"), WINDOW)
    by_pair = {(v.pair.left.external_id, v.pair.right.external_id): v for v in run.pairs}
    e2e3 = by_pair[("E2", "E3")]
    assert e2e3.result.status == LinkStatus.INSUFFICIENT
    assert any(r.kind == "missing" and r.field == "session_id" for r in e2e3.result.reasons)
    assert "session" in e2e3.explanation.lower()


def test_missing_ids_never_match():
    a, b = event("A", 0), event("B", 1)
    [pair] = propose_candidates([a, b], WINDOW)
    assert pair.shared_identifiers == ()
    assert verify_link(pair, 900).status == LinkStatus.INSUFFICIENT


def test_shared_gateway_alone_is_insufficient():
    [pair] = propose_candidates([event("A", 0, gateway="gw"), event("B", 2, gateway="gw")], WINDOW)
    result = verify_link(pair, 900)
    assert result.status == LinkStatus.INSUFFICIENT
    assert any("does not identify" in r.message for r in result.reasons)


def test_conflicting_identities_stay_separate():
    [pair] = propose_candidates([event("A", 0, account_id="x"), event("B", 1, account_id="y")],
                                WINDOW)
    result = verify_link(pair, 900)
    assert result.status == LinkStatus.REJECTED and result.relation == "same_account"


def test_strong_agreement_with_conflict_needs_review():
    a = event("A", 0, session_id="s1", device_id="d1", account_id="x")
    b = event("B", 1, session_id="s1", device_id="d1", account_id="y")
    [pair] = propose_candidates([a, b], WINDOW)
    assert verify_link(pair, 900).status == LinkStatus.NEEDS_REVIEW


def test_alias_mapping_resolves_account_conflict():
    a = event("A", 0, session_id="s1", device_id="d1", account_id="x")
    b = event("B", 1, session_id="s1", device_id="d1", account_id="x_alt")
    [pair] = propose_candidates([a, b], WINDOW)
    mapping = {f"{NS}:x_alt": f"{NS}:x"}
    assert verify_link(pair, 900, mapping).status == LinkStatus.SUPPORTED


def test_duplicate_evidence_counts_once():
    a = event("A", 0, row=5, source="src", session_id="s1", device_id="d1")
    duplicate = event("A-copy", 0, row=5, source="src", session_id="s1", device_id="d1")
    assert propose_candidates([a, duplicate], WINDOW) == []


def test_events_outside_window_are_not_candidates():
    assert propose_candidates([event("A", 0), event("B", 30)], WINDOW) == []


def test_identifier_namespaces_do_not_collide():
    a = NormalizedEvent("A", SourceKind.SIGN_IN, datetime(2026, 3, 2, 9, tzinfo=UTC), "",
                        SourceRef("s1", row=1), {"device_id": "vpn:d1", "session_id": "vpn:s"})
    b = NormalizedEvent("B", SourceKind.NETWORK, datetime(2026, 3, 2, 9, 1, tzinfo=UTC), "",
                        SourceRef("s2", row=1), {"device_id": "lab:d1", "session_id": "lab:s"})
    [pair] = propose_candidates([a, b], WINDOW)
    assert verify_link(pair, 900).status != LinkStatus.SUPPORTED


# --- model safety -----------------------------------------------------------

def test_model_timeout_keeps_deterministic_result_and_flags_stage():
    run = verification_agent.run(demo_events(), WINDOW, FakeModelClient(fail=True))
    assert run.model_failed
    assert statuses(run.pairs)[("E2", "E3")] == LinkStatus.SUPPORTED
    assert not any(v.explanation_generated for v in run.pairs)


def test_invented_identifier_in_model_draft_is_discarded():
    run = verification_agent.run(demo_events(), WINDOW,
                                 FakeModelClient(reply="Linked through device_zz9 and session_99."))
    assert run.discarded_drafts == 3
    assert not any(v.explanation_generated for v in run.pairs)


def test_reliability_estimate_matches_guide_example():
    assert reliability_estimate(18, 20) == pytest.approx(19 / 22)
    assert round(reliability_estimate(18, 20), 3) == 0.864
