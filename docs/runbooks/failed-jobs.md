# Failed or stuck jobs

1. Check the run's stages on the Overview tab, or `GET /api/v1/cases/{case}/runs/{run}`.
2. Inspect jobs:
   `SELECT stage, state, attempts, lease_until, last_error FROM jobs WHERE run_id = '<run>';`
3. **Queued for a long time:** the worker isn't running (`docker compose ps worker`).
4. **`running` with an expired `lease_until`:** another worker reclaims it automatically on its next poll.
5. **`failed`:** `last_error` holds the exception type (never content). Fix the cause, then start
   a *new* run. Do not edit old runs: history must stay reproducible.
