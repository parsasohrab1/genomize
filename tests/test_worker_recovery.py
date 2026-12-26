"""Synthetic tests for durable publication and worker ownership."""

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from barekat_genomics.models.patient import Patient
from barekat_genomics.services.organization_service import OrganizationService
from barekat_genomics.models.report import GenomicReport
from barekat_genomics.models.sample import SequencingSample
from barekat_genomics.services import delivery
from barekat_genomics.services.pipeline_service import PipelineService
from barekat_genomics.tasks.pipeline_tasks import execute_delivery


@pytest.fixture
def submitted(db_session, monkeypatch):
    patient = Patient(organization_id=OrganizationService(db_session).ensure_default().id, external_id="delivery")
    db_session.add(patient)
    db_session.flush()
    sample = SequencingSample(patient_id=patient.id, sample_id="fixture", storage_path="fake", file_type="VCF")
    db_session.add(sample)
    db_session.commit()
    sender = Mock()
    monkeypatch.setattr(delivery, "get_runner", lambda _: sender)
    return lambda: PipelineService(db_session).start_pipeline(sample.id, priority="urgent"), sender


def result():
    return SimpleNamespace(success=True, qc_metrics=SimpleNamespace(passed=True), interpretations=[],
                           variants=[], clinical_content={"schema_version": "1.0"}, report_summary="Example",
                           module_analysis={}, drug_recommendations={})


def due(db, job):
    job.recover_at = delivery.now() - timedelta(seconds=1)
    db.commit()
    assert delivery.sweep(db) == 1
    db.refresh(job)


def test_failed_dispatch_recovers(db_session, submitted):
    submit, sender = submitted
    sender.submit.side_effect = ConnectionError()
    job = submit()
    assert job.stage == "retry_wait" and job.retry_count == 1
    assert delivery.sweep(db_session) == 0
    sender.submit.side_effect = None
    due(db_session, job)
    assert job.stage == "queued" and job.celery_task_id and job.celery_queue == "urgent"


def test_dispatch_exhaustion(db_session, submitted):
    submit, sender = submitted
    sender.submit.side_effect = TimeoutError()
    job = submit()
    for _ in range(3):
        due(db_session, job)
    assert job.status == "failed" and job.stage == "dead_letter" and job.recover_at is None
    assert job.retry_count == 3 and sender.submit.call_count == 4


def test_repeated_delivery_commits_once(db_session, submitted, monkeypatch):
    job = submitted[0]()
    runner = Mock(return_value=result())
    monkeypatch.setattr("barekat_genomics.services.pipeline_service.run_full_pipeline", runner)
    args = (db_session, job.id, job.celery_task_id)
    assert execute_delivery(*args)["status"] == "completed"
    assert execute_delivery(*args)["status"] == "ignored"
    assert runner.call_count == db_session.query(GenomicReport).count() == 1
    assert not delivery.cancel(db_session, job.id)


def test_abandoned_worker_cannot_write_after_recovery(db_session, submitted):
    job = submitted[0]()
    token = job.celery_task_id
    assert delivery.claim(db_session, job.id, token)
    assert delivery.claim(db_session, job.id, token) is None
    due(db_session, job)
    assert job.stage == "retry_wait"
    due(db_session, job)
    assert token != job.celery_task_id
    assert delivery.claim(db_session, job.id, job.celery_task_id)
    with pytest.raises(delivery.LostDelivery):
        delivery.guard(db_session, job.id, token)


@pytest.mark.parametrize("kind", ["raised", "returned", "qc"])
def test_worker_failures(db_session, submitted, monkeypatch, kind):
    job = submitted[0]()
    bad = result()
    bad.success = False
    bad.retryable = kind == "returned"
    bad.qc_metrics.passed = kind != "qc"
    runner = Mock(side_effect=TimeoutError()) if kind == "raised" else Mock(return_value=bad)
    monkeypatch.setattr("barekat_genomics.services.pipeline_service.run_full_pipeline", runner)
    execute_delivery(db_session, job.id, job.celery_task_id)
    assert job.status == ("failed" if kind == "qc" else "pending")
    assert job.retry_count == (0 if kind == "qc" else 1)
    assert not db_session.query(GenomicReport).count()


def test_cancel_before_start(db_session, submitted, client):
    job = submitted[0]()
    url = f"/api/v1/pipeline/jobs/{job.id}/cancel"
    assert client.post(url).json()["status"] == "cancelled"
    assert client.post(url).status_code == 409
    db_session.refresh(job)
    assert execute_delivery(db_session, job.id, job.celery_task_id)["status"] == "ignored"


def test_cancel_at_publication_boundary(db_session, submitted, monkeypatch):
    job = submitted[0]()

    def cancel_during_work(*args, **kwargs):
        assert delivery.cancel(db_session, job.id)
        return result()

    monkeypatch.setattr("barekat_genomics.services.pipeline_service.run_full_pipeline", cancel_during_work)
    assert execute_delivery(db_session, job.id, job.celery_task_id)["status"] == "superseded"
    assert job.status == "cancelled" and not db_session.query(GenomicReport).count()


def test_lost_message_replaced_and_old_token_ignored(db_session, submitted):
    job = submitted[0]()
    token = job.celery_task_id
    due(db_session, job)
    assert job.error_message == "delivery_timeout" and job.stage == "retry_wait"
    due(db_session, job)
    assert execute_delivery(db_session, job.id, token)["status"] == "ignored"
    assert job.retry_count == 1 and job.stage == "queued"


def test_dispatch_ack_loss_does_not_reset_a_claim(db_session, submitted):
    submit, sender = submitted

    def accepted(job, sample):
        assert delivery.claim(db_session, job.id, job.celery_task_id)
        raise TimeoutError("lost broker acknowledgement")

    sender.submit.side_effect = accepted
    job = submit()
    assert job.status == "running" and job.retry_count == 0
