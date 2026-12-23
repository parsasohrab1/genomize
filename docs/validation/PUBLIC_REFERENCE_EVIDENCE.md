# Public reference run

This is an analytical concordance run on pinned public releases. It is not a relevant-environment validation, not a diagnostic-performance claim, and not TRL 5.

Direct PharmVar bulk download (`get-download-file`) returned HTTP 500 on 2026-12-14. Allele names were taken from the versioned ClinPGx definitions packaged by PharmCAT. The evidence record keeps that limitation.

No laboratory or clinical-center owner signed this run. `laboratory_owner_acceptance.status` is `not_signed`.

| Module | Metrics |
|---|---|
| rare_disease | precision=0.6926, recall=0.9947, f1=0.8166, hpo_term_coverage=0.8827 |
| oncology | heldout_profile_coverage=0.6727, therapy_direction_agreement=0.8681 |
| pharmacogenomics | allele_resolution_rate=0.9583, annotation_citation_rate=1.0 |

Machine-readable record: `data/validation/public_reference_run.json`.
