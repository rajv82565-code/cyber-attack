# 0003 PostgreSQL jobs table instead of a message broker

**Status:** accepted

Jobs live in the `jobs` table, one row per run stage, unique on `(run_id, stage)`.

- **Claim:** `SELECT … FOR UPDATE SKIP LOCKED`, set `lease_until` and a fresh `lease_token`, commit.
- **Work** happens outside any transaction.
- **Publish:** lock the job row again and check the token is still ours. Then save the stage
  results, mark the job done and enqueue the next stage, all in one transaction.
- **Expired leases** are reclaimed. A worker whose lease was taken over gets `lease_lost` and
  publishes nothing (tested in `test_interrupted_worker_is_recovered_and_old_worker_cannot_publish`).
- **Failures** retry with exponential backoff and jitter up to `MAX_JOB_ATTEMPTS`. If findings
  exist, a failed verification stage still produces a `partial` run with a report.

Revisit if queue age or database load becomes a measured problem.
