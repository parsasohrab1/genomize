# Technology Readiness Assessment — Genomize

**Assessment date:** 2026-12-14  
**Assessment basis:** repository evidence on the `main` branch. This is an engineering evidence review, not a certification or regulatory determination.

## Executive determination

**The integrated Genomize product is not yet demonstrated at TRL 5.** The repository contains substantial software components, APIs, pipeline code, a dashboard, knowledge-base loaders, module routing, synthetic fixtures, and automated tests. However, the available evidence does not demonstrate an integrated prototype validated in a relevant laboratory/clinical-partner environment.

A code-complete feature, passing unit test, synthetic benchmark, or GitHub Actions run is not by itself evidence of TRL 5.

| Product area | Evidence visible in this repository | Current evidence-based assessment | TRL 5 blocker |
|---|---|---|---|
| Rare/inherited disease | Variant pipeline, knowledge registry, module/panel code, HPO/ClinVar/ClinGen acquisition plan, synthetic cases | TRL 3–4, provisional | No reproducible real-reference ingestion + phenotype-ranked evaluation on an independently curated relevant-environment case set |
| Oncology genomics | Cancer gene panels, tumor/normal module, generic variant interpretation, synthetic oncology cases | TRL 3–4, provisional | No integrated CIViC/oncology evidence ingestion, tumor-context adjudication set, or oncology partner workflow validation |
| Pharmacogenomics | CPIC/PharmGKB-oriented knowledge code, PGx pipeline, research component and tests | TRL 4 for limited research component only; product-level TRL 5 not demonstrated | No reproducible real release-pinned PharmCAT/ClinPGx/PharmVar run and independent diplotype/phenotype concordance study in a relevant environment |
| Shared bioinformatics pipeline | FASTQ/BAM/VCF abstractions, workflow runners, simulation/production modes, tests | TRL 3–4, provisional | No documented end-to-end run on a representative partner/laboratory dataset and target-like compute environment |
| Data/reference ingestion | Downloader for selected public sources and local knowledge loaders | TRL 3, provisional | Downloads have not been evidenced in a manifest on this branch; source-specific parsers and release/version checks are incomplete |
| ML/model lifecycle | Classifier, training utilities, explainability, model registry-related code | TRL 3–4, provisional | Existing synthetic/anonymized training assets are not clinical truth; no module-specific external validation, calibration, or governed model promotion evidence |
| API, security and RBAC | FastAPI routes, authentication, tenant models, audit and security tests | TRL 4, provisional | No signed-off partner deployment, security assessment, operational acceptance, or traceable end-to-end validation evidence |
| Dashboard and reporting | Dashboard source, reports and API integration | TRL 4, provisional | No witnessed user acceptance in a representative laboratory/clinical workflow |
| Deployment/operations | Docker, staging, observability and deployment assets | TRL 4, provisional | No sustained target-like deployment evidence, operational runbook execution, recovery test, or partner sign-off |

These are conservative subsystem assessments based on repository artifacts, not claims that every subsystem has independently completed a formal TRL review. The only explicit earlier TRL 4 statement in this repository refers to the limited PGx-equity research/article component.

## Evidence that exists

- CI workflow for selected PGx research tests and synthetic integrated-genomics smoke tests.
- Synthetic data generator for rare disease, oncology, and PGx. Every generated record is explicitly marked `data_origin=synthetic` and `clinical_use=false`.
- Public-reference acquisition script for ClinVar GRCh38 VCF, ClinGen gene validity, HPO phenotype-to-gene associations, and ClinPGx clinical annotations. The script's presence is not proof that downloads completed.
- Pipeline, knowledge registry, API, dashboard, RBAC, audit, reporting, and deployment code.
- A simulated PGx pipeline validation report. Its simulated precision/recall values must not be presented as clinical performance.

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

The next controlled milestone is to complete the evidence protocol in `docs/validation/TRL5_VALIDATION_PROTOCOL.md`. TRL status may be raised module-by-module only after the required evidence is recorded and reviewed. Do not set every module's TRL field to 5 merely to satisfy a target; that would be an unsupported maturity claim.

The public-reference concordance run in `docs/validation/PUBLIC_REFERENCE_EVIDENCE.md` connects pinned ClinVar, ClinGen, HPO, CIViC, and ClinPGx releases to the three modules. Direct PharmVar bulk download failed on 2026-12-14, so allele names come from the versioned ClinPGx/PharmCAT catalog instead. That run has no laboratory-owner signature and does not change the TRL 5 decision above.
