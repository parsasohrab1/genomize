"""Genomic report service."""

import uuid
from copy import deepcopy
from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from barekat_genomics.core.config import get_settings
from barekat_genomics.core.rbac import Role, is_physician_role, is_privileged_role
from barekat_genomics.core.review import REPORT_STATUS_COMPLETED, REPORT_STATUS_PENDING_FINAL
from barekat_genomics.models.patient import Patient
from barekat_genomics.models.report import GenomicReport
from barekat_genomics.models.sample import SequencingSample
from barekat_genomics.models.user import User
from barekat_genomics.models.variant import Variant, VariantAnnotation
from barekat_genomics.pipeline.report_builder import rebuild_clinical_content_from_db, validate_clinical_content
from barekat_genomics.schemas import EHRVariantExport, VariantAnnotationResponse, VariantWithAnnotation
from barekat_genomics.services.pdf_service import generate_clinical_pdf
from barekat_genomics.services.review_service import ReviewService


from barekat_genomics.services.report_snapshot import (
    UnresolvedReportError, approval_mac, utc_text, verify_snapshot,
)


def _report_mode(report: GenomicReport) -> str | None:
    return ((report.variant_summary or {}).get("execution") or {}).get("mode")


class ReportService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.review = ReviewService(db)

    def get_report(self, report_id: uuid.UUID) -> GenomicReport | None:
        return self.db.query(GenomicReport).filter(GenomicReport.id == report_id).first()

    def get_clinical_content(self, report: GenomicReport, *, refresh: bool = False) -> dict:
        verify_snapshot(report)
        if report.status == REPORT_STATUS_COMPLETED and not report.clinical_content:
            raise UnresolvedReportError("Final report has no archived content")
        if report.clinical_content and (not refresh or report.status == REPORT_STATUS_COMPLETED):
            return validate_clinical_content(report.clinical_content)

        if not self.review.has_scoped_results(report):
            raise UnresolvedReportError("Report requires historical result reconciliation")
        patient = self.db.query(Patient).filter(Patient.id == report.patient_id).first()
        variants_data = self._variants_for_report(report, for_clinician=True)
        content = rebuild_clinical_content_from_db(
            variants_data,
            report.drug_recommendations,
            patient_external_id=patient.external_id if patient else None,
        )
        return validate_clinical_content(content)

    def _variants_for_report(
        self,
        report: GenomicReport,
        *,
        for_clinician: bool = False,
    ) -> list[dict]:
        query = (
            self.db.query(Variant, VariantAnnotation)
            .join(VariantAnnotation, VariantAnnotation.variant_id == Variant.id)
            .join(SequencingSample, SequencingSample.id == Variant.sample_id)
            .filter(SequencingSample.patient_id == report.patient_id)
        )
        if not self.review.has_scoped_results(report):
            return []
        rows = query.filter(Variant.pipeline_job_id == report.pipeline_job_id).all()
        result = []
        for v, ann in rows:
            if for_clinician and ann.requires_genetic_review and ann.review_status == "rejected":
                continue
            result.append(
                {
                    "chromosome": v.chromosome,
                    "position": v.position,
                    "ref_allele": v.ref_allele,
                    "alt_allele": v.alt_allele,
                    "variant_type": v.variant_type,
                    "quality_score": v.quality_score,
                    "depth": v.depth,
                    "rs_id": v.rs_id,
                    "gene": ann.gene,
                    "consequence": ann.consequence,
                    "annotation": {
                        "gene": ann.gene,
                        "consequence": ann.consequence,
                        "clinical_significance": ann.clinical_significance,
                        "pharmacogenomic_effect": ann.pharmacogenomic_effect,
                        "priority_score": ann.priority_score,
                        "ml_score": ann.ml_score,
                        "ml_confidence": ann.ml_confidence,
                        "interpretation": ann.interpretation,
                        "review_status": ann.review_status,
                        "requires_genetic_review": ann.requires_genetic_review,
                    },
                }
            )
        return result

    def list_all(self, skip: int = 0, limit: int = 50) -> list[GenomicReport]:
        return (
            self.db.query(GenomicReport)
            .order_by(GenomicReport.created_at.desc())
            .offset(skip)
            .limit(limit)
            .all()
        )

    def list_for_user(
        self,
        user_id: uuid.UUID,
        role: str,
        skip: int = 0,
        limit: int = 50,
    ) -> list[GenomicReport]:
        query = self.db.query(GenomicReport)
        if is_physician_role(role):
            query = query.join(Patient).filter(
                Patient.assigned_clinician_id == user_id,
                GenomicReport.status == REPORT_STATUS_COMPLETED,
            )
        elif not is_privileged_role(role):
            query = query.join(Patient).filter(Patient.assigned_clinician_id == user_id)
        return query.order_by(GenomicReport.created_at.desc()).offset(skip).limit(limit).all()

    def _locked_report(self, report_id):
        return (self.db.query(GenomicReport).filter_by(id=report_id)
                .populate_existing().with_for_update().first())

    def start_revision(self, report_id, actor_id, reason, summary):
        parent = self._locked_report(report_id)
        if not parent or parent.status != REPORT_STATUS_COMPLETED or not parent.approval_snapshot:
            return None
        verify_snapshot(parent)
        if self.db.query(GenomicReport.id).filter_by(previous_report_id=parent.id).first():
            return None
        content = deepcopy(parent.clinical_content)
        content["digital_signature"] = None
        child = GenomicReport(
            patient_id=parent.patient_id, pipeline_job_id=parent.pipeline_job_id,
            report_type=parent.report_type, revision=parent.revision + 1,
            previous_report_id=parent.id, revision_reason=reason, revised_by=actor_id,
            summary=summary, status=REPORT_STATUS_PENDING_FINAL, clinical_content=content,
            variant_summary=deepcopy(parent.variant_summary),
            drug_recommendations=deepcopy(parent.drug_recommendations),
        )
        self.db.add(child)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            if self.db.query(GenomicReport.id).filter_by(previous_report_id=report_id).first():
                return None
            raise
        return child

    def approve_report(
        self,
        report_id: uuid.UUID,
        approver_id: uuid.UUID,
        clinician_notes: str | None = None,
    ) -> GenomicReport | None:
        report = self._locked_report(report_id)
        if not report:
            return None
        if report.status != REPORT_STATUS_PENDING_FINAL or not self.review.has_scoped_results(report):
            return None
        if get_settings().app_env == "production" and _report_mode(report) != "production":
            raise UnresolvedReportError("Production approval requires confirmed production results")
        if self.review.pending_variant_count(report_id) > 0:
            return None

        patient = self.db.get(Patient, report.patient_id)
        approver = self.db.query(User.full_name).filter_by(id=approver_id).first()
        if not patient or not approver:
            return None
        if report.previous_report_id:
            parent = self.get_report(report.previous_report_id)
            if not parent or not parent.approval_snapshot or parent.pipeline_job_id != report.pipeline_job_id:
                return None
            verify_snapshot(parent)
            content = deepcopy(parent.clinical_content)
            snapshot = deepcopy(parent.approval_snapshot)
        else:
            original = report.clinical_content or {}
            content = self.get_clinical_content(report, refresh=True)
            variants = self.get_patient_variants(
                patient.id, pipeline_job_id=report.pipeline_job_id, approved_only=True
            )
            snapshot = {
                "external_id": patient.external_id,
                "ehr_id": patient.ehr_patient_id or patient.external_id,
                "variants": [v.model_dump(mode="json") for v in variants],
                "source_metadata": original.get("metadata") or {},
            }
        snapshot["approver_name"] = approver.full_name
        report.approval_snapshot = snapshot
        report.status = REPORT_STATUS_COMPLETED
        report.approved_by = approver_id
        report.approved_at = report.finalized_at = datetime.now(timezone.utc)
        report.clinician_notes = clinician_notes
        report.clinical_content = content
        content["digital_signature"] = {
            "signature": approval_mac(report),
            "signed_at": utc_text(report.approved_at),
            "approver_id": str(approver_id),
        }
        self.db.commit()
        self.db.refresh(report)
        return report

    def generate_pdf(self, report_id: uuid.UUID) -> bytes:
        report = self.get_report(report_id)
        if not report:
            raise ValueError("Report not found")

        patient = self.db.query(Patient).filter(Patient.id == report.patient_id).first()
        content = self.get_clinical_content(report, refresh=False)
        snapshot = report.approval_snapshot or {}
        approver = None
        if report.approved_by and not snapshot:
            approver = self.db.query(User.full_name).filter(User.id == report.approved_by).first()

        digital_sig = None
        if content.get("digital_signature"):
            digital_sig = content["digital_signature"].get("signature")

        return generate_clinical_pdf(
            report_id=str(report.id),
            patient_external_id=snapshot.get("external_id") or (patient.external_id if patient else str(report.patient_id)[:8]),
            clinical_content=content,
            report_status=report.status,
            created_at=report.created_at,
            approved_at=report.approved_at,
            approver_name=snapshot.get("approver_name") or (approver.full_name if approver else None),
            execution_mode=_report_mode(report), revision=report.revision, summary=report.summary,
            digital_signature=digital_sig,
        )

    def list_by_patient(self, patient_id: uuid.UUID, role: str | None = None) -> list[GenomicReport]:
        query = self.db.query(GenomicReport).filter(GenomicReport.patient_id == patient_id)
        if is_physician_role(role):
            query = query.filter(GenomicReport.status == REPORT_STATUS_COMPLETED)
        return query.order_by(GenomicReport.created_at.desc()).all()

    def get_patient_variants(
        self,
        patient_id: uuid.UUID,
        *,
        role: str | None = None,
        pipeline_job_id: uuid.UUID | None = None,
        approved_only: bool = False,
    ) -> list[VariantWithAnnotation]:
        samples = self.db.query(SequencingSample).filter(SequencingSample.patient_id == patient_id).all()
        sample_ids = [s.id for s in samples]
        query = self.db.query(Variant).filter(
            Variant.sample_id.in_(sample_ids), Variant.pipeline_job_id.isnot(None)
        )
        if pipeline_job_id is not None:
            query = query.filter(Variant.pipeline_job_id == pipeline_job_id)
        variants = query.all()

        result = []
        for v in variants:
            annotations = (
                self.db.query(VariantAnnotation).filter(VariantAnnotation.variant_id == v.id).all()
            )
            if approved_only:
                annotations = [a for a in annotations if not a.requires_genetic_review or a.review_status == "approved"]
            if is_physician_role(role):
                annotations = [
                    a for a in annotations if self.review.clinician_may_view_variant(a, patient_id)
                ]
            if not annotations:
                continue
            result.append(
                VariantWithAnnotation(
                    id=v.id,
                    chromosome=v.chromosome,
                    position=v.position,
                    ref_allele=v.ref_allele,
                    alt_allele=v.alt_allele,
                    variant_type=v.variant_type,
                    quality_score=v.quality_score,
                    rs_id=v.rs_id,
                    annotations=[VariantAnnotationResponse.model_validate(a) for a in annotations],
                )
            )
        return result

    def export_for_ehr(self, patient_id: uuid.UUID) -> EHRVariantExport | None:
        patient = self.db.query(Patient).filter(Patient.id == patient_id).first()
        if not patient:
            return None

        latest_report = (
            self.db.query(GenomicReport)
            .filter(GenomicReport.patient_id == patient_id, GenomicReport.status == REPORT_STATUS_COMPLETED)
            .order_by(GenomicReport.created_at.desc())
            .first()
        )

        mode = _report_mode(latest_report) if latest_report else None
        if latest_report and get_settings().app_env == "production" and mode != "production":
            raise UnresolvedReportError("Production export requires confirmed production results")
        if latest_report and latest_report.approval_snapshot is not None:
            verify_snapshot(latest_report)
            snap = latest_report.approval_snapshot
            return EHRVariantExport(
                execution_mode=mode, patient_ehr_id=snap["ehr_id"], report_id=latest_report.id,
                issued_at=latest_report.finalized_at, variants=snap["variants"],
                drug_recommendations=latest_report.drug_recommendations,
                report_summary=latest_report.summary, clinical_content=latest_report.clinical_content,
            )
        variants = []
        clinical = None
        scoped = latest_report is not None and self.review.has_scoped_results(latest_report)
        if latest_report and scoped:
            variants = self.get_patient_variants(
                patient_id, role=Role.CLINICIAN.value, pipeline_job_id=latest_report.pipeline_job_id
            )
        if latest_report and (latest_report.clinical_content or scoped):
            clinical = self.get_clinical_content(latest_report)

        return EHRVariantExport(
            execution_mode=mode, patient_ehr_id=patient.ehr_patient_id or patient.external_id,
            report_id=latest_report.id if latest_report else None,
            issued_at=latest_report.finalized_at or latest_report.approved_at if latest_report else None,
            variants=variants,
            drug_recommendations=latest_report.drug_recommendations if latest_report else None,
            report_summary=latest_report.summary if latest_report else None,
            clinical_content=clinical,
        )
