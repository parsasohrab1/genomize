"""Request-local SQL filtering for authenticated clinical routes."""

from fastapi import Depends, HTTPException
from sqlalchemy import event, select
from sqlalchemy.orm import Session, with_loader_criteria

from barekat_genomics.api.deps import CurrentUser, get_current_user
from barekat_genomics.core.database import get_db
from barekat_genomics.core.rbac import is_physician_role, is_privileged_role
from barekat_genomics.models.audit import AuditLog
from barekat_genomics.models.cohort import Cohort, CohortMember
from barekat_genomics.models.patient import Patient
from barekat_genomics.models.pipeline import PipelineJob
from barekat_genomics.models.report import GenomicReport
from barekat_genomics.models.sample import SequencingSample
from barekat_genomics.models.variant import Variant, VariantAnnotation


def clinical_scope(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    org = user.organization_id
    if org is None or not (is_privileged_role(user.role) or is_physician_role(user.role)):
        raise HTTPException(status_code=403, detail="Active organization required")

    # Use Core subqueries to avoid recursively applying ORM criteria to themselves.
    patients = Patient.__table__.alias()
    samples = SequencingSample.__table__.alias()
    variants = Variant.__table__.alias()
    cohorts = Cohort.__table__.alias()
    patient_ids = select(patients.c.id).where(patients.c.organization_id == org)
    if is_physician_role(user.role):
        patient_ids = patient_ids.where(patients.c.assigned_clinician_id == user.id)
    sample_ids = select(samples.c.id).where(samples.c.patient_id.in_(patient_ids))
    report_filter = GenomicReport.patient_id.in_(patient_ids)
    variant_filter = Variant.sample_id.in_(sample_ids)
    variant_ids = select(variants.c.id).where(variants.c.sample_id.in_(sample_ids))
    if is_physician_role(user.role):
        reports = GenomicReport.__table__.alias()
        finalized_jobs = select(reports.c.pipeline_job_id).where(
            reports.c.patient_id.in_(patient_ids), reports.c.status == "completed"
        )
        report_filter &= GenomicReport.status == "completed"
        variant_filter &= Variant.pipeline_job_id.in_(finalized_jobs)
        variant_ids = variant_ids.where(variants.c.pipeline_job_id.in_(finalized_jobs))
    annotation_filter = VariantAnnotation.variant_id.in_(variant_ids)
    if is_physician_role(user.role):
        annotation_filter &= (
            VariantAnnotation.requires_genetic_review.is_(False)
            | (VariantAnnotation.review_status == "approved")
        )
    cohort_ids = select(cohorts.c.id).where(cohorts.c.organization_id == org)
    rules = (
        (Patient, Patient.id.in_(patient_ids)),
        (SequencingSample, SequencingSample.patient_id.in_(patient_ids)),
        (PipelineJob, PipelineJob.sample_id.in_(sample_ids)),
        (GenomicReport, report_filter),
        (Variant, variant_filter),
        (VariantAnnotation, annotation_filter),
        (Cohort, Cohort.organization_id == org),
        (CohortMember, CohortMember.cohort_id.in_(cohort_ids) & CohortMember.sample_id.in_(sample_ids)),
        (AuditLog, AuditLog.organization_id == org),
    )
    options = [with_loader_criteria(model, predicate, include_aliases=True, propagate_to_loaders=False)
               for model, predicate in rules]

    def apply_scope(state):
        if state.is_orm_statement and (state.is_select or state.is_update or state.is_delete):
            state.statement = state.statement.options(*options)

    db.info["organization_id"] = org
    event.listen(db, "do_orm_execute", apply_scope)
    try:
        yield
    finally:
        event.remove(db, "do_orm_execute", apply_scope)
        db.info.pop("organization_id", None)
