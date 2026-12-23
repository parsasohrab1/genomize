

## 2026-12-23 data-integrity update

The previous feature vector included a ClinVar-derived pathogenicity score, which could encode the target label. That feature has been removed. The classifier now uses ClinVar only for high-confidence target labels, with PGx evidence kept separate from pathogenicity. Drug-response and risk-factor assertions remain distinct evidence categories.

Augmentation now occurs only after the hold-out split. Synthetic PGx proxy rows are rejected by the pathogenicity-model training entry point. Test fixtures are isolated under tests/fixtures/knowledge and are explicitly synthetic.

A research-only model was trained on the retained 400-record ClinVar expert-panel/practice-guideline excerpt with ClinGen/HPO features and gene-grouped 5-fold validation. Its metrics and limitations are documented in data/validation/rare_disease_reference_model.json and docs/TRL5_GAP_ASSESSMENT_2026-12-23.md. This model is not promoted to clinical runtime.