# Public reference excerpt run

This run uses the locally retained public reference excerpts. It measures cross-source analytical concordance only; it is not diagnostic performance, prescribing accuracy, relevant-environment validation, or TRL 5.

| Module | Metrics |
|---|---|
| Rare disease | precision=0.9415, recall=0.9867, F1=0.9636, HPO coverage=0.4717 |
| Oncology | held-out profile coverage=0.6727, direction agreement=0.8681 |
| Pharmacogenomics | allele resolution=0.9583, annotation citation=1.0 |

Exact local source files, scopes, byte counts and SHA-256 hashes are in data/reference/excerpts/manifest.json.
The machine-readable result is data/validation/public_reference_excerpt_run.json.

No patient-level cohort or independent clinical outcomes were available. No model was trained in this run, and TRL 5 was not claimed.