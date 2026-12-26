"""Versioned server authentication for finalized report data."""

import hmac
from datetime import timezone

from barekat_genomics.models.report import GenomicReport
from barekat_genomics.services.pdf_service import compute_report_signature


class UnresolvedReportError(ValueError):
    """Report cannot be reconstructed or authenticated."""


def utc_text(value):
    if value.tzinfo is None:  # SQLite stores UTC datetimes without offsets.
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def approval_mac(report: GenomicReport) -> str:
    unsigned = dict(report.clinical_content)
    unsigned.pop("digital_signature", None)
    payload = {
        "format": 1,
        "patient": str(report.patient_id),
        "job": str(report.pipeline_job_id),
        "type": report.report_type,
        "revision": report.revision,
        "previous": str(report.previous_report_id),
        "reason": report.revision_reason,
        "revised_by": str(report.revised_by),
        "approved_at": utc_text(report.approved_at),
        "created_at": utc_text(report.created_at),
        "finalized_at": utc_text(report.finalized_at),
        "summary": report.summary,
        "drugs": report.drug_recommendations,
        "variant_summary": report.variant_summary,
        "notes": report.clinician_notes,
        "clinical": unsigned,
        "snapshot": report.approval_snapshot,
    }
    return compute_report_signature(str(report.id), payload, str(report.approved_by))


def verify_snapshot(report: GenomicReport) -> None:
    if report.approval_snapshot is None:
        return  # Pre-010 rows have no authenticated export snapshot.
    sig = (report.clinical_content or {}).get("digital_signature")
    if not (
        report.status == "completed" and report.approved_by and report.approved_at
        and report.finalized_at and report.created_at and isinstance(sig, dict)
        and sig.get("approver_id") == str(report.approved_by)
        and sig.get("signed_at") == utc_text(report.approved_at)
        and isinstance(sig.get("signature"), str) and sig["signature"].isascii()
        and hmac.compare_digest(sig["signature"], approval_mac(report))
    ):
        raise UnresolvedReportError("Report integrity check failed")
