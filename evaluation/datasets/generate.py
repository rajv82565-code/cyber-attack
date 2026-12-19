"""Generate the synthetic labelled dataset used by the evaluation dashboard.

Every case has known identities, timestamps and true relationships. Labels are stored
separately from agent inputs (the `labels` key is never shown to the pipeline).

Split by organisation: all variations of one organisation's cases stay in one split, so
near-duplicates never leak between development and test.

Usage:  python evaluation/datasets/generate.py  -> writes synthetic_v1.json next to this file
"""

from __future__ import annotations

import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

SEED = 20260302
CASES_PER_FAMILY_PER_ORG = 4
ORGS = [f"org_{i}" for i in range(10)]
TEST_ORGS = {"org_7", "org_8", "org_9"}
BASE = datetime(2026, 3, 2, 8, 0, tzinfo=UTC)


def ts(minutes: float) -> str:
    return (BASE + timedelta(minutes=minutes)).isoformat()


class Builder:
    def __init__(self, rng: random.Random, org: str, family: str, n: int):
        self.rng, self.events, self.true_pairs = rng, [], []
        self.case_id = f"{org}_{family}_{n}"
        self.ns = org
        self.row = 0

    def add(self, eid, kind, minute, **ids):
        self.row += 1
        self.events.append({"external_id": eid, "kind": kind, "occurred_at": ts(minute),
                            "source_id": f"{self.case_id}_{kind}", "row": self.row,
                            "identifiers": {k: f"{self.ns}:{v}" for k, v in ids.items() if v}})
        return eid

    def link(self, a, b):
        self.true_pairs.append(sorted([a, b]))


def family_genuine_session(b: Builder):
    t = b.rng.uniform(0, 300)
    acct, dev, ses = (f"acct_{b.rng.randint(1, 999)}", f"dev_{b.rng.randint(1, 999)}",
                      f"ses_{b.rng.randint(1, 9999)}")
    s = b.add("S1", "sign_in", t, account_id=acct, device_id=dev, session_id=ses, gateway="gw_main")
    n = b.add("N1", "network", t + b.rng.uniform(0.5, 10), device_id=dev, session_id=ses)
    b.link(s, n)


def family_shared_gateway(b: Builder):
    t = b.rng.uniform(0, 300)
    b.add("S1", "sign_in", t, account_id="acct_a", device_id="dev_a", session_id="ses_a",
          gateway="gw_campus")
    b.add("S2", "sign_in", t + b.rng.uniform(0.2, 6), account_id="acct_b", device_id="dev_b",
          session_id="ses_b", gateway="gw_campus")


def family_simultaneous_unrelated(b: Builder):
    t = b.rng.uniform(0, 300)
    b.add("M1", "email", t, account_id="acct_a")
    s = b.add("S1", "sign_in", t + b.rng.uniform(1, 8), account_id="acct_b", device_id="dev_b",
              session_id="ses_b", gateway="gw_campus")
    n = b.add("N1", "network", t + b.rng.uniform(8, 12), device_id="dev_b", session_id="ses_b")
    b.link(s, n)


def family_missing_session(b: Builder):
    t = b.rng.uniform(0, 300)
    s = b.add("S1", "sign_in", t, account_id="acct_c", device_id="dev_c", gateway="gw_main")
    n = b.add("N1", "network", t + b.rng.uniform(0.5, 6), device_id="dev_c")
    b.link(s, n)  # truly related, but the records lack session evidence


def family_session_collision(b: Builder):
    t = b.rng.uniform(0, 300)
    b.add("S1", "sign_in", t, account_id="acct_d", device_id="dev_d", session_id="ses_reused")
    b.add("N1", "network", t + b.rng.uniform(0.5, 6), device_id="dev_e", session_id="ses_reused")


def family_repeated_rows(b: Builder):
    t = b.rng.uniform(0, 300)
    s = b.add("S1", "sign_in", t, account_id="acct_f", device_id="dev_f", session_id="ses_f")
    b.events.append({**b.events[-1], "external_id": "S1-dup"})  # same source row twice
    n = b.add("N1", "network", t + 3, device_id="dev_f", session_id="ses_f")
    b.link(s, n)


def family_email_then_sign_in(b: Builder):
    t = b.rng.uniform(0, 300)
    m = b.add("M1", "email", t, account_id="acct_g")
    s = b.add("S1", "sign_in", t + b.rng.uniform(2, 12), account_id="acct_g", device_id="dev_new",
              gateway="gw_main")
    b.link(m, s)  # same account; a plausible phishing follow-up


def family_normal_activity(b: Builder):
    t = b.rng.uniform(0, 300)
    b.add("S1", "sign_in", t, account_id="acct_h", device_id="dev_h", session_id="ses_h1")
    b.add("S2", "sign_in", t + 120, account_id="acct_i", device_id="dev_i", session_id="ses_i1")


FAMILIES = {
    "genuine_session": family_genuine_session,
    "shared_gateway": family_shared_gateway,
    "simultaneous_unrelated": family_simultaneous_unrelated,
    "missing_session": family_missing_session,
    "session_collision": family_session_collision,
    "repeated_rows": family_repeated_rows,
    "email_then_sign_in": family_email_then_sign_in,
    "normal_activity": family_normal_activity,
}


def generate() -> dict:
    rng = random.Random(SEED)
    cases = []
    for org in ORGS:
        for family, build in FAMILIES.items():
            for n in range(CASES_PER_FAMILY_PER_ORG):
                b = Builder(rng, org, family, n)
                build(b)
                cases.append({"case_id": b.case_id, "organisation": org, "family": family,
                              "split": "test" if org in TEST_ORGS else "development",
                              "events": b.events,
                              "labels": {"true_pairs": b.true_pairs}})
    return {"dataset": "synthetic", "version": "v1", "seed": SEED,
            "correlation_window_minutes": 15,
            "label_definition": "A true pair is two events produced by the same user activity "
                                "(same session, or a sign-in following a message to that account).",
            "cases": cases}


if __name__ == "__main__":
    out = Path(__file__).with_name("synthetic_v1.json")
    out.write_text(json.dumps(generate(), indent=1))
    print(f"wrote {out}")
