# Technology Readiness Assessment — Genomize

**Assessment date:** 2026-12-23  
**Assessment basis:** repository evidence on development branch `work/trl5-evidence-20261223`. This is an engineering evidence review, not a certification or regulatory determination.

## Executive determination

**The integrated Genomize product is not yet demonstrated at TRL 5.** The repository contains substantial software components, APIs, pipeline code, a dashboard, knowledge-base loaders, module routing, synthetic fixtures, and automated tests. However, the available evidence does not demonstrate an integrated prototype validated in a relevant laboratory/clinical-partner environment.

A code-complete feature, passing unit test, synthetic benchmark, or GitHub Actions run is not by itself evidence of TRL 5.

| Product area | Evidence visible in this repository | Current evidence-based assessment | TRL 5 blocker |
|---|---|---|---|
| Rare/inherited disease | ClinVar 400-row GRCh38 expert-panel/practice-guideline excerpt; ClinGen/HPO local excerpts; grouped research baseline | TRL 3–4, provisional | No patient-level cohort, full HPOA coverage, or partner-laboratory validation |
| Oncology genomics | CIViC 01-Dec-2026 evidence summaries; held-out evidence-direction agreement 0.8681 | TRL 3–4, provisional | No tumor/normal patient cohort, treatment outcome validation, or oncology partner workflow |
| Pharmacogenomics | ClinPGx clinical annotations and PharmCAT-packaged allele definitions; 387 unique star-allele mentions; allele resolution 0.9583 and citation 1.0000 | TRL 4 for limited research component only; product-level TRL 5 not demonstrated | No patient-level genotype/medication/outcome cohort or relevant-environment diplotype/phenotype validation |
| Shared bioinformatics pipeline | FASTQ/BAM/VCF abstractions, workflow runners, simulation/production modes, tests | TRL 3–4, provisional | No documented end-to-end run on a representative partner/laboratory dataset and target-like compute environment |
| Data/reference ingestion | Retained, checksummed public excerpts for ClinVar, ClinGen, HPO, CIViC, ClinPGx and PharmCAT allele definitions | TRL 3–4, provisional | Full raw ClinVar/HPO releases are not retained in this checkout; complete release ingestion and partner data mapping remain open |
| ML/model lifecycle | Research-only baseline trained on 400 ClinVar records; 5-fold gene-grouped validation; ROC-AUC 0.6950 and balanced accuracy 0.6773 | TRL 3–4, provisional | Severe class imbalance, small curated excerpt, no independent patient cohort, external calibration, or clinical model promotion |
| API, security and RBAC | FastAPI routes, authentication, tenant models, audit and security tests | TRL 4, provisional | No signed-off partner deployment, security assessment, operational acceptance, or traceable end-to-end validation evidence |
| Dashboard and reporting | Dashboard source, reports and API integration | TRL 4, provisional | No witnessed user acceptance in a representative laboratory/clinical workflow |
| Deployment/operations | Docker, staging, observability and deployment assets | TRL 4, provisional | No sustained target-like deployment evidence, operational runbook execution, recovery test, or partner sign-off |

These are conservative subsystem assessments based on repository artifacts, not claims that every subsystem has independently completed a formal TRL review. The only explicit earlier TRL 4 statement in this repository refers to the limited PGx-equity research/article component.

## Evidence that exists

- Full project test suite: 173 passed, 0 failed; line coverage 74.92% (repository gate: 70%).
- Ruff lint passed for the changed Python modules, scripts, and tests.
- Synthetic data generator for rare disease, oncology, and PGx. Every generated record is explicitly marked `data_origin=synthetic` and `clinical_use=false`.
- Locally retained, checksummed public-reference excerpts for ClinVar, ClinGen, HPO, CIViC, ClinPGx, and 22 PharmCAT/ClinPGx allele translation files. Full raw ClinVar/HPO downloads are not retained in this checkout.
- Pipeline, knowledge registry, API, dashboard, RBAC, audit, reporting, and deployment code.
- Public-reference concordance run on retained excerpts: rare-disease precision 0.9415/recall 0.9867/F1 0.9636; oncology direction agreement 0.8681; PGx allele resolution 0.9583 and annotation citation 1.0000. These are cross-source concordance metrics, not clinical performance.
- Research-only rare-disease baseline: precision 0.9631, recall 0.8347, F1 0.8943, ROC-AUC 0.6950, balanced accuracy 0.6773. It is not promoted into clinical runtime.

## Non-negotiable scientific and safety constraints

1. Synthetic labels are permitted for software tests only. They are not biological truth and must not be used to train or validate clinical claims.
2. Keep rare-disease, oncology, and PGx labels, model objectives, datasets, and evaluation protocols separate.
3. Preserve source, release/version, genome assembly, transcript, evidence level, review status, and provenance for every knowledge-backed result.
4. Do not convert a model score into a pathogenicity assertion or a prescribing recommendation without the appropriate curated evidence and validated task-specific model.
5. PGx recommendations must resolve to a current, versioned guideline and a supported gene–drug pair; uncertain or incomplete calls must be escalated.
6. Outputs remain decision support with qualified human review. This repository assessment does not establish diagnostic-device clearance or authorization for autonomous clinical use.
7. Do not commit identifiable patient data. Partner data requires authorization, a data-use agreement, pseudonymization, encryption, RBAC, retention/deletion controls, and auditability.

## Definition of TRL 5 for this product

For each module independently, TRL 5 requires an integrated prototype validated in a relevant environment. The minimum evidence package is:

- A named relevant environment (e.g., partner molecular laboratory or clinical genomics service), workflow owner, intended use, and signed test protocol.
- A reproducible deployment of the integrated ingestion → normalization → interpretation → report workflow using representative, authorized, de-identified or public reference data.
- Pinned source releases, checksums, genome build, transcript policy, software/container versions, model versions, and complete run manifests.
- A pre-specified, independently adjudicated module-specific test set and acceptance criteria.
- Module-specific analytical results, error analysis, subgroup analysis, uncertainty handling, and documented human review.
- Security, access-control, audit, backup/recovery, and operational checks in the target-like environment.
- A witnessed test report and acceptance from the relevant environment owner.

A simulated environment can support engineering verification, but it does not replace relevant-environment validation unless the test protocol justifies its representativeness and the evidence is independently witnessed.

## Release decision

**Current decision: TRL 5 NOT ATTAINED for the integrated product or for any of the three clinical modules on the evidence currently present in this repository.**

The next controlled milestone is to complete the evidence protocol in `docs/TRL5_VALIDATION_PROTOCOL.md`. TRL status may be raised module-by-module only after the required evidence is recorded and reviewed. Do not set every module's TRL field to 5 merely to satisfy a target; that would be an unsupported maturity claim.

The latest reproducible local excerpt run is documented in `docs/PUBLIC_REFERENCE_EXCERPT_RUN.md`, with SHA-256 provenance in `data/reference/excerpts/manifest.json`. The research model and grouped-fold metrics are documented in `docs/TRL5_GAP_ASSESSMENT_2026-12-23.md` and `data/validation/rare_disease_reference_model.json`. Neither run has laboratory-owner acceptance or patient-level outcome validation; neither changes the TRL 5 decision above.