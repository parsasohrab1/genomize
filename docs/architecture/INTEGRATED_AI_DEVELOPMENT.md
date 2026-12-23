# Genomize — Integrated AI Development Plan

**Scope:** rare/inherited disease variant prioritization, somatic oncology interpretation, and pharmacogenomics (PGx).  
**Current repository baseline:** existing FASTQ/BAM pipeline, variant interpretation, CPIC knowledge integration, ML utilities, synthetic-data generator, API, dashboard, RBAC, and tests. This work extends those components; it does not claim that all three clinical modules are already validated.

## 1. Product architecture

| Module | Primary reference knowledge | Computational approach | Output |
|---|---|---|---|
| Rare/inherited disease | ClinVar, ClinGen gene-disease validity, HPOA, gnomAD | consequence + inheritance + phenotype ranking; calibrated tabular model only after defensible labels | ranked candidate variants with evidence and uncertainty |
| Oncology | CIViC evidence/assertions, ClinVar where relevant, tumor context | somatic variant normalization, tumor-type matching, evidence-tier rules; ML only for prioritization | tumor-context evidence, therapy/trial links when supported, evidence tier |
| Pharmacogenomics | ClinPGx/CPIC, PharmVar, PharmCAT | deterministic star-allele/phenotype interpretation and guideline rules | diplotype, phenotype, guideline citation/version, review flag |

**Design rule:** these are three distinct prediction/interpretation tasks. Do not pool their labels into one classifier. A shared ingestion, provenance, normalization, access-control, and reporting layer may be used, while module-specific models and evaluation sets remain separate.

## 2. Public reference-data acquisition

Run from the repository root:

```bash
python scripts/acquire_genomic_reference_data.py
python scripts/acquire_genomic_reference_data.py --only clinvar_grch38_vcf hpo_phenotype_to_genes
```

Files are written to `data/reference/public/` and described in `manifest.json` with source URL, timestamp, byte size, SHA-256, and status. The downloader never retrieves patient data. Review current source terms and citation requirements before redistribution.

Sources:
- ClinVar GRCh38 VCF and TSV/XML: https://www.ncbi.nlm.nih.gov/clinvar/docs/downloads/
- ClinGen gene-disease validity: https://search.clinicalgenome.org/kb/downloads
- HPO association files: https://hpo.jax.org/data/annotations
- ClinPGx downloads/API: https://www.clinpgx.org/ and https://api.clinpgx.org/
- PharmVar allele definitions: https://www.pharmvar.org/download
- CIViC releases/API: https://civicdb.org/releases and https://griffithlab.github.io/civic-v2/

ClinVar VCF is summary-level and only covers variants with precise genomic coordinates; use XML/TSV when complete variant-condition assertions or submission-level evidence are required. Pin genome assembly (GRCh38 for the new pipeline), release date, and source checksums.

## 3. Synthetic data

```bash
python scripts/generate_integrated_genomics_synthetic.py --samples 900 --seed 20261214
```

The generated JSONL contains three clearly separated module cohorts and a manifest. Synthetic labels are only for API, schema, dashboard, and pipeline smoke tests. They are not biological truth, must not be mixed into real ClinVar/CIViC/PGx truth labels, and must never be used to claim clinical performance.

## 4. Training policy

1. **Rare disease:** build a ClinVar variant-condition training table; retain review status, conflict status, assertion criteria, condition, gene, consequence, transcript, assembly, and provenance. Exclude VUS and conflicting/low-review assertions from supervised labels by default. Split by gene/family and time where feasible. Treat benign/pathogenic as condition-specific interpretations, not a universal property of a variant.
2. **Oncology:** ingest CIViC evidence/assertions with tumor type, therapy, evidence level, direction, status, and source. Do not convert every evidence item into a binary actionable label. Preserve AMP/ASCO/CAP context and require expert review. Separate somatic from germline variants.
3. **PGx:** use PharmCAT/CPIC/ClinPGx and PharmVar for allele calling and phenotype assignment. Start with a deterministic rules engine. Train a model only for a separately specified, clinically meaningful endpoint with suitable consented outcomes and external validation.

The existing binary drug-response synthetic training CSV is not a valid label source for variant pathogenicity or oncology. Do not use it as a substitute for clinical outcomes.

## 5. Evaluation and release gates

- Rare disease: per-condition and per-gene sensitivity/precision, top-k recall, macro-F1, calibration, VUS handling, and external laboratory cohort.
- Oncology: evidence-tier agreement, tumor-type concordance, actionable-evidence precision, and curator/oncologist adjudication.
- PGx: star-allele concordance, diplotype concordance, phenotype concordance, and guideline-version reproducibility.
- All modules: patient/family-level leakage prevention, temporal holdout, external validation, subgroup performance, missingness analysis, and source-version audit.
- No production promotion based solely on synthetic data or random row-level holdout.

## 6. Execution phases

| Phase | Deliverable | Exit criterion |
|---|---|---|
| 0 — Baseline audit | map existing pipeline, model and knowledge assets | no duplicate pipeline; existing tests green |
| 1 — Reference ingestion | public data download, provenance, schema normalization | checksummed manifests; parser tests |
| 2 — Synthetic integration | three module synthetic fixtures | all module schema and API smoke tests pass |
| 3 — Module engines | rare disease ranking, oncology evidence, PGx rules | source-linked deterministic outputs |
| 4 — Model development | module-specific training/evaluation | no synthetic labels in clinical model training |
| 5 — External validation | partner lab/hospital cohort | independent clinical and analytical validation |
| 6 — Controlled release | audit, RBAC, model registry, monitoring | regulatory and clinical governance approval |

## 7. Safety, privacy and governance

- Keep identifiable patient data out of Git and public issue trackers. Use encrypted, access-controlled storage and pseudonymous case IDs.
- Enforce consent, data-use agreements, jurisdiction-specific privacy law, retention, and deletion policies.
- Every output must show source, release/version, evidence level, genome build, transcript, model version, and review status.
- VUS and low-confidence cases must be explicitly labelled and escalated to a qualified reviewer.
- The system is decision support, not an autonomous diagnostic or prescribing system. Clinical deployment requires intended-use definition, analytical validation, clinical validation, quality management, and applicable regulatory clearance.

## 8. Commands

```bash
pip install -e ".[dev,ml]"
python scripts/acquire_genomic_reference_data.py
python scripts/generate_integrated_genomics_synthetic.py --samples 900
pytest tests/test_integrated_genomics.py -q
```

The public reference downloader and synthetic generator are executable implementation assets. Actual acquisition, parser integration, model fitting on eligible real labels, and independent validation must be run in the target environment and recorded in a run manifest; a successful download alone is not model training or clinical validation.
