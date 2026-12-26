"""Synthetic persistence tests. No reference downloads or real sample inputs."""

from types import SimpleNamespace as Record

import pytest
from sqlalchemy.exc import IntegrityError

from barekat_genomics.core.review import REPORT_STATUS_COMPLETED, REPORT_STATUS_PENDING_FINAL, VARIANT_REVIEW_APPROVED
from barekat_genomics.models.patient import Patient
from barekat_genomics.models.pipeline import PipelineJob
from barekat_genomics.models.report import GenomicReport
from barekat_genomics.models.sample import SequencingSample
from barekat_genomics.models.user import User
from barekat_genomics.models.variant import Variant, VariantAnnotation
from barekat_genomics.services.pipeline_service import PipelineService
from barekat_genomics.services.report_service import ReportService
from barekat_genomics.services.review_service import ReviewService


@pytest.fixture
def sample(db_session):
    patient = Patient(external_id="synthetic")
    db_session.add(patient)
    db_session.flush()
    row = SequencingSample(patient_id=patient.id, sample_id="test", file_type="VCF", storage_path="fixture")
    db_session.add(row)
    db_session.commit()
    return row


def fake_result(label):
    qc = Record(total_reads=1, mean_quality=1, gc_content=0, duplication_rate=0, mean_depth=1,
                coverage_pct_10x=0, coverage_pct_20x=0, passed=True, warnings=[])
    call = Record(chromosome="1", position=42, ref_allele="A", alt_allele="G",
                  variant_type="SNP", quality_score=1, depth=1, rs_id=None)
    ann = Record(gene=label, consequence=None, clinical_significance=None, pharmacogenomic_effect=None,
                 priority_score=1, ml_score=1.0, ml_confidence=1.0, interpretation="fixture")
    return Record(success=True, qc_metrics=qc, interpretations=[(call, ann)], variants=[call],
                  report_summary="fixture", drug_recommendations={}, clinical_content={"schema_version": "1.0"}, module_analysis={})


def test_three_runs_are_independent(db_session, sample, monkeypatch):
    db = db_session
    pipeline = PipelineService(db)
    reviews = ReviewService(db)
    reports = ReportService(db)
    rows = []
    for label in ("one", "two", "three"):
        monkeypatch.setattr("barekat_genomics.services.pipeline_service.run_full_pipeline",
                            lambda *args, **kwargs: fake_result(label))
        job = pipeline.start_pipeline(sample.id, async_mode=False)
        rows.append(db.query(GenomicReport).filter_by(pipeline_job_id=job.id).one())
    assert db.query(Variant).count() == 3
    for report, expected in zip(rows, ("one", "two", "three")):
        assert [v["gene"] for v in reports._variants_for_report(report)] == [expected]
        assert [a.gene for _, a in reviews.get_pending_variants(report.id)] == [expected]
    reviewer_user = User(email="review@example.test", hashed_password="unused", full_name="Review")
    db.add(reviewer_user)
    db.flush()
    reviewer = reviewer_user.id
    ann = reviews.get_pending_variants(rows[0].id)[0][1]
    assert reviews.review_variant(rows[1].id, ann.id, reviewer, VARIANT_REVIEW_APPROVED) is None
    assert reviews.review_variant(rows[0].id, ann.id, reviewer, VARIANT_REVIEW_APPROVED)
    assert [reviews.pending_variant_count(r.id) for r in rows] == [0, 1, 1]
    # One finalized run, one newer finalized run and a third pending run.
    other = reviews.get_pending_variants(rows[1].id)[0][1]
    assert reviews.review_variant(rows[1].id, other.id, reviewer, VARIANT_REVIEW_APPROVED)
    rows[0].status = rows[1].status = REPORT_STATUS_COMPLETED
    db.commit()
    monkeypatch.setattr(reports, "get_clinical_content", lambda report: None)
    export = reports.export_for_ehr(sample.patient_id)
    assert export.report_id == rows[1].id
    assert [v.id for v in export.variants] == [other.variant_id]


def test_duplicate_rolls_back_whole_result(db_session, sample, monkeypatch):
    result = fake_result("duplicate")
    result.variants *= 2
    result.interpretations *= 2
    monkeypatch.setattr("barekat_genomics.services.pipeline_service.run_full_pipeline",
                        lambda *args, **kwargs: result)
    with pytest.raises(IntegrityError):
        PipelineService(db_session).start_pipeline(sample.id, async_mode=False)
    assert db_session.query(PipelineJob).one().status == "failed"
    for model in (Variant, VariantAnnotation, GenomicReport):
        assert db_session.query(model).count() == 0


def test_legacy_is_not_rebuilt_or_approved(db_session, sample):
    db = db_session
    job = PipelineJob(sample_id=sample.id, results_scoped=False)
    db.add(job)
    db.flush()
    report = GenomicReport(patient_id=sample.patient_id, pipeline_job_id=job.id, status=REPORT_STATUS_PENDING_FINAL)
    db.add(report)
    db.commit()
    reviewer = User(email="review@example.test", hashed_password="unused", full_name="Review")
    db.add(reviewer)
    db.flush()
    assert ReportService(db).approve_report(report.id, reviewer.id) is None
    assert not ReviewService(db).has_scoped_results(report)
    assert ReportService(db)._variants_for_report(report) == []
    with pytest.raises(ValueError, match="reconciliation"):
        ReportService(db).get_clinical_content(report, refresh=True)
