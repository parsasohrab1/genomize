# Technical debt at baseline-4389907

[Evidence and reproduction](docs/operations/BASELINE.md) · [Roadmap](ROADMAP.md)

The first two findings were reproduced in CI. The remaining items are code-review findings requiring regression tests. Issue links include acceptance criteria.

| Priority | Risk | Next check |
| --- | --- | --- |
| P0 | [Schema drift #15](https://github.com/parsasohrab1/genomize/issues/15) | Reconcile ORM registration with the migrated schema before generating changes. Review every proposed removal manually. |
| P1 | [Clean checkout tests #16](https://github.com/parsasohrab1/genomize/issues/16) | Supply deterministic test-only knowledge fixtures. Keep the existing coverage threshold. |
| P0 | [Mixed results #10](https://github.com/parsasohrab1/genomize/issues/10) | Scope variants and reviews to the exact pipeline run. |
| P0 | [Mutable approvals #11](https://github.com/parsasohrab1/genomize/issues/11) | Confirm PDF reads leave the approved snapshot intact. |
| P0 | [Incomplete paired runs #12](https://github.com/parsasohrab1/genomize/issues/12) | Reject invalid pairings and failed required checks. |
| P0 | [EHR consistency #13](https://github.com/parsasohrab1/genomize/issues/13) | Export one finalized revision and its associated data. |
| P1 | [Worker recovery #14](https://github.com/parsasohrab1/genomize/issues/14) | Exercise failed dispatch and duplicate delivery. |

## Further review

- Phase 5 — verify organization scoping of aggregate dashboard queries with two synthetic tenants.
- Phase 7 — separate host and container service addresses. Record deployable image versions and test restore procedures.
- Phase 8 — measure query counts in `ReportService.get_patient_variants` before and after batching annotation reads.
