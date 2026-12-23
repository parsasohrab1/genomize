#!/usr/bin/env python3
"""Evaluate locally retained, pinned public reference excerpts.

The inputs are public reference resources, not patient-level data. The output is
analytical concordance only; it is not diagnostic or prescribing performance.
"""
from __future__ import annotations

import hashlib
import json
import platform
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from barekat_genomics.knowledge.public_refs import (
    assess_rare,
    clingen_version,
    clinpgx_created,
    clinvar_class,
    iter_clinvar_expert,
    load_allele_catalog,
    load_civic,
    load_clingen,
    load_clinpgx_annotations,
    load_hpo_terms,
)
from barekat_genomics.modules.reference_evaluation import (
    evaluate_oncology,
    evaluate_pharmacogenomics,
    evaluate_rare_disease,
)

ROOT = Path(__file__).resolve().parents[1]
EXCERPTS = ROOT / "data" / "reference" / "excerpts"
ALLELES = EXCERPTS / "alleles"
INPUTS = {
    "clinvar": EXCERPTS / "clinvar_expert_grch38.tsv",
    "clingen": EXCERPTS / "clingen_gene_validity.csv",
    "hpo": EXCERPTS / "hpo_phenotype_to_genes.excerpt.txt",
    "civic": EXCERPTS / "01-Dec-2026-ClinicalEvidenceSummaries.tsv",
    "clinpgx": EXCERPTS / "clinpgx_clinical_annotations.zip",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def source_record(source_id: str, source_name: str, path: Path, release: str, scope: str) -> dict:
    return {
        "id": source_id,
        "source": source_name,
        "release": release,
        "file": path.relative_to(ROOT).as_posix(),
        "bytes": path.stat().st_size,
        "sha256": sha256(path),
        "status": "local_excerpt_verified",
        "scope": scope,
    }


def main() -> int:
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        status_lines = subprocess.check_output(["git", "status", "--porcelain"], cwd=ROOT, text=True).splitlines()
        generated_paths = {
            "data/reference/excerpts/manifest.json",
            "data/validation/public_reference_excerpt_run.json",
            "data/validation/rare_disease_reference_model.json",
            "docs/PUBLIC_REFERENCE_EXCERPT_RUN.md",
            "artifacts/research_models/rare_disease_reference_baseline.pkl",
        }
        dirty_paths = [line[3:].strip().replace("\\", "/") for line in status_lines if len(line) > 3]
        working_tree_dirty = any(path not in generated_paths for path in dirty_paths)
    except (OSError, subprocess.CalledProcessError):
        commit = None
        working_tree_dirty = None
    missing = [str(path) for path in INPUTS.values() if not path.is_file()]
    if not ALLELES.is_dir() or not list(ALLELES.glob("*_translation.json")):
        missing.append(str(ALLELES))
    if missing:
        raise SystemExit(f"Missing retained public reference assets: {missing}")

    clingen = load_clingen(INPUTS["clingen"])
    hpo_by_gene, _ = load_hpo_terms(INPUTS["hpo"])
    clinvar_rows = list(iter_clinvar_expert(INPUTS["clinvar"]))
    civic = load_civic(INPUTS["civic"])
    annotations = load_clinpgx_annotations(INPUTS["clinpgx"])
    catalog = load_allele_catalog(ALLELES)

    rare = evaluate_rare_disease(clinvar_rows, clingen, hpo_by_gene)
    oncology = evaluate_oncology(civic)
    pgx = evaluate_pharmacogenomics(annotations, catalog)
    rare["scope"] = "400-row GRCh38 ClinVar expert-panel/practice-guideline excerpt; not a full release"
    rare["example"] = None
    for row in clinvar_rows:
        if clinvar_class(row.get("ClinicalSignificance") or "") == "pathogenic":
            rare["example"] = assess_rare(row["GeneSymbol"], clingen, hpo_by_gene).__dict__
            break
    oncology["scope"] = "Retained 01-Dec-2026 CIViC evidence-summary file"
    pgx["scope"] = "Retained ClinPGx clinical-annotation archive and PharmCAT-packaged allele definitions"

    records = [
        source_record("clinvar", "NCBI ClinVar", INPUTS["clinvar"], "variant_summary_2026-12; 400-row curated excerpt", "GRCh38; expert panel or practice guideline; pathogenic/benign assertions"),
        source_record("clingen", "ClinGen", INPUTS["clingen"], clingen_version(INPUTS["clingen"]) or "release not parsed", "Retained gene-validity export"),
        source_record("hpo", "Human Phenotype Ontology", INPUTS["hpo"], "retained excerpt", "Selected HPO phenotype-to-gene associations; not the complete HPOA"),
        source_record("civic", "CIViC", INPUTS["civic"], "01-Dec-2026", "Retained clinical evidence summaries"),
        source_record("clinpgx", "ClinPGx", INPUTS["clinpgx"], clinpgx_created(INPUTS["clinpgx"]) or "release not parsed", "Retained clinical annotations archive"),
    ]
    allele_files = sorted(ALLELES.glob("*_translation.json"))
    allele_versions = sorted({
        item.get("version")
        for item in catalog.values()
        if item.get("version")
    })
    records.append({
        "id": "allele_catalog",
        "source": "ClinPGx allele definitions packaged by PharmCAT",
        "release": allele_versions,
        "directory": ALLELES.relative_to(ROOT).as_posix(),
        "files": [path.name for path in allele_files],
        "bytes": sum(path.stat().st_size for path in allele_files),
        "sha256_by_file": {path.name: sha256(path) for path in allele_files},
        "status": "local_excerpt_verified",
        "scope": "Versioned star-allele translation files retained in repository",
    })

    created_at = datetime.now(timezone.utc).isoformat()
    manifest = {
        "schema_version": "1.0",
        "created_at": created_at,
        "records": records,
    }
    manifest_path = EXCERPTS / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")

    evidence = {
        "created_at": created_at,
        "code_commit": commit,
        "working_tree_dirty": working_tree_dirty,
        "environment": {
            "type": "developer_workstation",
            "relevant_clinical_environment": False,
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "laboratory_owner_acceptance": {
            "status": "not_signed",
            "reason": "No partner laboratory or clinical-center owner participated in this run.",
        },
        "trl5_attained": False,
        "limitations": [
            "ClinVar input is a 400-record curated excerpt, not the complete variant summary.",
            "HPO input is a selected-gene excerpt, not the complete HPOA.",
            "No patient-level cohort, treatment outcome, laboratory workflow, or external clinical validation was used.",
            "No ML model was trained by this reference-concordance run.",
        ],
        "modules": [rare, oncology, pgx],
        "sources": records,
    }
    out = ROOT / "data" / "validation" / "public_reference_excerpt_run.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(evidence, indent=2, ensure_ascii=False), encoding="utf-8")

    lines = [
        "# Public reference excerpt run",
        "",
        "This run uses the locally retained public reference excerpts. It measures cross-source analytical concordance only; it is not diagnostic performance, prescribing accuracy, relevant-environment validation, or TRL 5.",
        "",
        "| Module | Metrics |",
        "|---|---|",
        f"| Rare disease | precision={rare['metrics']['precision']}, recall={rare['metrics']['recall']}, F1={rare['metrics']['f1']}, HPO coverage={rare['metrics']['hpo_term_coverage']} |",
        f"| Oncology | held-out profile coverage={oncology['metrics']['heldout_profile_coverage']}, direction agreement={oncology['metrics']['therapy_direction_agreement']} |",
        f"| Pharmacogenomics | allele resolution={pgx['metrics']['allele_resolution_rate']}, annotation citation={pgx['metrics']['annotation_citation_rate']} |",
        "",
        "Exact local source files, scopes, byte counts and SHA-256 hashes are in data/reference/excerpts/manifest.json.",
        "The machine-readable result is data/validation/public_reference_excerpt_run.json.",
        "",
        "No patient-level cohort or independent clinical outcomes were available. No model was trained in this run, and TRL 5 was not claimed.",
    ]
    (ROOT / "docs" / "PUBLIC_REFERENCE_EXCERPT_RUN.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"manifest": str(manifest_path), "evidence": str(out), "modules": [rare, oncology, pgx]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())