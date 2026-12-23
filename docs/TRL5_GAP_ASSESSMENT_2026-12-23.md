# Genomize TRL 5 gap assessment — 2026-12-23

## Executive status

The product has a working software prototype, public-reference ingestion/interpretation components, API/dashboard surfaces, and reproducible unit/integration tests. The evidence currently supports a research prototype and analytical reference concordance. **TRL 5 is not attained.** A relevant clinical/laboratory environment, partner-lab acceptance, and external validation on consented real-world samples and outcomes are still missing.

## Public datasets located and mapped

The retained public-reference assets are under data/reference/excerpts. Their byte counts, SHA-256 hashes, source/release labels, and scope are recorded in data/reference/excerpts/manifest.json.

| Source | Current retained asset | Product use | Limitation |
|---|---|---|---|
| ClinVar | 400-row GRCh38 expert-panel/practice-guideline excerpt | Variant assertions and rare-disease reference labels | Curated excerpt, not the full release |
| ClinGen | Gene validity export | Gene–disease evidence | Must preserve classification and evidence strength |
| HPO | Selected-gene phenotype-to-gene excerpt | Phenotype matching | Not the complete HPOA |
| CIViC | 01-Dec-2026 evidence summaries | Oncology evidence matching | Evidence concordance, not treatment-response validation |
| ClinPGx | Clinical annotations archive | Pharmacogenomic annotation | Guideline evidence, not patient response outcomes |
| PharmCAT/ClinPGx allele definitions | Versioned translation JSON files | Star-allele resolution | PharmVar direct download was unavailable in the earlier recorded run |

The local excerpt evaluation was rerun on 2026-12-23. Results are in data/validation/public_reference_excerpt_run.json:
- Rare disease: 400 ClinVar records, 53 genes; precision 0.9415, recall 0.9867, F1 0.9636, HPO-term coverage 0.4717.
- Oncology: 1,161 held-out CIViC records; profile coverage 0.6727, evidence-direction agreement 0.8681.
- Pharmacogenomics: 387 unique star-allele mentions; 253/264 resolved (0.9583), annotation citation 1.0000.

These figures are cross-source reference concordance. They are not sensitivity/specificity on patients, diagnostic accuracy, drug-response prediction accuracy, or prescribing accuracy. The rare-disease HPO coverage is low because the retained HPO input is a selected-gene excerpt.

## Real-reference ML baseline trained

A research-only Random Forest baseline was trained using 400 high-confidence ClinVar records, with ClinGen and HPO as independent feature sources. The label is ClinVar pathogenic vs benign. Features exclude ClinVar pathogenicity and other target-derived label fields. Validation uses five-fold StratifiedGroupKFold grouped by GeneSymbol; no gene is present in both sides of any fold.

| Measure | Out-of-fold result |
|---|---:|
| Samples / genes | 400 / 53 |
| Pathogenic / benign | 375 / 25 |
| Precision | 0.9631 |
| Recall | 0.8347 |
| F1 | 0.8943 |
| Accuracy | 0.8150 |
| Balanced accuracy | 0.6773 |
| ROC-AUC | 0.6950 |

The model artifact is artifacts/research_models/rare_disease_reference_baseline.pkl. Its SHA-256 and full fold details are in data/validation/rare_disease_reference_model.json. The class imbalance (15:1), 53-gene scope, and excerpt size make this a research baseline only. It is not promoted into the clinical/product runtime.

## Data leakage and safety corrections

- Removed ClinVar pathogenicity from model input features.
- Preserved ClinVar drug_response and risk_factor as distinct evidence categories rather than converting them to pathogenicity.
- Prevented PGx evidence levels from becoming rare-disease pathogenicity labels.
- Restricted the rare-disease training labels to ClinVar expert-panel or practice-guideline assertions.
- Moved augmentation after the train/hold-out split so augmented rows cannot contaminate the hold-out set.
- Rejected synthetic/anonymized PGx proxy rows as pathogenicity-model training data.
- Added deterministic, explicitly synthetic test fixtures. They are not clinical data and must never be used for training or validation claims.

## TRL 5 blockers

1. Obtain a partner laboratory or clinical center and an agreed intended-use statement.
2. Execute data-use/ethics approvals and consent or other lawful basis before transferring any patient-level data.
3. Acquire real FASTQ/BAM/VCF and matched phenotype records for rare-disease validation; retain genome build, assay, coverage, QC, and provenance.
4. Acquire a separate pharmacogenomic cohort with genotype truth, medication exposure, phenotype, dose, adverse-event/response outcomes, and follow-up. CPIC/ClinPGx alone cannot supply patient outcomes.
5. Freeze a protocol and labels before model training; split by patient and family, and by site/time where appropriate. Keep a genuinely external test cohort.
6. Validate the complete workflow in the partner laboratory: sample intake, sequencing, QC, variant calling, annotation, report generation, human review, audit trail, turnaround time, and failure handling.
7. Obtain documented laboratory-owner acceptance and resolve critical safety, privacy, cybersecurity, and quality-system findings.

Patient-level data must remain in an approved secure environment and must not be committed to Git. Store only non-identifying manifests, checksums, and aggregate validation reports in the repository.

## Reproduction commands

    python scripts/build_public_reference_excerpt_evidence.py
    python scripts/train_rare_disease_reference_baseline.py
    python -m pytest -q



## Test and quality gates

The full project test suite completed successfully on 2026-12-23: 173 passed, 0 failed. Measured line coverage was 74.92%, exceeding the repository's 70% gate. Ruff passed for all changed Python modules, scripts, and tests.