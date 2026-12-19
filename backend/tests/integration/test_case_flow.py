import logging

from tests.integration.conftest import HEADERS, demo_case, upload, work


def start(client, case_id, ids, key=None, mode="verified"):
    headers = {**HEADERS, **({"Idempotency-Key": key} if key else {})}
    return client.post(f"/api/v1/cases/{case_id}/runs", json={"source_ids": ids, "mode": mode},
                       headers=headers)


def links_by_pair(client, case_id, run_id):
    links = client.get(f"/api/v1/cases/{case_id}/runs/{run_id}/links").json()
    return {(x["left"]["external_id"], x["right"]["external_id"]): x for x in links}


def test_complete_case_flow_from_upload_to_report(analyst, reviewer):
    case_id, ids = demo_case(analyst)
    r = start(analyst, case_id, ids, key="demo-run-001")
    assert r.status_code == 202
    body = r.json()
    assert body["state"] == "queued" and body["status_url"].endswith(body["run_id"])
    run_id = body["run_id"]

    assert work() == 3  # agents, verify, report
    run = analyst.get(f"/api/v1/cases/{case_id}/runs/{run_id}").json()
    assert run["state"] == "completed"
    assert run["coverage"]["agents"] == {"email": "completed", "sign_in": "completed",
                                         "network": "completed"}

    links = links_by_pair(analyst, case_id, run_id)
    assert links[("E2", "E3")]["status"] == "supported"
    assert links[("E1", "E2")]["status"] == "rejected"
    assert links[("E1", "E3")]["status"] == "insufficient"

    findings = analyst.get(f"/api/v1/cases/{case_id}/runs/{run_id}/findings").json()
    email = next(f for f in findings if f["agent"] == "email")
    assert email["severity"] == "high"  # the email stays visible for review on its own

    # Every finding opens its original evidence.
    excerpt = analyst.get(f"/api/v1/cases/{case_id}/events/{email['event_ids'][0]}").json()
    assert excerpt["available"] and "Verify your account" in excerpt["excerpt"]

    # Reviewer records a decision against the rejected link.
    rejected = links[("E1", "E2")]
    r = reviewer.post(f"/api/v1/cases/{case_id}/links/{rejected['id']}/reviews", headers=HEADERS,
                      json={"decision": "confirm", "rationale": "Different accounts; no alias.",
                            "expected_revision": 0})
    assert r.status_code == 201 and r.json()["revision"] == 1

    # After a reload the report preserves both the system's and the human's view.
    report = reviewer.get(f"/api/v1/cases/{case_id}/runs/{run_id}/report").json()
    row = next(x for x in report["links"] if x["link_id"] == rejected["id"])
    assert row["status"] == "rejected" and row["human_decision"]["decision"] == "confirm"
    assert row["author"] == "system" and row["human_decision"]["author"] == "human"
    assert report["report_version"] == f"{run_id}.r1"
    assert "Verify your account" not in str(report)  # no raw email bodies in reports


def test_missing_session_marks_e2_e3_uncertain(analyst):
    case_id, ids = demo_case(analyst, with_session=False)
    run_id = start(analyst, case_id, ids).json()["run_id"]
    work()
    link = links_by_pair(analyst, case_id, run_id)[("E2", "E3")]
    assert link["status"] == "insufficient"
    assert any(r["kind"] == "missing" and r["field"] == "session_id" for r in link["reasons"])
    report = analyst.get(f"/api/v1/cases/{case_id}/runs/{run_id}/report").json()
    assert any("session records" in c for c in report["suggested_next_checks"])


def test_baseline_mode_groups_everything(analyst):
    case_id, ids = demo_case(analyst)
    run_id = start(analyst, case_id, ids, mode="baseline").json()["run_id"]
    work()
    links = links_by_pair(analyst, case_id, run_id)
    assert {k for k, v in links.items() if v["status"] == "supported"} == {
        ("E1", "E2"), ("E1", "E3"), ("E2", "E3")}


def test_retried_request_creates_one_run(analyst):
    case_id, ids = demo_case(analyst)
    first = start(analyst, case_id, ids, key="k1")
    again = start(analyst, case_id, ids, key="k1")
    assert first.status_code == 202 and again.status_code == 200
    assert first.json()["run_id"] == again.json()["run_id"]
    conflict = start(analyst, case_id, ids[:1], key="k1")
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert len(analyst.get(f"/api/v1/cases/{case_id}/runs").json()) == 1


def test_stale_review_returns_409_and_keeps_both_records(analyst, reviewer):
    case_id, ids = demo_case(analyst)
    run_id = start(analyst, case_id, ids).json()["run_id"]
    work()
    link_id = links_by_pair(analyst, case_id, run_id)[("E2", "E3")]["id"]
    url = f"/api/v1/cases/{case_id}/links/{link_id}/reviews"
    ok = reviewer.post(url, headers=HEADERS, json={
        "decision": "confirm", "rationale": "Session and device match.", "expected_revision": 0})
    assert ok.status_code == 201
    stale = reviewer.post(url, headers=HEADERS, json={
        "decision": "reject", "rationale": "Draft written before reload.", "expected_revision": 0})
    assert stale.status_code == 409
    problem = stale.json()
    assert stale.headers["content-type"].startswith("application/problem+json")
    assert problem["code"] == "REVIEW_REVISION_CONFLICT" and problem["latest"]["revision"] == 1
    history = reviewer.get(f"/api/v1/cases/{case_id}/links/{link_id}").json()["history"]
    assert [h["decision"] for h in history] == ["confirm"]


def test_upload_reports_rejected_rows_with_reasons(analyst):
    case_id = analyst.post("/api/v1/cases", json={"title": "Bad rows"}, headers=HEADERS).json()["id"]
    r = upload(analyst, case_id, "sign_in", "sign_in_bad_rows.csv")
    assert r.status_code == 201
    body = r.json()
    assert body["accepted_rows"] == 1 and body["rejected_count"] == 2
    assert body["rejected"][0]["code"] == "TIMESTAMP_OFFSET_MISSING"


def test_upload_validation_errors(analyst):
    case_id = analyst.post("/api/v1/cases", json={"title": "Uploads"}, headers=HEADERS).json()["id"]
    bad = upload(analyst, case_id, "sign_in", "x.csv",
                 content=b"event_id,occurred_at,account_id,outcome\nE1,2026-03-02 09:00,a,success\n")
    assert bad.status_code == 422 and bad.json()["errors"][0]["row"] == 1
    assert upload(analyst, case_id, "sign_in", "x.zip", content=b"PK\x03\x04aaa").status_code == 415
    assert upload(analyst, case_id, "sign_in", "x.csv", content=b"PK\x03\x04aaa").status_code == 415
    assert upload(analyst, case_id, "pcap", "x.csv", content=b"a").status_code == 415
    big = b"event_id,occurred_at,account_id,outcome\n" + b"x" * 6_000_000
    assert upload(analyst, case_id, "sign_in", "big.csv", content=big).status_code == 413
    # Nothing from the failed uploads was kept.
    assert analyst.get(f"/api/v1/cases/{case_id}/sources").json() == []


def test_single_source_case_still_gives_a_finding(analyst):
    case_id = analyst.post("/api/v1/cases", json={"title": "One"}, headers=HEADERS).json()["id"]
    src = upload(analyst, case_id, "email", "email.txt").json()["id"]
    run_id = start(analyst, case_id, [src]).json()["run_id"]
    work()
    run = analyst.get(f"/api/v1/cases/{case_id}/runs/{run_id}").json()
    assert run["state"] == "completed"
    assert run["coverage"]["agents"]["sign_in"] == "not_provided"
    assert len(analyst.get(f"/api/v1/cases/{case_id}/runs/{run_id}/findings").json()) == 1


def test_logs_exclude_message_bodies(analyst, caplog):
    caplog.set_level(logging.DEBUG)
    case_id, ids = demo_case(analyst)
    start(analyst, case_id, ids)
    work()
    assert "Verify your account" not in caplog.text
    assert "account_a" not in caplog.text


def test_evaluation_shows_verification_reduces_false_links(analyst):
    data = analyst.get("/api/v1/evaluation/results").json()
    a, d = data["variants"]["A"], data["variants"]["D"]
    assert data["split"] == "test"
    assert d["false_positive_rate"] < a["false_positive_rate"]
    assert d["precision"] > a["precision"]
    assert "B" in data["not_run"] and "E" in data["not_run"]
