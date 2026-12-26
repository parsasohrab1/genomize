"""Bounded database retries with one owner per Celery delivery."""

import uuid

from billiard.exceptions import SoftTimeLimitExceeded
from redis.exceptions import ConnectionError as RedisConnectionError, TimeoutError as RedisTimeoutError
from sqlalchemy.exc import OperationalError

from barekat_genomics.core.database import SessionLocal
from barekat_genomics.core.observability.sentry_setup import capture_exception, init_sentry
from barekat_genomics.models.sample import SequencingSample
from barekat_genomics.services import delivery
from barekat_genomics.services.pipeline_service import PipelineService
from barekat_genomics.tasks.celery_app import celery_app

init_sentry()


def _is_retryable(exc):
    return isinstance(exc, (ConnectionError, TimeoutError, RedisConnectionError,
                            RedisTimeoutError, OperationalError, SoftTimeLimitExceeded))


def execute_delivery(db, job_id, token):
    job = delivery.claim(db, job_id, token)
    if not job:
        return {"status": "ignored", "job_id": str(job_id)}
    try:
        sample = db.get(SequencingSample, job.sample_id)
        if not sample:
            raise ValueError("Missing job sample")
        PipelineService(db)._execute_pipeline(job, sample, token=token)
    except delivery.LostDelivery:
        return {"status": "superseded", "job_id": str(job_id)}
    except Exception as exc:
        transient = _is_retryable(exc)
        delivery.fail_attempt(db, job_id, token, type(exc).__name__, transient)
        if not transient:
            capture_exception(exc, job_id=str(job_id), task="run_pipeline")
            raise
    db.refresh(job)
    return {"status": job.status, "job_id": str(job_id), "stage": job.stage, "retries": job.retry_count}


@celery_app.task(
    name="barekat_genomics.run_pipeline", bind=True, max_retries=0,
    soft_time_limit=6 * 3600, time_limit=7 * 3600,
)
def run_pipeline_task(self, job_id: str) -> dict:
    with SessionLocal() as db:
        return execute_delivery(db, uuid.UUID(job_id), self.request.id)
