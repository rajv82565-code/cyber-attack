"""Background worker using a PostgreSQL jobs table.

Claiming: briefly lock one claimable job with SKIP LOCKED, set a lease and a fresh lease
token, commit. Work happens outside that transaction. Publishing: lock the job row again,
check the lease token is still ours, save results and stage completion atomically. An old
worker whose lease was reclaimed can therefore never publish.
"""

from __future__ import annotations

import logging
import secrets
import signal
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters.model_client import OllamaClient
from app.core.logging import configure_logging
from app.core.settings import Settings, get_settings
from app.db.models import Job, Run
from app.services.runs import STAGES
from app.workflows import analyze_case

logger = logging.getLogger("sentinelmesh.worker")


def now() -> datetime:
    return datetime.now(UTC)


def claim_job(factory: sessionmaker[Session], settings: Settings) -> tuple[str, str] | None:
    with factory() as db, db.begin():
        job = db.scalars(
            select(Job).where(or_(
                Job.state == "pending",
                (Job.state == "running") & (Job.lease_until < now()),  # expired lease
            )).where(or_(Job.lease_until.is_(None), Job.lease_until < now()))
            .order_by(Job.created_at).limit(1).with_for_update(skip_locked=True)
        ).first()
        if job is None:
            return None
        token = secrets.token_hex(8)
        job.state, job.lease_token = "running", token
        job.lease_until = now() + timedelta(seconds=settings.job_lease_seconds)
        job.attempts += 1
        run = db.get(Run, job.run_id)
        if run.state == "queued":
            run.state = "running"
        return job.id, token


def _model(settings: Settings):
    if not settings.model_enabled:
        return None
    return OllamaClient(settings.ollama_base_url, settings.ollama_model,
                        settings.model_timeout_seconds)


def compute(db: Session, job: Job, run: Run, settings: Settings) -> analyze_case.StageOutput:
    if job.stage == "agents":
        return analyze_case.stage_agents(db, run)
    if job.stage == "verify":
        return analyze_case.stage_verify(db, run, _model(settings))
    if job.stage == "report":
        return analyze_case.stage_report(db, run)
    raise ValueError(f"Unknown stage {job.stage}")


def finish_run(run: Run) -> None:
    incomplete = [k for k, v in run.stages.items() if v in ("failed", "partial", "pending")]
    run.state = "partial" if incomplete else "completed"
    run.finished_at = now()


def process(factory: sessionmaker[Session], settings: Settings, job_id: str, token: str) -> str:
    started = time.monotonic()
    with factory() as db:
        job = db.get(Job, job_id)
        run = db.get(Run, job.run_id)
        stage, run_id = job.stage, run.id
        try:
            output = compute(db, job, run, settings)
            db.rollback()  # computation is read-only; publish in a fresh transaction
        except Exception as exc:  # noqa: BLE001 - recorded, retried, then failed
            db.rollback()
            return _record_failure(factory, settings, job_id, token, exc)

    with factory() as db, db.begin():
        job = db.scalars(select(Job).where(Job.id == job_id).with_for_update()).one()
        if job.lease_token != token or job.state != "running":
            logger.warning("lease_lost", extra={"job_id": job_id, "stage": stage})
            return "lease_lost"
        run = db.get(Run, job.run_id)
        if run.state == "cancelled":
            job.state = "done"
            return "cancelled"
        analyze_case.persist(db, run, stage, output)
        job.state, job.lease_until, job.lease_token = "done", None, None
        idx = STAGES.index(stage)
        if idx + 1 < len(STAGES):
            db.add(Job(run_id=run.id, stage=STAGES[idx + 1]))
        else:
            finish_run(run)
    logger.info("stage_done", extra={"run_id": run_id, "stage": stage,
                                     "duration_ms": int((time.monotonic() - started) * 1000)})
    return "done"


def _record_failure(factory, settings: Settings, job_id: str, token: str, exc: Exception) -> str:
    with factory() as db, db.begin():
        job = db.scalars(select(Job).where(Job.id == job_id).with_for_update()).one()
        if job.lease_token != token:
            return "lease_lost"
        run = db.get(Run, job.run_id)
        job.last_error = type(exc).__name__
        logger.warning("stage_failed", extra={"run_id": run.id, "stage": job.stage,
                                              "retry_count": job.attempts,
                                              "error_type": type(exc).__name__})
        if job.attempts < settings.max_job_attempts:
            backoff = min(60, 2 ** job.attempts) + secrets.randbelow(1000) / 1000  # jitter
            job.state, job.lease_token = "pending", None
            job.lease_until = now() + timedelta(seconds=backoff)
            return "retry"
        job.state = "failed"
        run.stages = {**run.stages, job.stage: "failed"}
        has_findings = run.stages.get("agents") in ("completed", "partial")
        if job.stage == "report" or not has_findings:
            run.state = "failed" if not has_findings else "partial"
            run.failure_reason = f"Stage {job.stage} failed after {job.attempts} attempts."
            run.finished_at = now()
        else:
            # Verification failed but findings exist: still publish a report.
            run.failure_reason = f"Stage {job.stage} failed after {job.attempts} attempts."
            db.add(Job(run_id=run.id, stage="report"))
        return "failed"


def poll_due_connectors(factory: sessionmaker[Session], settings: Settings) -> dict:
    """Poll every connector that is due. Each connector gets its own transaction."""
    from app.adapters.storage import PrivateStorage
    from app.services import connectors

    storage = PrivateStorage(settings.private_upload_dir)
    totals = {"connectors": 0, "imported": 0, "rejected": 0}
    for _ in range(50):  # bounded per tick
        with factory() as db, db.begin():
            due = connectors.due_connectors(db, settings, limit=1)
            if not due:
                break
            result = connectors.poll_connector(db, due[0], settings, storage)
        totals["connectors"] += 1
        totals["imported"] += result["imported"]
        totals["rejected"] += result["rejected"]
    return totals


def run_until_idle(factory: sessionmaker[Session], settings: Settings, max_jobs: int = 100) -> int:
    """Process jobs until none are claimable. Used by tests and the demo seeder."""
    done = 0
    while done < max_jobs:
        claimed = claim_job(factory, settings)
        if claimed is None:
            return done
        process(factory, settings, *claimed)
        done += 1
    return done


def main() -> None:
    from app.db.session import session_factory

    settings = get_settings()
    configure_logging(settings.log_level)
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    logger.info("worker_started")
    factory = session_factory()
    next_connector_check = 0.0
    while not stopping:
        if time.monotonic() >= next_connector_check:
            try:
                poll_due_connectors(factory, settings)
            except Exception as exc:  # noqa: BLE001 - never let polling stop job processing
                logger.warning("connector_poll_failed", extra={"error_type": type(exc).__name__})
            next_connector_check = time.monotonic() + 2
        claimed = claim_job(factory, settings)
        if claimed is None:
            time.sleep(1.0)
            continue
        process(factory, settings, *claimed)


if __name__ == "__main__":
    main()
