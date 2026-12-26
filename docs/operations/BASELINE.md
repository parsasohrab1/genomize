# Phase 0 baseline · 2026-12-26

The [baseline-4389907 tag](https://github.com/parsasohrab1/genomize/tree/baseline-4389907) resolves to `4389907487e31fbed5cb04f93a192a8ddd6d0c52`. The [first run](https://github.com/parsasohrab1/genomize/actions/runs/51941409475) added only the diagnostic workflow to that revision. A [repeat run](https://github.com/parsasohrab1/genomize/actions/runs/51941453117) reproduced the application totals and coverage.

## What ran

| Check | Observation |
| --- | --- |
| Python 3.12.16 on Ubuntu | Editable dev install and pip check passed. [85 installed versions](baseline/python-versions.txt) are an inventory, not a deployment lockfile. |
| Fresh PostgreSQL 16 | Single head 008. All eight migrations from 001 through 008 applied successfully. |
| Alembic metadata comparison | Failed. [95 detection messages](baseline/alembic-diff.txt) include nullability, indexes and a proposed removal of annotation_cache. No generated changes applied. Check model imports before deciding if differences are intentional. |
| Application suite | 168 passed, 9 failed, 3 setup errors, 18 warnings. Four additional subtests passed. Coverage 69.41% against the required 70%. |
| PGx equity research | 3 passed. [Research CI](https://github.com/parsasohrab1/genomize/actions/runs/51941408898) also passed. |
| Dashboard | [Staging build and smoke checks](https://github.com/parsasohrab1/genomize/actions/runs/51941408890) are separate. The dashboard has a committed npm lockfile and no standalone test script at this revision. |

## Application failures

The knowledge and retrieval assertions returned missing or empty results. Training and evaluation reported no labeled samples in `data/reference/knowledge`. The Git ignore rules exempt only iranian_af.tsv in that directory. Check fixture setup before attributing these results to application logic. See [#16](https://github.com/parsasohrab1/genomize/issues/16).

```text
FAILED tests/test_ai_assist.py::TestRAG::test_retrieve_by_rsid
FAILED tests/test_ai_assist.py::TestAIAPI::test_variant_ask_by_rsid
FAILED tests/test_knowledge.py::TestKnowledgeRegistry::test_lookup_by_rsid
FAILED tests/test_knowledge.py::TestKnowledgeRegistry::test_cpic_lookup
FAILED tests/test_knowledge.py::TestKnowledgeRegistry::test_interpretation_uses_knowledge
FAILED tests/test_knowledge.py::TestKnowledgeRegistry::test_clinvar_drug_response_maps_to_pathogenic
FAILED tests/test_ml_classifier.py::TestDataset::test_labeled_dataset_has_both_classes
FAILED tests/test_ml_classifier.py::TestClassifier::test_evaluation_precision_recall
FAILED tests/test_phase2_ai_pgx.py::TestPhase2Ensemble::test_train_improves_or_matches_baseline
ERROR tests/test_ml_classifier.py::TestTraining::test_holdout_metrics
ERROR tests/test_ml_classifier.py::TestTraining::test_registry_ab_routing
ERROR tests/test_ml_classifier.py::TestClassifier::test_predict_returns_version
```

## Reproduction and recovery

Use a fresh checkout of the tag for source recovery, or inspect it without changing your working tree with `git worktree add --detach ../genomize-baseline baseline-4389907`. The tag predates the [diagnostic workflow](../../.github/workflows/stabilization-baseline.yml). For an exact rerun use the linked Actions run. Dependency resolution can change over time.

The [repository map](../../README.md#repository-layout) separates application code (140 tracked files under src), dashboard (39), tests (29), research (10), migrations (8 revisions), data (47), scripts (14) and infrastructure (14). Use the [contribution guide](../../CONTRIBUTING.md) to reproduce test commands. Only point Alembic at an empty disposable PostgreSQL database for this check. Run `alembic heads`, `alembic history`, `alembic upgrade head`, `alembic current` and `alembic check` in order. Application tests use their own SQLite configuration.

**Recovery status is open.** No persistent target database was identified in the connected workspace. The tag preserves code only. Before modifying an existing database, confirm the target, take an encrypted backup in approved storage outside Git, restore into isolation and record the revision, record counts and restore outcome without patient data. If there is no persistent deployment, record that explicitly. No production migration, downgrade or restore was attempted.

See [technical debt](../../TECHNICAL_DEBT.md) and [phase exit criteria](../../ROADMAP.md).
