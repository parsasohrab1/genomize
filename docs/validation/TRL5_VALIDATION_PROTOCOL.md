# TRL 5 Validation Protocol — Genomize

## 1. Purpose

This protocol defines the work and evidence required to demonstrate TRL 5 separately for:
- Rare/inherited disease variant prioritization
- Somatic oncology interpretation
- Pharmacogenomics
- Shared sequencing/data pipeline and platform operations

It is a validation protocol, not a claim that validation has already occurred.

## 2. Environment and governance entry gate

Before a relevant-environment run, record:
- Partner organization and laboratory/service type (do not put confidential identifiers in public Git).
- Workflow owner, qualified reviewers, intended use, and excluded uses.
- Authorized dataset source, consent/data-use basis, de-identification method, retention period, and access controls.
- Test protocol version, approval date, acceptance criteria, and witnesses.
- Target-like hardware/compute, operating system, container image digest, network boundaries, and deployment configuration.

Use public benchmark data where suitable. Any patient/partner data must remain in approved private storage and must never be committed to this repository.

## 3. Shared technical validation

| ID | Test | Required evidence | Pass condition |
|---|---|---|---|
| SH-01 | Reproducible deployment | Container/image digest, configuration, deployment log | Clean deployment from documented instructions |
| SH-02 | Data provenance | Source release, URL, checksum, retrieval time, license/terms review | Every external knowledge asset is traceable and pinned |
| SH-03 | Reference normalization | Assembly, chromosome, position, REF/ALT, transcript policy | No silent build mixing; invalid/ambiguous records rejected |
| SH-04 | End-to-end workflow | Input/output manifests and logs | Representative input completes ingestion through report |
| SH-05 | Security and privacy | RBAC test, audit events, encryption/access review | Unauthorized access denied and sensitive access auditable |
| SH-06 | Reliability | restart, retry, failure injection, backup/restore record | Failures are visible, recoverable, and do not silently corrupt results |
| SH-07 | Human review | reviewer identity/role, disposition, timestamp, audit trail | Uncertain/high-impact outputs require qualified review |

## 4. Module-specific validation

### 4.1 Rare and inherited disease

Required inputs:
- Release-pinned ClinVar assertions with review/conflict status and condition context.
- ClinGen gene–disease validity and HPO phenotype associations.
- Population allele frequencies with population/source metadata where used.
- Representative, independently curated cases with phenotype and variant-level adjudication.

Required measurements:
- Top-k causal-variant recall and precision.
- Per-condition and per-gene sensitivity/precision.
- Phenotype-to-gene ranking performance.
- VUS/conflicting-assertion handling and calibration.
- Error review for inheritance, transcript, and genome-build mismatches.

Pass condition: thresholds are defined before the run by the laboratory and clinical reviewers; no post-hoc threshold selection. All cases retain traceable evidence and uncertainty.

### 4.2 Oncology genomics

Required inputs:
- Release-pinned CIViC or equivalent curated somatic evidence.
- Tumor type, alteration, therapy, evidence level/direction, assertion status, and somatic/germline context.
- Independently curated tumor cases with expert adjudication.

Required measurements:
- Evidence-tier agreement.
- Tumor-type concordance.
- Precision of supported actionable-evidence retrieval.
- Correct handling of conflicting, insufficient, and off-label evidence.
- Somatic/germline separation and variant normalization errors.

Pass condition: oncology reviewer-approved acceptance criteria are met; every therapy-related statement is traceable to a versioned evidence item and is clearly distinguished from a treatment recommendation.

### 4.3 Pharmacogenomics

Required inputs:
- Version-pinned PharmCAT/ClinPGx/PharmVar/CPIC reference content.
- Representative genotypes including common, rare, ambiguous, and no-call cases.
- An independent reference set with adjudicated star alleles, diplotypes, phenotypes, and guideline outputs.

Required measurements:
- Star-allele concordance.
- Diplotype concordance.
- Phenotype concordance.
- Guideline/version reproducibility.
- No-call and structural-variant handling for genes where relevant.
- Correct escalation when genotype or evidence is insufficient.

Pass condition: acceptance thresholds are pre-specified with the laboratory; every recommendation resolves to the applicable guideline version and gene–drug pair.

## 5. Data and model rules

- Never combine synthetic labels with real reference assertions for clinical model training or validation.
- Never treat a public knowledge-base assertion as a substitute for an independently adjudicated clinical test cohort.
- Keep module-specific datasets, labels, splits, metrics, and model registries separate.
- Prevent leakage by family/patient, gene, and time as appropriate; document the split strategy.
- Report confidence intervals, missingness, subgroup performance, calibration, and failure cases.
- A deterministic evidence/rules engine is preferred where a guideline defines the interpretation (especially PGx). ML is optional and requires a separately specified endpoint and external validation.

## 6. Evidence record template

For every test run, record:
- `run_id`, UTC timestamp, protocol version, module, environment type.
- Dataset identifier, authorization basis, de-identification status, and checksum.
- Source releases/checksums and genome assembly/transcript policy.
- Git commit SHA, container digest, dependency lock, model/rule versions.
- Input/output counts, rejected records, warnings, runtime, and resource use.
- Pre-specified metrics, results, confidence intervals, subgroup results, and error analysis.
- Reviewer roles, witnessed acceptance, deviations, corrective actions, and final disposition.

Do not place confidential partner names, patient identifiers, or restricted data in this public repository. Store sensitive evidence in the partner's approved quality system and publish only a sanitized evidence summary.

## 7. TRL 5 sign-off

A module may be marked TRL 5 only when all applicable shared and module-specific tests pass, evidence is reproducible, deviations are closed or formally accepted, and the relevant-environment owner signs the report. The integrated product may be marked TRL 5 only after all three clinical modules and shared platform gates have independently passed.
