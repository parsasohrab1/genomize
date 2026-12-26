"""Processing pipeline execution service."""

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from barekat_genomics.core.config import get_settings
from barekat_genomics.core.review import (
    ML_REVIEW_THRESHOLD,
    REPORT_STATUS_PENDING_FINAL,
    REPORT_STATUS_PENDING_GENETIC,
    VARIANT_REVIEW_APPROVED,
    VARIANT_REVIEW_PENDING,
)
from barekat_genomics.models.pipeline import PipelineJob
from barekat_genomics.models.sample import SequencingSample
from barekat_genomics.models.variant import Variant, VariantAnnotation
from barekat_genomics.models.report import GenomicReport
from barekat_genomics.modules.registry import DEFAULT_MODULE
from barekat_genomics.pipeline.guards import InvalidInput, execution_record, failure_reason, validate_inputs
from barekat_genomics.pipeline.orchestrator import run_full_pipeline
from barekat_genomics.pipeline.priority import resolve_priority
from barekat_genomics.pipeline.runners import get_runner
from barekat_genomics.services import delivery


STAGE_PROGRESS = {
    "queued": 5,
    "quality_control": 20,
    "alignment": 40,
    "variant_calling": 65,
    "interpretation": 85,
    "done": 100,
}

MODULE_REPORT_TYPE = {
    "pharmacogenomics": "pharmacogenomic",
    "pgx_panel": "pharmacogenomic",
    "cgp": "cancer_genomics",
    "carrier_screening": "carrier_screening",
    "tumor_normal": "tumor_normal",
    "prs": "polygenic_risk",
}


def compute_job_progress(job: PipelineJob) -> int:
    if job.status == "completed":
        return 100
    if job.status == "failed":
        return STAGE_PROGRESS.get(job.stage, 10)
    return STAGE_PROGRESS.get(job.stage, 5)


class PipelineService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def start_pipeline(
        self,
        sample_id: uuid.UUID,
        async_mode: bool = True,
        *,
        priority: str | None = None,
        backend: str | None = None,
        module: str | None = None,
        paired_sample_id: uuid.UUID | None = None,
    ) -> PipelineJob:
        sample = self.db.query(SequencingSample).filter(SequencingSample.id == sample_id).first()
        if not sample:
            raise ValueError(f"Sample not found: {sample_id}")

        module_id = module or DEFAULT_MODULE
        paired = self.db.get(SequencingSample, paired_sample_id) if paired_sample_id else None
        if paired_sample_id and paired is None:
            raise ValueError(f"Paired sample not found: {paired_sample_id}")
        validate_inputs(sample, module_id, paired)

        settings = get_settings()
        job_priority = resolve_priority(priority or sample.priority)
        job_backend = backend or settings.pipeline_backend

        job = PipelineJob(
            sample_id=sample_id,
            paired_sample_id=paired_sample_id,
            module=module_id,
            qc_metrics={"requested_mode": settings.pipeline_mode},
            stage="queued",
            status="pending",
            priority=job_priority,
            backend=job_backend,
        )
        if async_mode and job_backend == "celery":
            delivery.prepare(job)
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)

        if async_mode and job_backend == "celery":
            delivery.publish(self.db, job)
            self.db.refresh(job)
        elif async_mode:
            job.external_job_id = get_runner(job_backend).submit(job, sample)
            self.db.commit()
        else:
            self._execute_pipeline(job, sample)

        return job

    def _execute_pipeline(self, job: PipelineJob, sample: SequencingSample, *, token: str | None = None) -> None:
        from barekat_genomics.core.observability.metrics import (
            record_pipeline_error,
            record_qc_result,
            track_pipeline,
        )
        from barekat_genomics.core.observability.sentry_setup import capture_exception
        import structlog

        log = structlog.get_logger(__name__)

        if not job.results_scoped:
            raise ValueError("Create a new job for pre-009 samples")

        if job.recover_at is not None and not token:
            raise delivery.LostDelivery()
        job_id = job.id

        def check_owner():
            delivery.guard(self.db, job_id, token)

        def on_stage(stage: str) -> None:
            check_owner()
            job.stage = stage
            job.status = "running"
            self.db.commit()
            self.db.refresh(job)

        with track_pipeline(job.priority, job.backend) as outcome:
            check_owner()
            if job.status == "completed":
                return
            job.status = "running"
            job.error_message = None
            job.completed_at = None
            job.stage = "quality_control"
            job.started_at = datetime.now(timezone.utc)
            self.db.commit()

            def reject(reason: str, *, paired: bool = False) -> None:
                check_owner()
                job.recover_at = None
                record_pipeline_error(job.stage, error_type=reason)
                job.status = "failed"
                job.error_message = ("paired_" if paired else "") + reason
                job.completed_at = datetime.now(timezone.utc)
                self.db.commit()
                outcome["status"] = "failed"

            try:
                requested = (job.qc_metrics or {}).get("requested_mode")
                settings = get_settings()
                if requested != settings.pipeline_mode or (
                    settings.app_env == "production" and requested != "production"
                ):
                    reject("execution_mode_mismatch")
                    return
                if job.sample_id != sample.id:
                    reject("sample_mismatch")
                    return
                normal_sample = self.db.get(SequencingSample, job.paired_sample_id) if job.paired_sample_id else None
                if job.paired_sample_id and normal_sample is None:
                    reject("missing_paired_sample")
                    return
                validate_inputs(sample, job.module, normal_sample)
                execution = execution_record(sample)
                job.qc_metrics = {"requested_mode": requested, "execution": execution}
                normal_interpretations = None
                if normal_sample is not None:
                    normal_result = run_full_pipeline(
                        normal_sample.storage_path,
                        normal_sample.file_type,
                        normal_sample.genome_build,
                        sample_label=normal_sample.sample_id,
                        module_id="pharmacogenomics",
                        assay_type=normal_sample.assay_type or "panel",
                    )
                    if token and getattr(normal_result, "retryable", False):
                        raise ConnectionError("paired_transport_error")
                    reason = failure_reason(normal_result)
                    job.qc_metrics = {**job.qc_metrics, "paired_passed": reason is None}
                    if reason:
                        reject(reason, paired=True)
                        return
                    normal_interpretations = normal_result.interpretations

                result = run_full_pipeline(
                    sample.storage_path,
                    sample.file_type,
                    sample.genome_build,
                    sample_label=sample.sample_id,
                    module_id=job.module,
                    assay_type=getattr(sample, "assay_type", None) or "panel",
                    normal_interpretations=normal_interpretations,
                    on_stage=on_stage,
                )
                if token and getattr(result, "retryable", False):
                    raise ConnectionError("pipeline_transport_error")
                reason = failure_reason(result)
            except InvalidInput:
                reject("invalid_input")
                return
            except Exception as exc:
                if token:
                    raise
                log.exception("pipeline_execution_failed", job_id=str(job.id))
                capture_exception(exc, job_id=str(job.id), sample_id=str(sample.id))
                record_pipeline_error(job.stage, error_type=type(exc).__name__)
                job.status = "failed"
                job.error_message = str(exc)
                job.completed_at = datetime.now(timezone.utc)
                self.db.commit()
                outcome["status"] = "failed"
                raise

            qc = getattr(result, "qc_metrics", None)
            passed = getattr(qc, "passed", None) is True
            job.qc_metrics = {
                **job.qc_metrics,
                **{name: getattr(qc, name, None) for name in (
                    "total_reads", "mean_quality", "gc_content", "duplication_rate",
                    "mean_depth", "coverage_pct_10x", "coverage_pct_20x", "warnings",
                )},
                "passed": passed,
            }
            record_qc_result(passed)
            if reason:
                reject(reason)
                return

            try:
                check_owner()
                needs_genetic_review = False
                for called, interp in result.interpretations:
                    requires_review = interp.ml_score > ML_REVIEW_THRESHOLD
                    if requires_review:
                        needs_genetic_review = True

                    variant = Variant(
                        pipeline_job_id=job.id,
                        sample_id=sample.id,
                        chromosome=called.chromosome,
                        position=called.position,
                        ref_allele=called.ref_allele,
                        alt_allele=called.alt_allele,
                        variant_type=called.variant_type,
                        quality_score=called.quality_score,
                        depth=called.depth,
                        rs_id=called.rs_id,
                    )
                    self.db.add(variant)
                    self.db.flush()

                    annotation = VariantAnnotation(
                        variant_id=variant.id,
                        gene=interp.gene,
                        consequence=interp.consequence,
                        clinical_significance=interp.clinical_significance,
                        pharmacogenomic_effect=interp.pharmacogenomic_effect,
                        priority_score=interp.priority_score,
                        ml_score=interp.ml_score,
                        ml_confidence=interp.ml_confidence,
                        interpretation=interp.interpretation,
                        requires_genetic_review=requires_review,
                        review_status=VARIANT_REVIEW_PENDING if requires_review else VARIANT_REVIEW_APPROVED,
                    )
                    self.db.add(annotation)

                job.stage = "interpretation"

                report_status = (
                    REPORT_STATUS_PENDING_GENETIC if needs_genetic_review else REPORT_STATUS_PENDING_FINAL
                )
                report = GenomicReport(
                    patient_id=sample.patient_id,
                    pipeline_job_id=job.id,
                    report_type=MODULE_REPORT_TYPE.get(job.module, "pharmacogenomic"),
                    status=report_status,
                    summary=result.report_summary,
                    drug_recommendations=result.drug_recommendations,
                    clinical_content=result.clinical_content,
                    variant_summary={
                        "execution": execution,
                        "total_variants": len(result.variants),
                        "high_priority": sum(
                            1 for _, i in result.interpretations if i.ml_score > ML_REVIEW_THRESHOLD
                        ),
                        "pending_genetic_review": sum(
                            1 for _, i in result.interpretations if i.ml_score > ML_REVIEW_THRESHOLD
                        ),
                        "module": job.module,
                        "module_actionable": (result.module_analysis or {}).get("actionable_count", 0),
                    },
                )
                self.db.add(report)

                sample.status = "processed"
                job.recover_at = None
                job.status = "completed"
                job.stage = "done"
                job.completed_at = datetime.now(timezone.utc)
                self.db.commit()
            except Exception:
                self.db.rollback()
                if token:
                    raise
                job.status = "failed"
                job.error_message = "Result transaction failed"
                job.completed_at = datetime.now(timezone.utc)
                self.db.commit()
                outcome["status"] = "failed"
                raise
            outcome["status"] = "completed"
            outcome["variant_count"] = len(result.variants)

    def get_job(self, job_id: uuid.UUID) -> PipelineJob | None:
        return self.db.query(PipelineJob).filter(PipelineJob.id == job_id).first()
