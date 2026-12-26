"""Exercise clinical routes using isolated synthetic organizations."""

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from barekat_genomics.api import deps
from barekat_genomics.core.config import Settings
from barekat_genomics.core.security import create_access_token
from barekat_genomics.models.audit import AuditLog
from barekat_genomics.models.patient import Patient
from barekat_genomics.models.pipeline import PipelineJob
from barekat_genomics.models.report import GenomicReport
from barekat_genomics.models.sample import SequencingSample
from barekat_genomics.models.user import User
from barekat_genomics.models.variant import Variant
from barekat_genomics.services.organization_service import OrganizationService


@pytest.fixture
def labs(db_session):
    db = db_session
    organizations = OrganizationService(db)
    rows = []
    for org in (organizations.ensure_default(), organizations.create(
        slug="second", name="Second", deployment_mode="saas"
    )):
        user = User(email=f"{org.slug}@example.test", full_name="Test", hashed_password="unused",
                    organization_id=org.id, role="admin")
        db.add(user)
        db.flush()
        patient = Patient(external_id=org.slug, organization_id=org.id, assigned_clinician_id=user.id)
        db.add(patient)
        db.flush()
        sample = SequencingSample(patient_id=patient.id, sample_id=org.slug, storage_path="fixture", file_type="VCF")
        db.add(sample)
        db.flush()
        job = PipelineJob(sample_id=sample.id)
        db.add(job)
        db.flush()
        report = GenomicReport(patient_id=patient.id, pipeline_job_id=job.id, summary=org.slug, status="completed")
        db.add_all([report, AuditLog(organization_id=org.id, action=org.slug, resource_type="fixture"),
                    Variant(sample_id=sample.id, pipeline_job_id=job.id, chromosome="1", position=42,
                            ref_allele="A", alt_allele="G", variant_type="SNP")])
        db.flush()
        rows.append(SimpleNamespace(org=org, user=user, patient=patient, sample=sample, job=job, report=report))
    db.add(Patient(external_id="unassigned"))
    db.commit()
    return rows


@pytest.mark.parametrize("route,field", [
    ("patients/", "patient"), ("samples/", "sample"), ("pipeline/jobs", "job"),
    ("reports/", "report"), ("variants/", "variant"), ("audit/logs", "audit"),
])
def test_scoped_lists(client, labs, route, field):
    response = client.get("/api/v1/" + route)
    assert response.status_code == 200, response.text
    rows = response.json()
    assert len(rows) == 1
    if field == "variant":
        assert rows[0]["patient_external_id"] == labs[0].org.slug
    elif field == "audit":
        assert rows[0]["action"] == labs[0].org.slug
    else:
        assert rows[0]["id"] == str(getattr(labs[0], field).id)


def test_scoped_counts_and_pagination(client, labs):
    stats = client.get("/api/v1/dashboard/stats").json()
    for field in ("total_patients", "total_samples", "active_pipelines", "completed_reports", "variants_detected"):
        assert stats[field] == 1, stats
    assert client.get("/api/v1/samples/?limit=1").json()[0]["id"] == str(labs[0].sample.id)


def test_other_records_are_not_available(client, labs):
    other = labs[1]
    for path in (f"patients/{other.patient.id}", f"samples/{other.sample.id}",
                 f"pipeline/jobs/{other.job.id}", f"pipeline/jobs/{other.job.id}/qc",
                 f"reports/{other.report.id}", f"reports/{other.report.id}/pdf",
                 f"reports/{other.report.id}/pending-variants", f"ehr/export/{other.patient.id}"):
        assert client.get("/api/v1/" + path).status_code == 404, path
    assert client.post("/api/v1/pipeline/run", json={"sample_id": str(other.sample.id)}).status_code == 404
    assert client.patch(f"/api/v1/users/{other.user.id}/active", json={"is_active": False}).status_code == 404
    assert client.post(f"/api/v1/pipeline/jobs/{other.job.id}/cancel").status_code == 404


def test_membership_checked_on_each_request(client, labs, db_session, monkeypatch):
    monkeypatch.setattr(deps, "get_settings", lambda: SimpleNamespace(auth_enabled=True))
    a, b = labs
    token = create_access_token(str(a.user.id), "admin", a.user.email, str(a.org.id))
    headers = {"Authorization": f"Bearer {token}", "X-Organization-Id": str(b.org.id)}
    path = "/api/v1/patients/"
    assert client.get(path, headers=headers).status_code == 403
    svc = OrganizationService(db_session)
    membership = svc.add_member(b.org.id, a.user.id, org_role="owner")
    assert client.get(path, headers=headers).json()[0]["id"] == str(b.patient.id)
    db_session.delete(membership)
    db_session.commit()
    assert client.get(path, headers=headers).status_code == 403
    headers.pop("X-Organization-Id")
    assert client.get(path, headers=headers).json()[0]["id"] == str(a.patient.id)
    a.org.is_active = False
    db_session.commit()
    assert client.get(path, headers=headers).status_code == 403


def test_physician_scope(client, labs, db_session, monkeypatch):
    monkeypatch.setattr(deps, "get_settings", lambda: SimpleNamespace(auth_enabled=True))
    a = labs[0]
    a.user.role = "physician"
    db_session.add(Patient(external_id="different-physician", organization_id=a.org.id))
    db_session.commit()
    token = create_access_token(str(a.user.id), "physician", a.user.email, str(a.org.id))
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/dashboard/stats", headers=headers).json()["total_patients"] == 1
    assert client.get("/api/v1/pipeline/jobs", headers=headers).status_code == 403


def test_audit_attribution(client, labs, db_session):
    response = client.post("/api/v1/patients/", json={"external_id": "new"})
    assert response.status_code == 201
    event = db_session.query(AuditLog).filter_by(action="create_patient").one()
    assert event.organization_id == labs[0].org.id


@pytest.mark.parametrize("override", [
    {"debug": True}, {"auth_enabled": False}, {"audit_log_enabled": False},
    {"secret_key": "change-me-in-production"}, {"encryption_key": "a" * 40},
    {"s3_secret_key": "barekatsecret"},
])
def test_production_validation(override):
    values = dict(app_env="production", debug=False, auth_enabled=True, audit_log_enabled=True,
                  secret_key="a" * 40, encryption_key="b" * 40, s3_secret_key="fixture",
                  database_url="postgresql://db.example.test/app")
    assert Settings(_env_file=None, **values).is_production
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{**values, **override})


def test_changed_role_invalidates_session(client, labs, db_session, monkeypatch):
    monkeypatch.setattr(deps, "get_settings", lambda: SimpleNamespace(auth_enabled=True))
    a = labs[0]
    token = create_access_token(str(a.user.id), "admin", a.user.email, str(a.org.id))
    a.user.role = "lab_tech"
    db_session.commit()
    assert client.get("/api/v1/patients/", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_pending_report_not_shown_to_physician(client, labs, db_session, monkeypatch):
    monkeypatch.setattr(deps, "get_settings", lambda: SimpleNamespace(auth_enabled=True))
    a = labs[0]
    a.user.role = "physician"
    a.report.status = "pending_review"
    db_session.commit()
    token = create_access_token(str(a.user.id), "physician", a.user.email, str(a.org.id))
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get(f"/api/v1/reports/{a.report.id}", headers=headers).status_code == 404
    assert client.get("/api/v1/dashboard/stats", headers=headers).json()["variants_detected"] == 0


def test_stale_token_membership_denied(client, labs, monkeypatch):
    monkeypatch.setattr(deps, "get_settings", lambda: SimpleNamespace(auth_enabled=True))
    a, b = labs
    token = create_access_token(str(a.user.id), "admin", a.user.email, str(b.org.id))
    assert client.get("/api/v1/dashboard/stats", headers={"Authorization": f"Bearer {token}"}).status_code == 403
