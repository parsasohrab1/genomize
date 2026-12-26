from copy import deepcopy

import pytest

from barekat_genomics.core.review import REPORT_STATUS_PENDING_FINAL
from barekat_genomics.models.patient import Patient
from barekat_genomics.services.organization_service import OrganizationService
from barekat_genomics.models.pipeline import PipelineJob
from barekat_genomics.models.report import GenomicReport
from barekat_genomics.models.sample import SequencingSample
from barekat_genomics.models.user import User
from barekat_genomics.services.report_service import ReportService, UnresolvedReportError
from barekat_genomics.services.report_snapshot import verify_snapshot


@pytest.fixture
def approved(db_session):
    db = db_session
    user = User(email="approver@example.test", hashed_password="unused", full_name="Reviewer")
    patient = Patient(organization_id=OrganizationService(db_session).ensure_default().id, external_id="sample-only")
    db.add_all([patient, user])
    db.flush()
    sample = SequencingSample(patient_id=patient.id, sample_id="fixture", file_type="VCF", storage_path="fake")
    db.add(sample)
    db.flush()
    job = PipelineJob(sample_id=sample.id, status="completed")
    db.add(job)
    db.flush()
    report = GenomicReport(patient_id=patient.id, pipeline_job_id=job.id, summary="First",
                           drug_recommendations={}, status=REPORT_STATUS_PENDING_FINAL)
    db.add(report)
    db.commit()
    return ReportService(db).approve_report(report.id, user.id)


def test_pdf_and_export_do_not_mutate_approval(db_session, approved):
    service = ReportService(db_session)
    original = deepcopy(approved.clinical_content)
    approved.patient.external_id = "renamed"
    db_session.commit()
    for _ in range(2):
        assert service.generate_pdf(approved.id).startswith(b"%PDF")
        db_session.refresh(approved)
        assert approved.clinical_content == original
        verify_snapshot(approved)
    export = service.export_for_ehr(approved.patient_id)
    assert export.patient_ehr_id == "sample-only"
    assert export.clinical_content == original


def test_correction_requires_fresh_approval(db_session, approved):
    service = ReportService(db_session)
    original = deepcopy(approved.clinical_content)
    actor = approved.approved_by
    child = service.start_revision(approved.id, actor, "Typo", "Corrected")
    assert child.revision == 2 and child.previous_report_id == approved.id
    assert not child.clinical_content["digital_signature"] and child.approved_by is None
    assert service.start_revision(approved.id, actor, "Fork", "Invalid") is None
    assert service.export_for_ehr(approved.patient_id).report_id == approved.id
    assert service.approve_report(child.id, actor)
    assert service.approve_report(child.id, actor) is None
    verify_snapshot(child)
    assert child.clinical_content["digital_signature"] != original["digital_signature"]
    assert service.export_for_ehr(approved.patient_id).report_summary == "Corrected"
    db_session.refresh(approved)
    assert approved.clinical_content == original and approved.summary == "First"


def test_invalid_snapshot_blocks_output(db_session, approved):
    approved.summary = "changed"
    service = ReportService(db_session)
    with pytest.raises(UnresolvedReportError):
        service.generate_pdf(approved.id)
    with pytest.raises(UnresolvedReportError):
        service.export_for_ehr(approved.patient_id)


def test_revision_api(client, approved):
    from barekat_genomics.api.deps import CurrentUser, get_current_user

    actor = CurrentUser(approved.approved_by, "approver@example.test", "admin", "Reviewer", approved.patient.organization_id)
    client.app.dependency_overrides[get_current_user] = lambda: actor
    endpoint = f"/api/v1/reports/{approved.id}/revisions"
    assert client.post(endpoint, json={"summary": "Correction", "reason": " "}).status_code == 422
    body = {"summary": "Correction", "reason": "Typo"}
    response = client.post(endpoint, json=body)
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["previous_report_id"] == str(approved.id)
    assert data["revision"] == 2 and data["status"] == REPORT_STATUS_PENDING_FINAL
    assert client.post(endpoint, json=body).status_code == 409
    assert client.get(f"/api/v1/reports/{approved.id}").json()["summary"] == "First"
