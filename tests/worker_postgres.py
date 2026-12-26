"""Disposable CI database only. Exercise a real broker and concurrent transactions."""

import os
from types import SimpleNamespace
from unittest.mock import patch

from celery.contrib.testing.worker import start_worker
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from barekat_genomics.api.main import app  # noqa: F401
from barekat_genomics.core.database import SessionLocal
from barekat_genomics.models.patient import Patient
from barekat_genomics.models.report import GenomicReport
from barekat_genomics.models.sample import SequencingSample
from barekat_genomics.services import delivery
from barekat_genomics.services.pipeline_service import PipelineService
from barekat_genomics.tasks.celery_app import celery_app


def main():
    assert os.environ["DATABASE_URL"].endswith("@127.0.0.1:5432/baseline")
    assert os.environ["CELERY_BROKER_URL"] == "redis://127.0.0.1:6379/1"
    with SessionLocal() as db:
        patient = Patient(external_id="synthetic-delivery")
        db.add(patient)
        db.flush()
        sample = SequencingSample(patient_id=patient.id, sample_id="fixture", storage_path="fake", file_type="VCF")
        db.add(sample)
        db.commit()
        job = PipelineService(db).start_pipeline(sample.id, priority="urgent")
        sample_id = sample.id
        job_id, token = job.id, job.celery_task_id
        assert job.stage == "queued" and token
    with celery_app.connection_for_read() as connection:
        queue = celery_app.amqp.queues["urgent"](connection.default_channel)
        message = queue.get(no_ack=False)
        assert message.headers["id"] == token
        assert message.payload[0] == [str(job_id)]
        message.ack()
    barrier = Barrier(2)

    def reserve(_):
        with SessionLocal() as session:
            barrier.wait(timeout=10)
            return delivery.claim(session, job_id, token) is not None

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(reserve, range(2))) == [False, True]
    # Consume an actual message in a dedicated worker with only the analysis stubbed.
    stub = SimpleNamespace(success=True, qc_metrics=SimpleNamespace(passed=True), interpretations=[],
                           variants=[], clinical_content={"schema_version": "1.0"}, report_summary="Example",
                           module_analysis={}, drug_recommendations={})
    with patch("barekat_genomics.services.pipeline_service.run_full_pipeline", return_value=stub):
        with start_worker(celery_app, pool="solo", queues=["default"], perform_ping_check=False):
            with SessionLocal() as db:
                submitted = PipelineService(db).start_pipeline(sample_id, priority="normal")
                new_id = submitted.id
                result = celery_app.AsyncResult(submitted.celery_task_id)
            assert result.get(timeout=30, disable_sync_subtasks=False)["status"] == "completed"
            with SessionLocal() as db:
                assert db.query(GenomicReport).filter_by(pipeline_job_id=new_id).count() == 1
            result.forget()
    print("Redis routing and PostgreSQL exclusive claim passed")


if __name__ == "__main__":
    main()
