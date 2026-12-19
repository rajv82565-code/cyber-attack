from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.core.settings import get_settings
from app.db.session import get_engine, session_factory
from app.main import app
from app.worker import run_until_idle

BACKEND = Path(__file__).parents[2]
FIXTURES = BACKEND / "tests" / "fixtures" / "demo"
HEADERS = {"X-Requested-With": "sentinelmesh"}


@pytest.fixture(scope="session", autouse=True)
def migrated_db():
    settings = get_settings()
    assert settings.database_url.endswith("_test"), "refusing to run against a non-test database"
    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    command.upgrade(cfg, "head")  # migrations applied to an empty database
    yield


@pytest.fixture(autouse=True)
def clean_tables():
    with get_engine().begin() as conn:
        conn.execute(text(
            "TRUNCATE connector_files, connectors, "
            "audit_events, reviews, links, finding_events, findings, jobs, run_sources, "
            "runs, events, sources, case_members, cases, idempotency_keys, users CASCADE"))
    yield


def make_client(user_id: str | None) -> TestClient:
    client = TestClient(app)
    client.__enter__()  # runs lifespan -> seeds demo users
    if user_id:
        r = client.post("/api/v1/session", json={"user_id": user_id}, headers=HEADERS)
        assert r.status_code == 200, r.text
    return client


@pytest.fixture
def analyst():
    return make_client("ana")


@pytest.fixture
def reviewer():
    return make_client("rev")


@pytest.fixture
def outsider():
    return make_client("oth")


def work():
    return run_until_idle(session_factory(), get_settings())


def upload(client, case_id, kind, name, namespace="campus", content=None):
    data = content if content is not None else (FIXTURES / name).read_bytes()
    return client.post(f"/api/v1/cases/{case_id}/sources", headers=HEADERS,
                       data={"kind": kind, "namespace": namespace},
                       files={"file": (name, data, "application/octet-stream")})


def demo_case(client, with_session=True, assign_reviewer=True):
    case = client.post("/api/v1/cases", json={"title": "Demo case"}, headers=HEADERS).json()
    files = [("email", "email.txt"),
             ("sign_in", "sign_in.csv" if with_session else "sign_in_no_session.csv"),
             ("network", "network.jsonl" if with_session else "network_no_session.jsonl")]
    ids = []
    for kind, name in files:
        r = upload(client, case["id"], kind, name)
        assert r.status_code == 201, r.text
        ids.append(r.json()["id"])
    if assign_reviewer:
        r = client.put(f"/api/v1/cases/{case['id']}/members",
                       json={"user_id": "rev", "permission": "reviewer"}, headers=HEADERS)
        assert r.status_code == 204, r.text
    return case["id"], ids
