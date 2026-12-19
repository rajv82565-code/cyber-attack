import os
import shutil
from pathlib import Path

from sqlalchemy import func, select

from app.core.settings import get_settings
from app.db.models import Source
from app.db.session import session_factory
from app.worker import poll_due_connectors
from tests.integration.conftest import FIXTURES, HEADERS, make_client, work

FIREWALL = ("event_id,occurred_at,device_id,action,session_id,destination,port\n"
            "F1,2026-03-02T09:06:00+00:00,device_b,blocked,session_77,dest_alias_9,3389\n")


def poll():
    return poll_due_connectors(session_factory(), get_settings())


def new_case(client, title="Connected case"):
    return client.post("/api/v1/cases", json={"title": title}, headers=HEADERS).json()["id"]


def add_connector(client, case_id, **config):
    r = client.post(f"/api/v1/cases/{case_id}/connectors", headers=HEADERS,
                    json={"kind": "folder_watch", "config": {"namespace": "campus", **config}})
    assert r.status_code == 201, r.text
    return r.json()


def inbox(connector) -> Path:
    return Path(connector["location"])


def drop(folder: Path, relative: str, content: str | bytes):
    path = folder / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")  # write then rename, like a real exporter
    tmp.write_bytes(content if isinstance(content, bytes) else content.encode())
    tmp.rename(path)


def test_plugins_endpoint_lists_source_and_connector_types(analyst):
    body = analyst.get("/api/v1/plugins").json()
    kinds = {s["kind"]: s for s in body["sources"]}
    assert {"email", "sign_in", "network", "firewall"} <= set(kinds)
    assert kinds["firewall"]["builtin"] is False
    assert [c["kind"] for c in body["connectors"]] == ["folder_watch"]
    assert body["problems"] == []


def test_firewall_plugin_works_end_to_end_via_upload(analyst):
    case_id = new_case(analyst)
    r = analyst.post(f"/api/v1/cases/{case_id}/sources", headers=HEADERS,
                     data={"kind": "firewall", "namespace": "campus"},
                     files={"file": ("fw.csv", FIREWALL.encode(), "text/csv")})
    assert r.status_code == 201, r.text
    src = r.json()
    assert src["parser_version"] == "firewall@1.0.0"
    run_id = analyst.post(f"/api/v1/cases/{case_id}/runs", json={"source_ids": [src["id"]]},
                          headers=HEADERS).json()["run_id"]
    work()
    findings = analyst.get(f"/api/v1/cases/{case_id}/runs/{run_id}/findings").json()
    assert findings[0]["agent"] == "firewall" and findings[0]["severity"] == "high"
    event_id = findings[0]["event_ids"][0]
    assert "blocked" in analyst.get(f"/api/v1/cases/{case_id}/events/{event_id}").json()["excerpt"]


def test_unknown_source_type_lists_installed_ones(analyst):
    case_id = new_case(analyst)
    r = analyst.post(f"/api/v1/cases/{case_id}/sources", headers=HEADERS,
                     data={"kind": "pcap"}, files={"file": ("x.pcap", b"abc", "x/y")})
    assert r.status_code == 415 and "firewall" in r.json()["detail"]


def test_folder_watch_imports_once_and_runs_analysis(analyst):
    case_id = new_case(analyst)
    connector = add_connector(analyst, case_id, folder="demo-inbox")
    folder = inbox(connector)
    assert folder.is_dir()
    drop(folder, "email/email.txt", (FIXTURES / "email.txt").read_text())
    drop(folder, "sign_in/sign_in.csv", (FIXTURES / "sign_in.csv").read_text())
    drop(folder, "network.jsonl", (FIXTURES / "network.jsonl").read_text())  # typed by extension

    assert poll()["imported"] == 3
    assert poll()["imported"] == 0  # not due yet, and nothing new

    listed = analyst.get(f"/api/v1/cases/{case_id}/connectors").json()[0]
    assert listed["imported_count"] == 3 and listed["last_status"] == "ok"
    files = analyst.get(f"/api/v1/cases/{case_id}/connectors/{connector['id']}/files").json()
    assert {f["status"] for f in files} == {"imported"} and all(f["run_id"] for f in files)

    work()  # the auto-started run
    runs = analyst.get(f"/api/v1/cases/{case_id}/runs").json()
    assert len(runs) == 1 and runs[0]["state"] == "completed"
    links = analyst.get(f"/api/v1/cases/{case_id}/runs/{runs[0]['id']}/links").json()
    status = {(x["left"]["external_id"], x["right"]["external_id"]): x["status"] for x in links}
    assert status[("E2", "E3")] == "supported" and status[("E1", "E2")] == "rejected"

    # "Check now" re-polls immediately; unchanged files are not imported again.
    analyst.post(f"/api/v1/cases/{case_id}/connectors/{connector['id']}/poll", headers=HEADERS)
    assert poll()["imported"] == 0
    with session_factory()() as db:
        assert db.scalar(select(func.count()).select_from(Source)
                         .where(Source.case_id == case_id)) == 3


def test_changed_file_is_imported_as_a_new_version(analyst):
    case_id = new_case(analyst)
    connector = add_connector(analyst, case_id, folder="versions", auto_run=False)
    folder = inbox(connector)
    drop(folder, "sign_in/day.csv", (FIXTURES / "sign_in.csv").read_text())
    assert poll()["imported"] == 1
    drop(folder, "sign_in/day.csv", (FIXTURES / "sign_in_bad_rows.csv").read_text())
    analyst.post(f"/api/v1/cases/{case_id}/connectors/{connector['id']}/poll", headers=HEADERS)
    assert poll()["imported"] == 1
    assert analyst.get(f"/api/v1/cases/{case_id}/runs").json() == []  # auto_run off


def test_bad_files_are_recorded_with_reasons_and_not_retried(analyst):
    case_id = new_case(analyst)
    connector = add_connector(analyst, case_id, folder="bad-files")
    folder = inbox(connector)
    drop(folder, "ambiguous.csv", FIREWALL)                      # .csv: two plugins accept it
    drop(folder, "sign_in/broken.csv", "event_id,occurred_at\n")  # missing columns
    drop(folder, "email/archive.txt", b"PK\x03\x04zip")           # binary disguised as text
    big = folder / "network" / "huge.jsonl"
    big.parent.mkdir()
    with open(big, "wb") as fh:
        fh.truncate(get_settings().max_upload_bytes + 1)
    result = poll()
    assert result == {"connectors": 1, "imported": 0, "rejected": 4}
    files = analyst.get(f"/api/v1/cases/{case_id}/connectors/{connector['id']}/files").json()
    messages = {f["file_key"]: f["message"] for f in files}
    assert "subfolder named after its type" in messages["ambiguous.csv"]
    assert "missing" in messages["sign_in/broken.csv"]
    assert "Archives and binary" in messages["email/archive.txt"]
    assert "larger than" in messages["network/huge.jsonl"]
    analyst.post(f"/api/v1/cases/{case_id}/connectors/{connector['id']}/poll", headers=HEADERS)
    assert poll()["rejected"] == 0  # same versions are not reported again
    assert analyst.get(f"/api/v1/cases/{case_id}/runs").json() == []


def test_connector_folders_are_unique_and_validated(analyst):
    a, b = new_case(analyst, "Case A"), new_case(analyst, "Case B")
    add_connector(analyst, a, folder="shared")
    r = analyst.post(f"/api/v1/cases/{b}/connectors", headers=HEADERS,
                     json={"kind": "folder_watch", "config": {"folder": "shared"}})
    assert r.status_code == 409
    r = analyst.post(f"/api/v1/cases/{b}/connectors", headers=HEADERS,
                     json={"kind": "folder_watch", "config": {"folder": "../../etc"}})
    assert r.status_code == 422 and r.json()["code"] == "CONNECTOR_CONFIG_INVALID"
    r = analyst.post(f"/api/v1/cases/{b}/connectors", headers=HEADERS,
                     json={"kind": "imap", "config": {}})
    assert r.status_code == 422 and r.json()["code"] == "CONNECTOR_KIND_UNKNOWN"


def test_connector_access_follows_case_permissions(analyst, reviewer, outsider):
    case_id = new_case(analyst)
    connector = add_connector(analyst, case_id, folder="perm")
    analyst.put(f"/api/v1/cases/{case_id}/members", json={"user_id": "rev", "permission": "reviewer"},
                headers=HEADERS)
    assert reviewer.get(f"/api/v1/cases/{case_id}/connectors").status_code == 200
    r = reviewer.post(f"/api/v1/cases/{case_id}/connectors", headers=HEADERS,
                      json={"kind": "folder_watch", "config": {"folder": "rev-folder"}})
    assert r.status_code == 404  # reviewers can't add inputs
    assert outsider.get(f"/api/v1/cases/{case_id}/connectors").status_code == 404
    r = outsider.put(f"/api/v1/cases/{case_id}/connectors/{connector['id']}", headers=HEADERS,
                     json={"enabled": False})
    assert r.status_code == 404


def test_connector_stops_when_its_creator_loses_access(analyst):
    case_id = new_case(analyst)
    connector = add_connector(analyst, case_id, folder="revoked")
    # The creator is demoted to reviewer, so they may no longer upload.
    with session_factory()() as db:
        from app.db.models import CaseMember

        db.get(CaseMember, (case_id, "ana")).permission = "reviewer"
        db.commit()
    drop(inbox(connector), "email/e.txt", (FIXTURES / "email.txt").read_text())
    assert poll()["imported"] == 0
    with session_factory()() as db:
        from app.db.models import Connector

        c = db.get(Connector, connector["id"])
        assert c.enabled is False and "no longer has upload access" in c.last_error


def test_disabled_connector_is_not_polled(analyst):
    case_id = new_case(analyst)
    connector = add_connector(analyst, case_id, folder="paused")
    analyst.put(f"/api/v1/cases/{case_id}/connectors/{connector['id']}", headers=HEADERS,
                json={"enabled": False})
    drop(inbox(connector), "email/e.txt", (FIXTURES / "email.txt").read_text())
    assert poll() == {"connectors": 0, "imported": 0, "rejected": 0}
    r = analyst.post(f"/api/v1/cases/{case_id}/connectors/{connector['id']}/poll", headers=HEADERS)
    assert r.status_code == 409


def test_deleted_inbox_folder_is_reported_not_fatal(analyst):
    case_id = new_case(analyst)
    connector = add_connector(analyst, case_id, folder="gone")
    shutil.rmtree(inbox(connector))
    assert poll()["imported"] == 0
    listed = make_client("ana").get(f"/api/v1/cases/{case_id}/connectors").json()[0]
    assert listed["last_status"] == "ok"  # an empty or missing folder simply has no files
    os.makedirs(inbox(connector))
