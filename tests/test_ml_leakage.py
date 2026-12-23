"""Regression tests for ML label leakage and hold-out hygiene."""

from pathlib import Path

import numpy as np
import pytest

from barekat_genomics.knowledge.loaders import load_clinvar_tsv
from barekat_genomics.knowledge.models import VariantKnowledge
from barekat_genomics.ml.dataset import _label_from_clinvar, build_labeled_dataset
from barekat_genomics.ml.evaluation import evaluate_holdout
from barekat_genomics.ml.features import FEATURE_NAMES, extract_features
from barekat_genomics.ml.training import train_variant_classifier
from barekat_genomics.pipeline.variant_calling import CalledVariant

KNOWLEDGE_DIR = Path(__file__).resolve().parent / "fixtures" / "knowledge"


def test_clinvar_pathogenicity_is_not_an_input_feature():
    assert "clinvar_pathogenicity" not in FEATURE_NAMES


def test_drug_response_is_not_a_rare_disease_pathogenicity_label():
    assert _label_from_clinvar("drug_response") is None


def test_feature_vector_does_not_change_when_target_label_changes():
    variant = CalledVariant("chr1", 100, "A", "G", "SNP", 95.0, 40, "rs9000001")
    pathogenic = extract_features(variant, "GENE1", VariantKnowledge(clinical_significance="pathogenic"))
    benign = extract_features(variant, "GENE1", VariantKnowledge(clinical_significance="benign"))
    assert pathogenic.to_list() == benign.to_list()


def test_low_review_status_clinvar_rows_are_excluded(tmp_path):
    for name in ("clinvar.tsv", "pharmgkb.tsv", "gnomad.tsv", "variant_scores.tsv"):
        (tmp_path / name).write_bytes((KNOWLEDGE_DIR / name).read_bytes())
    clinvar_path = tmp_path / "clinvar.tsv"
    content = clinvar_path.read_text(encoding="utf-8")
    content = content.replace("rs9000001\tchr2\t100001\tpathogenic\texpert panel", "rs9000001\tchr2\t100001\tpathogenic\tcriteria provided, single submitter")
    clinvar_path.write_text(content, encoding="utf-8")
    _, _, ids = build_labeled_dataset(tmp_path)
    assert "rs9000001" not in ids


def test_drug_response_label_is_preserved_by_clinvar_loader():
    loaded = load_clinvar_tsv(KNOWLEDGE_DIR / "clinvar.tsv")
    assert loaded["rs4244285"].clinical_significance == "drug_response"


class _RecordingClassifier:
    def fit(self, X, y):
        self.fit_rows = len(X)
        return self

    def predict(self, X):
        return np.zeros(len(X), dtype=int)


def test_train_transform_only_sees_training_fold():
    X = np.arange(80, dtype=float).reshape(20, 4) / 80.0
    y = np.array([0, 1] * 10)
    seen = {}

    def duplicate_training_fold(X_train, y_train):
        seen["rows"] = len(X_train)
        return np.vstack([X_train, X_train]), np.concatenate([y_train, y_train])

    model = _RecordingClassifier()
    metrics, fitted = evaluate_holdout(model, X, y, test_size=0.25, train_transform=duplicate_training_fold)
    assert seen["rows"] == metrics.train_size
    assert fitted.fit_rows == metrics.train_size * 2
    assert metrics.holdout_size == 5


def test_clinical_training_rejects_synthetic_proxy_csv(tmp_path):
    with pytest.raises(ValueError, match="not accepted for pathogenicity-model training"):
        train_variant_classifier(
            KNOWLEDGE_DIR,
            model_dir=tmp_path,
            training_csv=tmp_path / "synthetic_training.csv",
        )