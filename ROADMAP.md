# Stabilization roadmap

[Baseline evidence](docs/operations/BASELINE.md) · [Technical debt](TECHNICAL_DEBT.md) · [Contribution guide](CONTRIBUTING.md)

Each phase gets a focused branch and a pull request. Include regression tests with each fix. Record actual results, unresolved failures and rollback steps before merging.

| Phase | Deliverable | Exit evidence |
| --- | --- | --- |
| 0 | Preserve the starting revision and inventory tests, dependencies and migrations | Verified Git tag, CI results, open defects and recovery status recorded. Confirm backup scope before database changes. |
| 1 | Isolate results by pipeline job | Three runs on one synthetic sample stay independent. Rehearse upgrade and rollback on a disposable copy. Quarantine ambiguous legacy associations. |
| 2 | Freeze approved reports and align exports | Repeated downloads preserve the approved content and signature. PDF and EHR refer to the same revision. |
| 3 | Enforce input and QC requirements | Negative tests prevent incomplete or mismatched inputs from yielding a finalized result. |
| 4 | Recover interrupted jobs | Broker outage, retry and duplicate delivery tests leave one consistent result per job. |
| 5 | Verify access boundaries | Automated role and organization isolation checks, audit review and sensitive logging checks pass before using private data. |
| 6 | Expand continuous testing | Require backend, research, migration, dashboard and end-to-end checks. Track failed tests separately from coverage. |
| 7 | Rehearse deployments and recovery | Clean install, dependency inventory, backup restore and service recovery demonstrated in isolation. |
| 8 | Measure performance and dashboard correctness | Compare query counts, latency and resource usage on a fixed synthetic workload. Verify role-specific views. |
| 9 | Assess readiness in a relevant environment | Review independent evidence against the [validation protocol](docs/validation/TRL5_VALIDATION_PROTOCOL.md) and update the [assessment](docs/validation/TRL.md). |

A passing engineering suite alone does not establish clinical readiness.
