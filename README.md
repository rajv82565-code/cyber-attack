# SentinelMesh AI

A multi-agent cybersecurity system that helps an analyst decide whether suspicious events
belong to the same incident. It organizes uploaded evidence, proposes connections, and
**checks each connection against the original records**, so that misleading links are
rejected without hiding genuine ones.

> College project. All bundled data is fictional. Use only fictional or authorized,
> de-identified records.

## What works today (first milestone)

- Cases with role-based access (analyst, reviewer, administrator), enforced on the server.
- Uploads for plain-text email exports, CSV sign-in records and JSON Lines network records,
  with row-level rejection reasons.
- Three source agents, candidate correlation and an independent evidence verifier.
- Background worker with leased jobs, retries and crash recovery.
- Overview, Evidence, Timeline, Graph and Review tabs. Every finding and link opens the
  original record.
- Append-only human reviews with revision conflict handling, plus a redacted HTML/JSON report.
- An evaluation dashboard that compares a time-window baseline with verified linking on
  labelled synthetic data.
- **Plugins:** source types are plugins. The three built-in types are ordinary plugins, and a
  firewall-log plugin shows how to add a new format without touching core code.
  See [docs/plugins.md](docs/plugins.md).
- **Connected sources:** connect a case to an inbox folder. Files dropped there are imported
  automatically, checked like uploads, recorded in an import history, and can start a
  verified analysis on their own.
- An optional local model (Ollama), **disabled by default**. When it is off or failing, runs
  still finish with deterministic explanations.

## Quick start (Docker)

```bash
cp .env.example .env
# Set POSTGRES_PASSWORD, the matching password in DATABASE_URL, and a SESSION_SECRET:
#   python -c "import secrets; print(secrets.token_urlsafe(32))"
docker compose up -d db
docker compose run --rm api uv run alembic upgrade head
docker compose run --rm api uv run python -m app.db.seed --demo   # optional demo cases
docker compose up -d api worker web
```

On Windows PowerShell, the first step is
`if (-not (Test-Path .env)) { Copy-Item .env.example .env }`.

Open <http://localhost:3000>, choose **Asha (Analyst)**, and open the demo case.

To try the optional model: `docker compose --profile model up -d ollama`, pull a model,
then set `MODEL_ENABLED=true` and `OLLAMA_MODEL=<name>` in `.env`.

## Running without Docker

Requirements: Python 3.12+, [uv](https://docs.astral.sh/uv/), Node 22, pnpm 10 and PostgreSQL 16.

```bash
# Backend (terminal 1). Needs DATABASE_URL, SESSION_SECRET, PRIVATE_UPLOAD_DIR,
# WATCH_ROOT (e.g. ./inbox) and SEED_DEMO_USERS=true in the environment or in backend/.env.
cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.db.seed --demo
uv run uvicorn app.main:app --port 8000

# Worker (terminal 2)
cd backend && uv run python -m app.worker

# Frontend (terminal 3)
cd frontend
pnpm install
API_INTERNAL_URL=http://localhost:8000 pnpm dev
```

## The demonstration

| Event | Time (UTC) | Observation |
|---|---|---|
| E1 | 09:00 | Suspicious email to account A |
| E2 | 09:05 | Account B signs in on device B through the campus gateway |
| E3 | 09:07 | Device B makes an unusual outbound connection in the same session |

- The **baseline** (choose "Time-window baseline" on the Overview tab) links all three.
- The **verified** run keeps E2–E3 (same session and device) and rejects E1–E2 (different
  accounts, no alias mapping). E1–E3 is marked as having insufficient evidence. The email
  stays visible as a high-severity finding of its own.
- The **"no session IDs"** demo case shows E2–E3 as *insufficient evidence* and names the
  missing session records.

The demo script for a project review is in [docs/runbooks/demo-script.md](docs/runbooks/demo-script.md).

## Tests

```bash
# Backend: needs a PostgreSQL database whose name ends in _test
cd backend
DATABASE_URL=postgresql+psycopg://USER:PASS@localhost:5432/sentinelmesh_test uv run pytest
uv run ruff check app tests

# Frontend
cd frontend
pnpm lint && pnpm typecheck && pnpm test

# End to end (stack running on :3000)
pnpm e2e          # PW_CHROMIUM_PATH=/path/to/chrome to reuse an installed browser
```

Suite overview:
- 35 unit tests (domain rules, plugin registry, folder-watch safety). They need no HTTP,
  database or model.
- 30 API and integration tests: access control, idempotency, review conflicts, worker
  recovery, partial runs, privacy, plugins, and connector import, dedupe, rejection and revocation.
- 15 component and client tests.
- 2 browser journeys. Set `E2E_WATCH_ROOT` to the server's `WATCH_ROOT` for the connected-folder one.

## Evaluation

`evaluation/datasets/generate.py` builds `synthetic_v1.json`: 320 labelled cases in 8 scenario
families, split by organisation (test = 3 held-out organisations). The Evaluation page runs
the same verifier used for live cases.

Held-out test split (96 cases, 108 evaluated pairs):

| Variant | Precision | Recall | False-positive rate | Review rate |
|---|---|---|---|---|
| A: time window only | 55.6% | 100% | 100% | 0% |
| C: shared identifier | 71.4% | 100% | 50% | 22.2% |
| D: C + verification | 100% | 60% | 0% | 44.4% |

Verification removes every false link in these scenarios. The cost is that 24 true links
(the *missing session* and *email then sign-in* families) are sent for human review
instead of being supported automatically. That trade-off is the main research finding to
discuss. These are designed synthetic scenarios, not real-world accuracy. Variants B (single
model) and E (reliability weighting) are not run yet.

## Repository layout

```
backend/    FastAPI API, worker, domain logic, agents, migrations, tests
frontend/   Next.js App Router UI (features/, components/, lib/)
evaluation/ Synthetic dataset generator and dataset
docs/       Decision records and runbooks
```

See `docs/decisions/` for why the main rules are the way they are, and `docs/plugins.md`
to add a new source type or connector.

## Troubleshooting

- **"Tests must use a database whose name ends in _test"**: point `DATABASE_URL` at an isolated test database.
- **Files in a connected folder aren't imported**: the worker must be running. Files changed in the last few seconds wait for the next check. Open "import history" on the connector card to see rejected files and why.
- **Run stays "queued"**: the worker isn't running. Check `docker compose logs worker`.
- **Run is "partial"**: open the run's stages on the Overview tab. The failed stage is named, and findings that completed are still shown.
- **Sign-in page says demo sign-in is disabled**: set `SEED_DEMO_USERS=true` (never in production).
