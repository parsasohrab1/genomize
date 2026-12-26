"""Database-backed Celery delivery. A task UUID owns only one attempt."""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import update

from barekat_genomics.models.pipeline import PipelineJob as Job
from barekat_genomics.pipeline.priority import resolve_celery_queue
from barekat_genomics.pipeline.runners import get_runner

MAX_RETRIES = 3
RUN_LIMIT = timedelta(hours=7, minutes=15)
QUEUE_LIMIT = timedelta(hours=1)
log = logging.getLogger(__name__)


class LostDelivery(Exception):
    """The job was cancelled or another attempt now owns it."""


def now():
    return datetime.now(timezone.utc)


def prepare(job):
    job.celery_task_id = str(uuid.uuid4())
    job.celery_queue = resolve_celery_queue(job.priority)
    job.recover_at = now() + QUEUE_LIMIT


def owned(db, job_id, token, status="running"):
    return db.query(Job).filter(
        Job.id == job_id, Job.backend == "celery", Job.celery_task_id == token,
        Job.status == status, Job.recover_at.isnot(None),
    )


def guard(db, job_id, token):
    if token and not owned(db, job_id, token).with_for_update().first():
        db.rollback()
        raise LostDelivery()


def claim(db, job_id, token):
    if not token:
        return None
    changed = owned(db, job_id, token, "pending").filter(Job.stage == "queued").update(
        {Job.status: "running", Job.started_at: now(), Job.recover_at: now() + RUN_LIMIT,
         Job.error_message: None, Job.stage: "quality_control"}, synchronize_session=False
    )
    db.commit()
    return db.get(Job, job_id, populate_existing=True) if changed else None


def reschedule(job, reason, transient=True):
    job.error_message = reason
    if transient and job.retry_count < MAX_RETRIES:
        job.recover_at = now() + timedelta(seconds=60 * 2 ** job.retry_count)
        job.retry_count += 1
        job.status = "pending"
        job.stage = "retry_wait"
        job.celery_task_id = None
    else:
        job.status = "failed"
        job.stage = "dead_letter" if transient else "failed"
        job.completed_at = now()
        job.recover_at = None


def fail_attempt(db, job_id, token, reason, transient):
    db.rollback()
    job = owned(db, job_id, token).populate_existing().with_for_update().first()
    if job:
        reschedule(job, reason, transient)
    db.commit()


def publish(db, job):
    # This reservation is already committed. A crash here is recovered by the sweep.
    job_id, token = job.id, job.celery_task_id
    if not token or job.status != "pending" or job.stage != "queued":
        db.rollback()
        return
    try:
        get_runner("celery").submit(job, None)
    except Exception as exc:
        db.rollback()
        pending = owned(db, job_id, token, "pending").populate_existing().with_for_update().first()
        if pending:
            reschedule(pending, "dispatch_failed:" + type(exc).__name__)
        log.warning("Dispatch failed for %s (%s)", job_id, type(exc).__name__)
    db.commit()


def sweep(db, limit=50):
    """Reserve one row per transaction. Never hold a row lock during network I/O."""
    count = 0
    for _ in range(limit):
        job = (db.query(Job).filter(
            Job.backend == "celery", Job.recover_at <= now(),
            Job.status.in_(("pending", "running")),
        ).order_by(Job.recover_at).populate_existing().with_for_update(skip_locked=True).first())
        if job is None:
            db.rollback()
            break
        count += 1
        if job.stage != "retry_wait":
            reschedule(job, "execution_timeout" if job.status == "running" else "delivery_timeout")
            db.commit()
            continue
        prepare(job)
        job.stage = "queued"
        db.commit()
        publish(db, job)
    return count


def cancel(db, job_id):
    changed = db.execute(update(Job).where(
        Job.id == job_id, Job.backend == "celery", Job.recover_at.isnot(None),
        Job.status.in_(("pending", "running")),
    ).values(status="cancelled", stage="cancelled", completed_at=now(), recover_at=None)
        .execution_options(synchronize_session=False))
    db.commit()
    return changed.rowcount == 1
