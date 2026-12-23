#!/usr/bin/env python3
"""Train a research-only rare-disease baseline from real public reference excerpts.

Labels: high-confidence ClinVar expert-panel/practice-guideline assertions.
Features: variant structure plus independent ClinGen/HPO gene-level evidence.
Validation: stratified grouped folds by gene to prevent gene overlap leakage.
This is not a clinical diagnostic model and must not be used for patient care.
"""
from __future__ import annotations

import hashlib
import json
import math
import pickle
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedGroupKFold

from barekat_genomics.knowledge.public_refs import (
    clinvar_class,
    iter_clinvar_expert,
    load_clingen,
    load_hpo_terms,
)

ROOT = Path(__file__).resolve().parents[1]
EXCERPTS = ROOT / "data" / "reference" / "excerpts"
OUT_MODEL = ROOT / "artifacts" / "research_models" / "rare_disease_reference_baseline.pkl"
OUT_REPORT = ROOT / "data" / "validation" / "rare_disease_reference_model.json"
FEATURE_NAMES = [
    "is_snv", "is_deletion", "is_duplication", "is_insertion", "is_indel",
    "is_microsatellite", "ref_length", "alt_length", "length_delta",
    "chromosome_norm", "clingen_rank", "clingen_supported", "hpo_term_count_log",
]
CLINGEN_RANK = {
    "definitive": 5, "strong": 4, "moderate": 3, "limited": 2,
    "disputed": 1, "refuted": 0, "no known disease relationship": 0,
}


def _chromosome_value(value: str) -> float:
    text = (value or "").strip().upper().replace("CHR", "")
    if text == "X":
        return 23.0 / 25.0
    if text == "Y":
        return 24.0 / 25.0
    if text in {"M", "MT"}:
        return 1.0
    try:
        number = int(text)
        return min(max(number, 1), 22) / 25.0
    except ValueError:
        return 0.0


def _allele_length(row: dict, key: str, fallback: str) -> int:
    value = (row.get(key) or "").strip()
    if not value or value.lower() in {"na", "n/a", "-"}:
        value = (row.get(fallback) or "").strip()
    if not value or value.lower() in {"na", "n/a", "-"}:
        return 0
    return min(len(value), 50)


def build_dataset():
    clingen = load_clingen(EXCERPTS / "clingen_gene_validity.csv")
    hpo_by_gene, _ = load_hpo_terms(EXCERPTS / "hpo_phenotype_to_genes.excerpt.txt")
    rows = list(iter_clinvar_expert(EXCERPTS / "clinvar_expert_grch38.tsv"))
    X, y, groups = [], [], []
    for row in rows:
        label = clinvar_class(row.get("ClinicalSignificance") or "")
        if label is None:
            continue
        gene = (row.get("GeneSymbol") or "").strip()
        classification = (clingen.get(gene) or "").lower()
        rank = CLINGEN_RANK.get(classification, 0)
        ref_len = _allele_length(row, "ReferenceAlleleVCF", "ReferenceAllele")
        alt_len = _allele_length(row, "AlternateAlleleVCF", "AlternateAllele")
        variant_type = (row.get("Type") or "").lower()
        hpo_count = len(hpo_by_gene.get(gene, ()))
        features = [
            float("single nucleotide" in variant_type),
            float("deletion" in variant_type),
            float("duplication" in variant_type),
            float("insertion" in variant_type),
            float("indel" in variant_type),
            float("microsatellite" in variant_type),
            ref_len / 50.0,
            alt_len / 50.0,
            min(abs(ref_len - alt_len) / 50.0, 1.0),
            _chromosome_value(row.get("Chromosome") or ""),
            rank / 5.0,
            float(rank >= 3),
            math.log1p(hpo_count) / math.log1p(100.0),
        ]
        X.append(features)
        y.append(1 if label == "pathogenic" else 0)
        groups.append(gene)
    if len(set(y)) != 2:
        raise ValueError("Both pathogenic and benign labels are required.")
    if len(set(groups)) < 5:
        raise ValueError("At least five distinct genes are required for grouped validation.")
    return np.asarray(X, dtype=np.float32), np.asarray(y, dtype=np.int32), np.asarray(groups), rows


def build_model():
    return RandomForestClassifier(
        n_estimators=300,
        max_depth=6,
        min_samples_leaf=2,
        class_weight="balanced_subsample",
        random_state=42,
        n_jobs=2,
    )


def main() -> int:
    try:
        code_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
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
        code_commit = None
        working_tree_dirty = None
    X, y, groups, _rows = build_dataset()
    splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=42)
    probabilities = np.full(len(y), np.nan, dtype=float)
    fold_details = []
    for fold, (train_idx, test_idx) in enumerate(splitter.split(X, y, groups), start=1):
        if len(set(y[train_idx])) < 2 or len(set(y[test_idx])) < 2:
            raise ValueError(f"Fold {fold} does not contain both classes; grouped validation is not reliable.")
        model = build_model()
        model.fit(X[train_idx], y[train_idx])
        probabilities[test_idx] = model.predict_proba(X[test_idx])[:, 1]
        fold_details.append({
            "fold": fold,
            "train_samples": len(train_idx),
            "test_samples": len(test_idx),
            "train_genes": len(set(groups[train_idx])),
            "test_genes": len(set(groups[test_idx])),
            "gene_overlap": len(set(groups[train_idx]) & set(groups[test_idx])),
        })
    if np.isnan(probabilities).any():
        raise ValueError("Some samples did not receive an out-of-fold prediction.")
    predictions = (probabilities >= 0.5).astype(int)
    metrics = {
        "samples": len(y),
        "genes": len(set(groups)),
        "pathogenic": int((y == 1).sum()),
        "benign": int((y == 0).sum()),
        "precision": round(float(precision_score(y, predictions, zero_division=0)), 4),
        "recall": round(float(recall_score(y, predictions, zero_division=0)), 4),
        "f1": round(float(f1_score(y, predictions, zero_division=0)), 4),
        "accuracy": round(float(accuracy_score(y, predictions)), 4),
        "balanced_accuracy": round(float(balanced_accuracy_score(y, predictions)), 4),
        "roc_auc": round(float(roc_auc_score(y, probabilities)), 4),
    }
    final_model = build_model()
    final_model.fit(X, y)
    OUT_MODEL.parent.mkdir(parents=True, exist_ok=True)
    with OUT_MODEL.open("wb") as handle:
        pickle.dump(final_model, handle)
    model_hash = hashlib.sha256(OUT_MODEL.read_bytes()).hexdigest()
    report = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "code_commit": code_commit,
        "working_tree_dirty": working_tree_dirty,
        "model_type": "research_only_random_forest",
        "target": "ClinVar pathogenic vs benign classification",
        "label_source": "ClinVar expert-panel/practice-guideline GRCh38 excerpt",
        "feature_sources": ["ClinVar variant structure", "ClinGen gene validity", "HPO gene-phenotype associations"],
        "features": FEATURE_NAMES,
        "validation": "5-fold StratifiedGroupKFold; group=GeneSymbol; out-of-fold predictions",
        "folds": fold_details,
        "metrics": metrics,
        "model_artifact": OUT_MODEL.relative_to(ROOT).as_posix(),
        "model_sha256": model_hash,
        "limitations": [
            "The ClinVar excerpt is a 400-record curated subset, not the full release.",
            "Only 53 genes are represented and class imbalance is substantial.",
            "No patient-level cohort, sequencing QC variation, treatment outcome, or external clinical validation was used.",
            "This model is not a clinical diagnostic classifier and is not promoted into the product runtime.",
        ],
        "trl5_attained": False,
    }
    OUT_REPORT.parent.mkdir(parents=True, exist_ok=True)
    OUT_REPORT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"report": str(OUT_REPORT), "model": str(OUT_MODEL), "metrics": metrics, "folds": fold_details}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())