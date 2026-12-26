"""Genomic report endpoints."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from barekat_genomics.api.deps import (
    CurrentUser,
    assert_patient_access,
    get_current_user,
    require_permission,
)
from barekat_genomics.core.audit import client_ip, log_audit_event
from barekat_genomics.core.database import get_db
from barekat_genomics.core.rbac import Permission, Role, has_permission, is_physician_role
from barekat_genomics.models.patient import Patient
from barekat_genomics.models.report import GenomicReport
from barekat_genomics.models.variant import Variant
from barekat_genomics.schemas import (
    PendingVariantItem,
    ReportApproveRequest,
    ReportRevisionRequest,
    ReportResponse,
    ReviewQueueItem,
    VariantResponse,
    VariantReviewRequest,
    VariantWithAnnotation,
)
from barekat_genomics.services.patient_service import PatientService
from barekat_genomics.services.report_service import ReportService, UnresolvedReportError
from barekat_genomics.services.review_service import ReviewService

from barekat_genomics.services.report_snapshot import verify_snapshot


def _response(report: GenomicReport) -> ReportResponse:
    try:
        verify_snapshot(report)
    except UnresolvedReportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return ReportResponse.model_validate(report)


router = APIRouter(prefix="/reports")


def _can_read_reports(user: CurrentUser) -> bool:
    return has_permission(user.role, Permission.REPORTS_READ) or has_permission(
        user.role, Permission.REPORTS_READ_OWN
    )


@router.get("/", response_model=list[ReportResponse])
def list_reports(
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> list[ReportResponse]:
    if not _can_read_reports(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access not allowed")
    service = ReportService(db)
    reports = service.list_for_user(user.id, user.role, skip=skip, limit=limit)
    return [_response(r) for r in reports]


@router.get("/patient/{patient_id}", response_model=list[ReportResponse])
def list_patient_reports(
    patient_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> list[ReportResponse]:
    if not _can_read_reports(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access not allowed")
    patient = PatientService(db).get_by_id(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    assert_patient_access(user, patient)
    service = ReportService(db)
    reports = service.list_by_patient(patient_id, role=user.role)
    return [_response(r) for r in reports]


@router.get("/review-queue", response_model=list[ReviewQueueItem])
def list_review_queue(
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permission(Permission.VARIANTS_INTERPRET)),
) -> list[ReviewQueueItem]:
    review = ReviewService(db)
    reports = review.list_review_queue(skip=skip, limit=limit)
    items = []
    for report in reports:
        item = ReviewQueueItem.model_validate(report)
        item.pending_variant_count = review.pending_variant_count(report.id)
        items.append(item)
    return items


@router.get("/{report_id}/pending-variants", response_model=list[PendingVariantItem])
def list_pending_variants(
    report_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permission(Permission.VARIANTS_INTERPRET)),
) -> list[PendingVariantItem]:
    review = ReviewService(db)
    report = ReportService(db).get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    rows = review.get_pending_variants(report_id)
    return [
        PendingVariantItem(
            annotation_id=ann.id,
            variant=VariantResponse.model_validate(variant),
            gene=ann.gene,
            ml_score=ann.ml_score,
            ml_confidence=ann.ml_confidence,
            clinical_significance=ann.clinical_significance,
            interpretation=ann.interpretation,
            review_status=ann.review_status,
            pharmacogenomic_effect=ann.pharmacogenomic_effect,
        )
        for variant, ann in rows
    ]


@router.post("/{report_id}/variants/{annotation_id}/review", response_model=PendingVariantItem)
def review_variant(
    report_id: uuid.UUID,
    annotation_id: uuid.UUID,
    body: VariantReviewRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permission(Permission.VARIANTS_INTERPRET)),
) -> PendingVariantItem:
    review = ReviewService(db)
    ann = review.review_variant(report_id, annotation_id, user.id, body.action, body.notes)
    if not ann:
        raise HTTPException(status_code=400, detail="The variant cannot be reviewed")
    variant = db.query(Variant).filter(Variant.id == ann.variant_id).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Variant not found")
    log_audit_event(
        db,
        user_id=str(user.id),
        action="review_variant",
        resource_type="variant_annotation",
        resource_id=str(annotation_id),
        details=f"report_id={report_id};action={body.action}",
        ip_address=client_ip(request),
    )
    return PendingVariantItem(
        annotation_id=ann.id,
        variant=VariantResponse.model_validate(variant),
        gene=ann.gene,
        ml_score=ann.ml_score,
        ml_confidence=ann.ml_confidence,
        clinical_significance=ann.clinical_significance,
        interpretation=ann.interpretation,
        review_status=ann.review_status,
        pharmacogenomic_effect=ann.pharmacogenomic_effect,
    )


@router.get("/patient/{patient_id}/variants", response_model=list[VariantWithAnnotation])
def get_patient_variants(
    patient_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> list[VariantWithAnnotation]:
    from barekat_genomics.core.rbac import has_permission as hp

    if not (hp(user.role, Permission.VARIANTS_READ) or hp(user.role, Permission.VARIANTS_READ_OWN)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access not allowed")
    patient = PatientService(db).get_by_id(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    assert_patient_access(user, patient)
    service = ReportService(db)
    return service.get_patient_variants(patient_id, role=user.role)


@router.post("/{report_id}/revisions", response_model=ReportResponse, status_code=201)
def revise_report(
    report_id: uuid.UUID,
    body: ReportRevisionRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permission(Permission.REPORTS_APPROVE)),
) -> ReportResponse:
    service = ReportService(db)
    parent = service.get_report(report_id)
    if not parent:
        raise HTTPException(status_code=404, detail="Report not found")
    assert_patient_access(user, db.get(Patient, parent.patient_id))
    try:
        child = service.start_revision(report_id, user.id, body.reason, body.summary)
    except UnresolvedReportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not child:
        raise HTTPException(status_code=409, detail="Report is not eligible for revision")
    log_audit_event(
        db, user_id=str(user.id), action="revise_report", resource_type="report",
        resource_id=str(child.id), details=f"previous_report_id={report_id}",
        ip_address=client_ip(request),
    )
    return _response(child)


@router.post("/{report_id}/approve", response_model=ReportResponse)
def approve_report(
    report_id: uuid.UUID,
    body: ReportApproveRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(require_permission(Permission.REPORTS_APPROVE)),
) -> ReportResponse:
    service = ReportService(db)
    original = service.get_report(report_id)
    if not original:
        raise HTTPException(status_code=404, detail="Report not found")
    assert_patient_access(user, db.get(Patient, original.patient_id))
    try:
        report = service.approve_report(report_id, user.id, body.clinician_notes)
    except UnresolvedReportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if not report:
        raise HTTPException(status_code=404, detail="Report not found or cannot be approved")
    log_audit_event(
        db,
        user_id=str(user.id),
        action="approve_report",
        resource_type="report",
        resource_id=str(report.id),
        ip_address=client_ip(request),
    )
    return ReportResponse.model_validate(report)


@router.get("/{report_id}/pdf")
def download_report_pdf(
    report_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> Response:
    if not _can_read_reports(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access not allowed")
    service = ReportService(db)
    report = service.get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    patient = db.query(Patient).filter(Patient.id == report.patient_id).first()
    if patient:
        assert_patient_access(user, patient)
    if is_physician_role(user.role) and not ReviewService(db).clinician_may_view_report(report):
        raise HTTPException(status_code=403, detail="The report has not been approved yet")
    try:
        pdf_bytes = service.generate_pdf(report_id)
    except UnresolvedReportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RuntimeError as e:
        raise HTTPException(status_code=500, detail=str(e))
    log_audit_event(
        db,
        user_id=str(user.id),
        action="download_report_pdf",
        resource_type="report",
        resource_id=str(report_id),
        ip_address=client_ip(request),
    )
    filename = f"clinical-report-{str(report_id)[:8]}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{report_id}", response_model=ReportResponse)
def get_report(
    report_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
) -> ReportResponse:
    if not _can_read_reports(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access not allowed")
    service = ReportService(db)
    report = service.get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    patient = db.query(Patient).filter(Patient.id == report.patient_id).first()
    if patient:
        assert_patient_access(user, patient)
    if is_physician_role(user.role) and not ReviewService(db).clinician_may_view_report(report):
        raise HTTPException(status_code=403, detail="The report has not been approved yet")
    try:
        service.get_clinical_content(report)
    except UnresolvedReportError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    log_audit_event(
        db,
        user_id=str(user.id),
        action="view_report",
        resource_type="report",
        resource_id=str(report_id),
        ip_address=client_ip(request),
    )
    return ReportResponse.model_validate(report)
