# Contributing to Genomize

## Development environment

Follow the [local quick start](README.md#quick-start). Run commands from the repository root unless noted otherwise. Use a project virtual environment and the committed dashboard lockfile.

## Where changes belong

- API routes, domain services, database models and analysis logic: `src/barekat_genomics/`.
- New database migrations: `alembic/versions/` (do not rewrite applied migrations).
- Web UI: `dashboard/src/`.
- Reports and data contracts: `schemas/`.
- Application tests: `tests/`; PGx-equity research tests: `research/pgx_equity/tests/`.
- Maintained instructions and evidence: [docs/](docs/README.md). Historical imports are kept unchanged.

## Checks before opening a pull request

Install development dependencies and generate the integrated-genomics smoke-test fixtures:

```bash
python -m pip install -e ".[dev]"
python scripts/generate_integrated_genomics_synthetic.py --samples 90
```

Run the backend test suite and the targeted research checks:

```bash
python -m pytest
python -m pytest -q -o addopts= research/pgx_equity
python -m pytest -q -o addopts= tests/test_integrated_genomics.py tests/test_public_reference_modules.py
```

The default application test command includes the coverage threshold defined in `pyproject.toml`. The targeted commands disable that global threshold for the selected suites, as the existing research CI does.

For a dependency-free check of the staging smoke-test client:

```bash
python -m unittest tests.test_staging_smoke tests.test_prepare_staging_env
```

The staging CI also builds the application image and checks the local simulated stack, including the built dashboard, demo authentication and pipeline-task registration. This is a software smoke test, not clinical validation.

For dashboard changes:

```bash
cd dashboard
npm ci
npm run build
```

Review the diff, including generated artifacts, before committing. Document changes to setup, API contracts, reference sources, or validation evidence.

## Keep the repository safe and reproducible

- Never commit secrets, local `.env` files, uploaded samples, patient information, or private partner data.
- Keep fixtures explicitly synthetic and preserve their provenance. Do not equate synthetic or analytical concordance results with clinical performance.
- Keep public reference versions, source terms, and checksums traceable.
- Avoid committing caches, compiled files, build output or downloaded reference bundles.
- Use small, focused commits and pull requests that state what changed and which checks actually ran.

For the clinical validation boundaries, consult [TRL](docs/validation/TRL.md) and [TRL 5 validation protocol](docs/validation/TRL5_VALIDATION_PROTOCOL.md).
