"""Tests for scale-out: priority queues, annotation cache, runners."""

from dataclasses import asdict

from barekat_genomics.pipeline.interpretation import VariantInterpretation, interpret_variants
from barekat_genomics.pipeline.priority import resolve_celery_queue, resolve_priority
from barekat_genomics.pipeline.variant_calling import CalledVariant
from barekat_genomics.services.annotation_cache_service import (
    AnnotationCacheService,
    build_cache_key,
)


class TestPriorityQueues:
    def test_urgent_resolves_to_urgent_queue(self):
        assert resolve_priority("urgent") == "urgent"
        assert resolve_celery_queue("urgent") == "urgent"

    def test_normal_resolves_to_default_queue(self):
        assert resolve_priority("normal") == "normal"
        assert resolve_priority(None) == "normal"
        assert resolve_celery_queue("normal") == "default"


class TestAnnotationCache:
    def test_cache_key_uses_rsid(self):
        v = CalledVariant("chr10", 1, "A", "G", "SNP", 90.0, 30.0, "rs4244285")
        key = build_cache_key(v, genome_build="GRCh38", model_version="v1")
        assert key == "ann:GRCh38:v1:rs4244285"

    def test_cache_key_without_rsid(self):
        v = CalledVariant("chr1", 100, "A", "G", "SNP", 90.0, 30.0, None)
        key = build_cache_key(v, genome_build="GRCh38", model_version="v1")
        assert "chr1:100:A:G" in key

    def test_interp_roundtrip(self):
        interp = VariantInterpretation(
            gene="CYP2C19",
            consequence="missense",
            clinical_significance="pathogenic",
            pharmacogenomic_effect="test",
            priority_score=0.8,
            ml_confidence=0.9,
            ml_score=0.85,
            interpretation="test interp",
            knowledge_sources=["pharmgkb"],
        )
        data = asdict(interp)
        restored = VariantInterpretation(**data)
        assert restored.gene == "CYP2C19"
        assert restored.ml_score == 0.85


class TestRunners:
    def test_get_celery_runner(self):
        from barekat_genomics.pipeline.runners import get_runner

        runner = get_runner("celery")
        assert runner.name == "celery"

    def test_worker_loads_pipeline_task(self):
        from barekat_genomics.tasks.celery_app import celery_app

        celery_app.loader.import_default_modules()
        assert "barekat_genomics.run_pipeline" in celery_app.tasks

    def test_unknown_runner_raises(self):
        from barekat_genomics.pipeline.runners import get_runner
        import pytest

        with pytest.raises(ValueError, match="Unknown"):
            get_runner("unknown")


    def test_kubernetes_template_uses_relocated_default(self, tmp_path, monkeypatch):
        from pathlib import Path

        from barekat_genomics.core.config import DEFAULT_KUBERNETES_JOB_TEMPLATE
        from barekat_genomics.pipeline.runners.kubernetes_runner import _resolve_template_path

        monkeypatch.chdir(tmp_path)
        default = Path(DEFAULT_KUBERNETES_JOB_TEMPLATE)
        default.parent.mkdir(parents=True)
        default.touch()
        assert _resolve_template_path("k8s/pipeline-job.yaml") == default
        assert _resolve_template_path(DEFAULT_KUBERNETES_JOB_TEMPLATE) == default
        assert _resolve_template_path("custom/job.yaml") == Path("custom/job.yaml")

        legacy = Path("k8s/pipeline-job.yaml")
        legacy.parent.mkdir()
        legacy.touch()
        assert _resolve_template_path(str(legacy)) == legacy


class TestInterpretationWithCacheDisabled:
    def test_interpret_variants_still_works(self):
        from barekat_genomics.pipeline.variant_calling import call_variants

        variants = call_variants("/fake/path.bam", "BAM")
        results = interpret_variants(variants[:2], genome_build="GRCh38")
        assert len(results) == 2
