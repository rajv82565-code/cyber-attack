"""Seed fictional demo accounts and, optionally, the E1-E3 demonstration case.

    uv run python -m app.db.seed            # accounts only
    uv run python -m app.db.seed --demo     # accounts + demo case (with and without session)
"""

from __future__ import annotations

import argparse
from pathlib import Path

from sqlalchemy.orm import Session

from app.adapters.storage import PrivateStorage
from app.core.settings import get_settings
from app.db.models import CaseMember, User

DEMO_USERS = [
    ("ana", "Asha (Analyst)", "analyst"),
    ("rev", "Ravi (Reviewer)", "reviewer"),
    ("oth", "Omar (Analyst, other team)", "analyst"),
    ("adm", "Admin", "administrator"),
]
FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "demo"


def seed_users(db: Session) -> None:
    for uid, name, role in DEMO_USERS:
        if db.get(User, uid) is None:
            db.add(User(id=uid, display_name=name, role=role))
    db.flush()


def seed_demo_case(db: Session, storage: PrivateStorage, with_session: bool = True) -> str:
    from app.services import cases, sources

    analyst = db.get(User, "ana")
    title = "Demo: phishing email and campus sign-in" + ("" if with_session else " (no session IDs)")
    case = cases.create_case(db, analyst, title, "Fictional E1-E3 demonstration.", "seed")
    db.add(CaseMember(case_id=case.id, user_id="rev", permission="reviewer"))
    files = [("email", "email.txt"),
             ("sign_in", "sign_in.csv" if with_session else "sign_in_no_session.csv"),
             ("network", "network.jsonl" if with_session else "network_no_session.jsonl")]
    for kind, name in files:
        sources.upload_source(db, storage, analyst, case.id, kind, name,
                              (FIXTURES / name).read_bytes(), "campus", 5_000_000, "seed")
    return case.id


def main() -> None:
    from app.db.session import session_scope

    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    settings = get_settings()
    with session_scope() as db:
        seed_users(db)
        if args.demo:
            storage = PrivateStorage(settings.private_upload_dir)
            print(seed_demo_case(db, storage, True))
            print(seed_demo_case(db, storage, False))


if __name__ == "__main__":
    main()
