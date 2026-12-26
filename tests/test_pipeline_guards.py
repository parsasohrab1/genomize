"""Only synthetic records and stubbed processing are used here."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from barekat_genomics.models.patient import Patient
from barekat_genomics.services.organization_service import OrganizationService
from barekat_genomics.models.pipeline import PipelineJob
from barekat_genomics.models.report import GenomicReport
from barekat_genomics.models.sample import SequencingSample
from barekat_genomics.models.variant import Variant
from barekat_genomics.modules.analyzer import analyze_module
from barekat_genomics.pipeline import mode
from barekat_genomics.pipeline.guards import InvalidInput
from barekat_genomics.services.pipeline_service import PipelineService


@pytest.fixture
def inputs(db_session):
    patient = Patient(organization_id=OrganizationService(db_session).ensure_default().id, external_id="synthetic-pair")
    db_session.add(patient)
    db_session.flush()
    rows = [SequencingSample(patient_id=patient.id, sample_id=label, storage_path=label, file_type="VCF")
            for label in ("first", "second")]
    db_session.add_all(rows)
    db_session.commit()
    return rows


@pytest.fixture
def runner(monkeypatch):
    mock = Mock()
    monkeypatch.setattr("barekat_genomics.services.pipeline_service.run_full_pipeline", mock)
    return mock


def result():
    return SimpleNamespace(success=True, qc_metrics=SimpleNamespace(passed=True, warnings=[]),
                           interpretations=[], variants=[], clinical_content={"schema_version": "1.0"},
                           report_summary="Example", module_analysis={}, drug_recommendations={})


@pytest.mark.parametrize("problem", ["self", "missing", "patient", "build", "path", "unexpected", "type"])
def test_invalid_submission(db_session, inputs, runner, problem):
    primary, paired = inputs
    module = "tumor_normal"
    if problem == "patient":
        other = Patient(organization_id=OrganizationService(db_session).ensure_default().id, external_id="other")
        db_session.add(other)
        db_session.flush()
        paired.patient_id = other.id
    elif problem == "build":
        paired.genome_build = "different"
    elif problem == "path":
        paired.storage_path = primary.storage_path
    elif problem == "self":
        paired = primary
    elif problem == "unexpected":
        module = "pharmacogenomics"
    elif problem == "type":
        primary.file_type = "invalid"
    db_session.commit()
    with pytest.raises(InvalidInput):
        PipelineService(db_session).start_pipeline(
            primary.id, False, module=module, paired_sample_id=None if problem == "missing" else paired.id
        )
    runner.assert_not_called()
    assert db_session.query(PipelineJob).count() == 0


@pytest.mark.parametrize("paired", [True, False])
@pytest.mark.parametrize("problem", ["qc", "error", "incomplete", "missing_qc", "missing_result"])
def test_rejected_results_never_publish(db_session, inputs, runner, paired, problem):
    primary, secondary = inputs
    bad = result()
    if problem == "qc":
        bad.qc_metrics.passed = False
    elif problem == "error":
        bad.success = False
    elif problem == "incomplete":
        bad.variants = [object()]
    elif problem == "missing_qc":
        bad.qc_metrics = None
    else:
        bad = None
    runner.return_value = bad
    kwargs = dict(module="tumor_normal", paired_sample_id=secondary.id) if paired else {}
    job = PipelineService(db_session).start_pipeline(primary.id, False, **kwargs)
    assert job.status == "failed" and job.completed_at and job.error_message
    assert job.error_message.startswith("paired_") == paired
    assert runner.call_count == 1
    assert db_session.query(GenomicReport).count() == db_session.query(Variant).count() == 0
    assert primary.status != "processed"


def test_valid_empty_result_is_distinct_from_absent(db_session, inputs, runner):
    primary, paired = inputs
    runner.side_effect = [result(), result()]
    job = PipelineService(db_session).start_pipeline(
        primary.id, False, module="tumor_normal", paired_sample_id=paired.id
    )
    assert job.status == "completed" and runner.call_count == 2
    assert runner.call_args.kwargs["normal_interpretations"] == []
    report = db_session.query(GenomicReport).one()
    assert report.variant_summary["execution"]["mode"] == "simulated"
    assert job.qc_metrics["paired_passed"] is True
    with pytest.raises(ValueError, match="Missing paired"):
        analyze_module("tumor_normal", [])


@pytest.mark.parametrize("change", ["mode", "build"])
def test_worker_rechecks_submission(db_session, inputs, runner, change):
    primary, paired = inputs
    job = PipelineJob(sample_id=primary.id, paired_sample_id=paired.id, module="tumor_normal",
                      qc_metrics={"requested_mode": "production" if change == "mode" else "simulated"})
    if change == "build":
        paired.genome_build = "changed"
    db_session.add(job)
    db_session.commit()
    PipelineService(db_session)._execute_pipeline(job, primary)
    assert job.status == "failed"
    runner.assert_not_called()


def test_no_fallback(monkeypatch):
    monkeypatch.setattr(mode, "get_settings", lambda: SimpleNamespace(pipeline_mode="production"))
    monkeypatch.setattr(mode, "missing_production_tools", lambda: ["missing"])
    with pytest.raises(RuntimeError, match="fallback disabled"):
        mode.checked_production_mode()


def test_invalid_pair_api(client, inputs, runner):
    response = client.post("/api/v1/pipeline/run", json={
        "sample_id": str(inputs[0].id), "module": "tumor_normal",
        "paired_sample_id": str(inputs[0].id),
    })
    assert response.status_code == 422
    runner.assert_not_called()


def test_simulation_cannot_enter_production(db_session, inputs, runner, monkeypatch):
    from barekat_genomics.services.report_service import ReportService, UnresolvedReportError

    runner.return_value = result()
    PipelineService(db_session).start_pipeline(inputs[0].id, False)
    report = db_session.query(GenomicReport).one()
    report.status = "completed"
    db_session.commit()
    monkeypatch.setattr("barekat_genomics.services.report_service.get_settings",
                        lambda: SimpleNamespace(app_env="production"))
    with pytest.raises(UnresolvedReportError, match="Production export"):
        ReportService(db_session).export_for_ehr(report.patient_id)


def test_same_count_different_records_are_rejected():
    from barekat_genomics.pipeline.guards import failure_reason

    output = result()
    first = SimpleNamespace(chromosome="1", position=1, ref_allele="A", alt_allele="G")
    other = SimpleNamespace(chromosome="1", position=2, ref_allele="A", alt_allele="G")
    output.variants = [first]
    output.interpretations = [(other, object())]
    assert failure_reason(output) == "incomplete_result"
