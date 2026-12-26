"""Input, execution-mode and result checks shared by submission and workers."""

import json
from collections import Counter
import sys
from pathlib import Path

from barekat_genomics import __version__
from barekat_genomics.core.config import get_settings
from barekat_genomics.modules.registry import get_module
from barekat_genomics.pipeline.assay_config import get_assay_profile, normalize_file_type
from barekat_genomics.pipeline.mode import REQUIRED_PRODUCTION_TOOLS
from barekat_genomics.pipeline.reference import get_reference_bundle, file_sha256


class InvalidInput(ValueError):
    """The submitted inputs do not satisfy the selected module."""


def validate_inputs(sample, module_id, paired):
    try:
        module = get_module(module_id)
        for row in (sample, paired):
            if row is None:
                continue
            if not all((value or "").strip() for value in (
                row.file_type, row.genome_build, row.storage_path, row.sample_id
            )):
                raise InvalidInput("Incomplete sample metadata")
            normalize_file_type(row.file_type)
            get_assay_profile(row.assay_type)
    except ValueError as exc:
        raise InvalidInput(str(exc)) from exc

    if module.requires_paired_sample and paired is None:
        raise InvalidInput("This module requires paired_sample_id")
    if paired is not None:
        if not module.requires_paired_sample:
            raise InvalidInput("This module does not accept a paired sample")
        if sample.id == paired.id or sample.storage_path.strip() == paired.storage_path.strip():
            raise InvalidInput("The paired input must be a distinct sample")
        if sample.patient_id != paired.patient_id:
            raise InvalidInput("Samples must belong to the same patient")
        if sample.genome_build != paired.genome_build:
            raise InvalidInput("Samples must use the same genome build")


def failure_reason(result):
    if getattr(getattr(result, "qc_metrics", None), "passed", None) is not True:
        return "qc_failed"
    if getattr(result, "success", None) is not True or getattr(result, "error", None):
        return "pipeline_error"
    calls = getattr(result, "variants", None)
    pairs = getattr(result, "interpretations", None)
    if not isinstance(calls, list) or not isinstance(pairs, list):
        return "incomplete_result"
    if len(calls) != len(pairs) or any(
        not isinstance(pair, (list, tuple)) or len(pair) != 2 or pair[1] is None
        for pair in pairs
    ):
        return "incomplete_result"
    # Interpretation may reorder records by priority, but cannot omit or substitute them.
    def key(call):
        return call.chromosome, call.position, call.ref_allele, call.alt_allele

    try:
        if Counter(map(key, calls)) != Counter(key(pair[0]) for pair in pairs):
            return "incomplete_result"
    except (AttributeError, TypeError):
        return "incomplete_result"
    summary = getattr(result, "report_summary", None)
    if not isinstance(summary, str) or not summary.strip():
        return "incomplete_result"
    if not all(isinstance(getattr(result, name, None), dict)
               for name in ("clinical_content", "drug_recommendations", "module_analysis")):
        return "incomplete_result"
    if not result.clinical_content:
        return "incomplete_result"
    return None


def execution_record(sample):
    settings = get_settings()
    info = {
        "mode": settings.pipeline_mode,
        "app_version": __version__,
        "genome_build": sample.genome_build,
        "assay_type": sample.assay_type or "panel",
    }
    if settings.pipeline_mode == "production":
        info["configured_genome_version"] = settings.genome_version
        manifest = get_reference_bundle(sample.genome_build).manifest_path
        info["reference_manifest_sha256"] = file_sha256(manifest, full=True) if manifest.is_file() else None
        packages = {name.lower(): None for name in REQUIRED_PRODUCTION_TOOLS}
        packages["gatk4"] = packages.pop("gatk")
        for path in (Path(sys.prefix) / "conda-meta").glob("*.json"):
            try:
                entry = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(entry, dict) and entry.get("name") in packages:
                packages[entry["name"]] = entry.get("version")
        info["conda_packages"] = packages
    return info
