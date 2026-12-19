from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from app.core.settings import get_settings
from app.db.models import Finding, Job, Run
from app.db.session import session_factory
from app.worker import claim_job, process, run_until_idle
from app.workflows import analyze_case
from tests.integration.conftest import HEADERS, demo_case, make_client, work


def test_unauthenticated_requests_get_problem_details():
    client = make_client(None)
    r = client.get("/api/v1/cases")
    assert r.status_code == 401
    assert r.headers["content-type"].startswith("application/problem+json")
    body = r.json()
    assert body["code"] == "SESSION_MISSING" and body["request_id"].startswith("req_")


def test_state_changes_need_csrf_header(analyst):
    r = analyst.post("/api/v1/cases", json={"title": "No header"})
    assert r.status_code == 403 and r.json()["code"] == "CSRF_HEADER_MISSING"


def test_cross_case_access_is_denied_everywhere(analyst, outsider):
    case_id, ids = demo_case(analyst, assign_reviewer=False)
    run_id = analyst.post(f"/api/v1/cases/{case_id}/runs", json={"source_ids": ids},
                          headers=HEADERS).json()["run_id"]
    work()
    event_id = analyst.get(f"/api/v1/cases/{case_id}/events").json()["items"][0]["id"]
    for path in (f"/api/v1/cases/{case_id}", f"/api/v1/cases/{case_id}/events/{event_id}",
                 f"/api/v1/cases/{case_id}/runs/{run_id}",
                 f"/api/v1/cases/{case_id}/runs/{run_id}/report"):
        r = outsider.get(path)
        assert r.status_code == 404, path  # same answer whether or not the case exists
    r = outsider.post(f"/api/v1/cases/{case_id}/runs", json={"source_ids": ids}, headers=HEADERS)
    assert r.status_code == 404
    assert outsider.get("/api/v1/cases").json()["items"] == []


def test_sources_from_another_case_cannot_be_used(analyst):
    case_a, ids_a = demo_case(analyst, assign_reviewer=False)
    case_b, _ = demo_case(analyst, assign_reviewer=False)
    r = analyst.post(f"/api/v1/cases/{case_b}/runs", json={"source_ids": ids_a}, headers=HEADERS)
    assert r.status_code == 422 and r.json()["code"] == "SOURCE_NOT_IN_CASE"


def test_reviewer_cannot_upload_and_analyst_cannot_review(analyst, reviewer):
    case_id, ids = demo_case(analyst)
    r = reviewer.post(f"/api/v1/cases/{case_id}/runs", json={"source_ids": ids}, headers=HEADERS)
    assert r.status_code == 404
    run_id = analyst.post(f"/api/v1/cases/{case_id}/runs", json={"source_ids": ids},
                          headers=HEADERS).json()["run_id"]
    work()
    link_id = analyst.get(f"/api/v1/cases/{case_id}/runs/{run_id}/links").json()[0]["id"]
    r = analyst.post(f"/api/v1/cases/{case_id}/links/{link_id}/reviews", headers=HEADERS,
                     json={"decision": "confirm", "rationale": "Looks right.", "expected_revision": 0})
    assert r.status_code == 404


def test_pagination_is_bounded_and_stable(analyst):
    for i in range(27):
        analyst.post("/api/v1/cases", json={"title": f"Case {i:02d}"}, headers=HEADERS)
    first = analyst.get("/api/v1/cases").json()
    assert len(first["items"]) == 25 and first["next_cursor"]
    second = analyst.get(f"/api/v1/cases?cursor={first['next_cursor']}").json()
    assert len(second["items"]) == 2 and second["next_cursor"] is None
    seen = {c["id"] for c in first["items"]} | {c["id"] for c in second["items"]}
    assert len(seen) == 27
    assert analyst.get("/api/v1/cases?limit=101").status_code == 422


def test_interrupted_worker_is_recovered_and_old_worker_cannot_publish(analyst):
    case_id, ids = demo_case(analyst)
    run_id = analyst.post(f"/api/v1/cases/{case_id}/runs", json={"source_ids": ids},
                          headers=HEADERS).json()["run_id"]
    factory, settings = session_factory(), get_settings()
    crashed = claim_job(factory, settings)  # worker 1 claims, then "dies"
    assert crashed is not None
    assert claim_job(factory, settings) is None  # lease still valid: nobody else takes it

    with factory() as db, db.begin():  # time passes; the lease expires
        db.execute(update(Job).values(lease_until=datetime.now(UTC) - timedelta(seconds=1)))
    recovered = claim_job(factory, settings)
    assert recovered is not None and recovered[0] == crashed[0] and recovered[1] != crashed[1]

    assert process(factory, settings, *crashed) == "lease_lost"  # old worker wakes up late
    assert process(factory, settings, *recovered) == "done"
    run_until_idle(factory, settings)
    with factory() as db:
        assert db.get(Run, run_id).state == "completed"
        count = db.scalar(select(func.count()).select_from(Finding).where(Finding.run_id == run_id))
        assert count == 3  # exactly one result set for the agents stage
        attempts = db.scalar(select(Job.attempts).where(Job.run_id == run_id, Job.stage == "agents"))
        assert attempts == 2


def test_failed_stage_retries_then_publishes_partial_result(analyst, monkeypatch):
    case_id, ids = demo_case(analyst)
    run_id = analyst.post(f"/api/v1/cases/{case_id}/runs", json={"source_ids": ids},
                          headers=HEADERS).json()["run_id"]

    def broken(*_args, **_kwargs):
        raise RuntimeError("simulated verifier crash")

    monkeypatch.setattr(analyze_case, "stage_verify", broken)
    factory, settings = session_factory(), get_settings()
    for _ in range(10):
        run_until_idle(factory, settings)
        with factory() as db, db.begin():  # skip the retry backoff
            db.execute(update(Job).where(Job.state == "pending").values(lease_until=None))
    run = analyst.get(f"/api/v1/cases/{case_id}/runs/{run_id}").json()
    assert run["state"] == "partial"
    assert run["stages"]["verify"] == "failed" and run["stages"]["agents"] == "completed"
    report = analyst.get(f"/api/v1/cases/{case_id}/runs/{run_id}/report").json()
    assert report["incomplete_stages"] == ["verify"]
    assert len(report["key_observations"]) == 3  # parser and agent facts retained


@pytest.fixture
def model_down(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "model_enabled", True)
    monkeypatch.setattr(settings, "ollama_model", "test-model")
    monkeypatch.setattr(settings, "ollama_base_url", "http://127.0.0.1:9")
    monkeypatch.setattr(settings, "model_timeout_seconds", 1)


def test_model_outage_gives_partial_run_with_deterministic_links(analyst, model_down):
    case_id, ids = demo_case(analyst)
    run_id = analyst.post(f"/api/v1/cases/{case_id}/runs", json={"source_ids": ids},
                          headers=HEADERS).json()["run_id"]
    work()
    run = analyst.get(f"/api/v1/cases/{case_id}/runs/{run_id}").json()
    assert run["state"] == "partial" and run["stages"]["model"] == "failed"
    links = analyst.get(f"/api/v1/cases/{case_id}/runs/{run_id}/links").json()
    assert {x["status"] for x in links} == {"supported", "rejected", "insufficient"}
    assert not any(x["explanation_generated"] for x in links)
