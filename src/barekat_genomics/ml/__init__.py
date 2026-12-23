"""Machine learning — variant classifier."""

from barekat_genomics.ml.classifier import VariantClassifier
from barekat_genomics.ml.features import FEATURE_NAMES, extract_features

__all__ = ["FEATURE_NAMES", "VariantClassifier", "extract_features"]