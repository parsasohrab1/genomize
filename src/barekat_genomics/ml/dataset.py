"""Build a labeled dataset from ClinVar + PharmGKB."""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from barekat_genomics.knowledge.loaders import (
    CLINVAR_SIG_MAP,
    load_clinvar_tsv,
    load_gnomad_tsv,
    load_pharmgkb_tsv,
)
from barekat_genomics.knowledge.models import VariantKnowledge
from barekat_genomics.ml.features import FEATURE_NAMES, extract_features
from barekat_genomics.pipeline.variant_calling import CalledVariant

POSITIVE_SIGS = {"pathogenic", "likely_pathogenic"}
NEGATIVE_SIGS = {"benign", "likely_benign"}


def _label_from_clinvar(sig: str | None) -> int | None:
    if not sig:
        return None
    normalized = CLINVAR_SIG_MAP.get(sig.lower().replace(" ", "_"), sig.lower())
    if normalized in POSITIVE_SIGS:
        return 1
    if normalized in NEGATIVE_SIGS:
        return 0
    return None


def load_variant_scores(path: Path) -> dict[str, dict]:
    """CADD, SIFT, PolyPhen, PhyloP from the annotation file."""
    scores: dict[str, dict] = {}
    if not path.is_file():
        return scores
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        for row in reader:
            rsid = row.get("rsid") or row.get("RSID")
            if not rsid:
                continue
            rs = rsid if rsid.startswith("rs") else f"rs{rsid}"
            scores[rs] = {
                "cadd_phred": float(row["cadd"]) if row.get("cadd") else None,
                "sift_score": float(row["sift"]) if row.get("sift") else None,
                "polyphen_score": float(row["polyphen"]) if row.get("polyphen") else None,
                "phylop_score": float(row["phylop"]) if row.get("phylop") else None,
            }
    return scores


def build_labeled_dataset(knowledge_dir: Path) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """
    Rare-disease labels use high-confidence ClinVar pathogenic/benign assertions.
    PGx annotations may enrich features but never create pathogenicity labels.
    """
    d = knowledge_dir
    clinvar = load_clinvar_tsv(d / "clinvar.tsv")
    pharmgkb = load_pharmgkb_tsv(d / "pharmgkb.tsv")
    gnomad = load_gnomad_tsv(d / "gnomad.tsv")
    scores = load_variant_scores(d / "variant_scores.tsv")

    X_rows: list[list[float]] = []
    y_rows: list[int] = []
    ids: list[str] = []

    # Only ClinVar-reviewed variants define the rare-disease target. PGx evidence
    # is a feature source, never a substitute target for pathogenicity.
    all_rsids = set(clinvar.keys())
    for rsid in sorted(all_rsids):
        if rsid.startswith("chr"):
            continue

        cv = clinvar.get(rsid, VariantKnowledge())
        pg = pharmgkb.get(rsid, VariantKnowledge())
        gm = gnomad.get(rsid, VariantKnowledge())
        sc = scores.get(rsid, {})

        kb = VariantKnowledge().merge(cv).merge(pg).merge(gm)
        if sc.get("cadd_phred") is not None:
            kb.cadd_phred = sc["cadd_phred"]
        if sc.get("sift_score") is not None:
            kb.sift_score = sc["sift_score"]
        if sc.get("polyphen_score") is not None:
            kb.polyphen_score = sc["polyphen_score"]
        if sc.get("phylop_score") is not None:
            kb.phylop_score = sc["phylop_score"]

        label = _label_from_clinvar(cv.clinical_significance)
        if label is None:
            continue
        review_status = (cv.clinvar_review_status or "").lower()
        if "expert panel" not in review_status and "practice guideline" not in review_status:
            continue

        variant = CalledVariant(
            chromosome=kb.chromosome or "chr1",
            position=kb.position or 0,
            ref_allele=kb.ref_allele or "N",
            alt_allele=kb.alt_allele or "N",
            variant_type="SNP",
            quality_score=95.0,
            depth=40,
            rs_id=rsid,
            gene=kb.gene,
        )
        fv = extract_features(variant, kb.gene, kb)
        X_rows.append(fv.to_list())
        y_rows.append(label)
        ids.append(rsid)

    if not X_rows:
        raise ValueError(f"No labeled sample was found in {knowledge_dir}")

    return np.array(X_rows, dtype=np.float32), np.array(y_rows, dtype=np.int32), ids


def augment_dataset(
    X: np.ndarray,
    y: np.ndarray,
    *,
    noise: float = 0.03,
    copies: int = 20,
    seed: int = 42,
) -> tuple[np.ndarray, np.ndarray]:
    """Data augmentation with controlled noise for stable training."""
    rng = np.random.RandomState(seed)
    xs, ys = [X], [y]
    for _ in range(copies):
        noisy = X + rng.normal(0, noise, size=X.shape)
        noisy = np.clip(noisy, 0.0, 1.0)
        xs.append(noisy.astype(np.float32))
        ys.append(y.copy())
    return np.vstack(xs), np.concatenate(ys)


# Approximate PharmGKB evidence level for known SNPs in synthetic data
_PGX_LEVEL_HINTS: dict[str, float] = {
    "rs1801133": 0.7,
    "rs4244285": 1.0,
    "rs1799853": 0.9,
    "rs1142345": 1.0,
    "rs1800460": 1.0,
}

_ANON_RSID_ORDER: list[str] = [
    "rs1801133",
    "rs1800460",
    "rs4244285",
    "rs1799853",
    "rs1142345",
]


def load_anonymized_training(csv_path: Path) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """
    Mapping of explicitly synthetic/anonymized development data to model features.

    This helper is for fixture/engineering tests only; it is not a clinical training source.
    Each population row maps to approximate features from the PGx allele dose.
    """
    import pandas as pd

    df = pd.read_csv(csv_path)
    if "label" not in df.columns:
        raise ValueError(f"The label column is not in {csv_path}")

    rsid_cols = [rs for rs in _ANON_RSID_ORDER if rs in df.columns]
    if not rsid_cols:
        rsid_cols = [c for c in df.columns if str(c).startswith("rs")]
    X_rows: list[list[float]] = []
    y_rows: list[int] = []
    ids: list[str] = []

    for idx, row in df.iterrows():
        label = int(row["label"])
        dosages = {rs: int(row[rs]) for rs in rsid_cols}
        carrier = sum(1 for v in dosages.values() if v > 0)
        max_dose = max(dosages.values()) if dosages else 0
        strength = 0.0
        for rs, dose in dosages.items():
            if dose > 0:
                strength = max(strength, _PGX_LEVEL_HINTS.get(rs, 0.5) * (dose / 2.0))

        resp = float(row["Response_Probability"]) if "Response_Probability" in df.columns else 0.5
        values = [
            0.90,  # quality_norm
            min(0.3 + 0.2 * max_dose, 1.0),  # depth_norm
            1.0,  # is_snp
            1.0 if carrier else 0.0,  # is_pgx_gene
            1.0 if carrier else 0.0,  # has_rsid
            max(0.001, 0.2 - 0.05 * max_dose),  # gnomad_af proxy
            min(0.3 + 0.4 * resp, 1.0),  # cadd_norm proxy
            min(0.2 + 0.5 * strength, 1.0),  # sift_deleterious proxy
            min(0.2 + 0.5 * strength, 1.0),  # polyphen
            min(0.2 + 0.3 * carrier / max(len(rsid_cols), 1), 1.0),  # phylop
            float(strength),  # pharmgkb_strength
        ]
        assert len(values) == len(FEATURE_NAMES)
        X_rows.append(values)
        y_rows.append(label)
        ids.append(str(row["sample_hash"]) if "sample_hash" in df.columns else f"anon-{idx}")

    if not X_rows:
        raise ValueError(f"There are no rows in {csv_path}")
    return np.array(X_rows, dtype=np.float32), np.array(y_rows, dtype=np.int32), ids