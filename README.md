# Genomize

Genomize is a genomic and pharmacogenomic analysis platform that combines sequencing workflows, variant interpretation, evidence-linked reports, and a web dashboard for laboratory workflows.

**Development and validation status:** the integrated platform has not yet been demonstrated at TRL 5. Synthetic fixtures and public-reference concordance are engineering evidence, not clinical validation. See [readiness assessment](docs/validation/TRL.md) and [validation protocol](docs/validation/TRL5_VALIDATION_PROTOCOL.md).

## Start here

| I want to… | Go to |
| --- | --- |
| Run the software locally | [Quick start](#quick-start) |
| Deploy a staging demo or operate the lab workflow | [Operator guide](docs/operations/OPERATOR_GUIDE.md) |
| Understand the components and deployment | [Infrastructure](docs/architecture/INFRASTRUCTURE.md) |
| Work with reference and synthetic data | [Data guide](data/README.md) |
| Find testing and contribution instructions | [Contributing](CONTRIBUTING.md) |
| Find all maintained documents, research and evidence | [Documentation index](docs/README.md) |

## Quick start

For a local development environment with the **simulated** pipeline, use Python 3.10+ (3.12 is used in CI), Node.js 20+, and Docker with the Compose plugin. Run the following from the repository root in a Bash-compatible shell:

```bash
cp .env.example .env
docker compose up -d --wait postgres redis minio

python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
alembic upgrade head
python -m scripts.seed_users

cd dashboard
npm ci
npm run build
cd ..

uvicorn barekat_genomics.api.main:app --reload
```

On Windows, activate the virtual environment with `.venv\Scripts\Activate.ps1` in PowerShell. Use the example configuration and seeded accounts only for local testing, never for a real deployment.

In another terminal with the virtual environment active, start the simulated worker to process asynchronous jobs:

```bash
celery -A barekat_genomics.tasks.celery_app worker -Q default,urgent --loglevel=info
```

| Service | Local address |
| --- | --- |
| Dashboard | http://localhost:8000 |
| Interactive API docs (when DEBUG=true) | http://localhost:8000/docs |
| Health check | http://localhost:8000/api/v1/health/live |
| MinIO console | http://localhost:9001 |

For frontend development, run `cd dashboard && npm run dev` with the local API running; Vite serves the dashboard at http://localhost:5173.

For a separate simulated staging stack, follow the [operator guide](docs/operations/OPERATOR_GUIDE.md) and the existing bootstrap scripts:

```bash
bash scripts/bootstrap_staging.sh
```

On Windows: `powershell -File scripts/bootstrap_staging.ps1`. Staging builds the API and dashboard inside Docker, creates demo accounts inside the staging database, and checks its dependencies and the built UI. It requires Docker Compose with the `--wait` option and Python 3.10+ to generate local-only credentials, but no host Node.js or Python dependencies. Existing staging environments are never silently overwritten. The staging ports bind only to localhost; stop local development services before using staging, which also exposes port 8000.

## Repository layout

| Location | Responsibility |
| --- | --- |
| [src/barekat_genomics/](src/barekat_genomics/) | Python application: API, services, models, analysis modules, pipeline, ML and worker tasks |
| [dashboard/](dashboard/) | React, TypeScript, Vite and Tailwind web interface |
| [alembic/](alembic/) | Database schema migrations |
| [schemas/](schemas/) | Versioned report data contracts |
| [tests/](tests/) | Application and integration tests |
| [data/](data/) | Synthetic fixtures, reference excerpts, manifests and validation records |
| [scripts/](scripts/) | Setup, seeding, reference data acquisition, training and validation utilities |
| [workflows/](workflows/) | Nextflow and Snakemake definitions |
| [infra/](infra/README.md) | Worker images, Kubernetes, AWS Batch and observability |
| [research/](research/README.md) | Research code, dedicated tests and publication materials |
| [docs/](docs/) | Operator, engineering, validation and partner documentation |

The product name is Genomize; the Python import namespace remains `barekat_genomics` for compatibility.

## Analysis pipeline

FASTQ → quality control (FastQC/MultiQC) → alignment (BWA-MEM2) → duplicate marking → variant calling (GATK HaplotypeCaller) → annotation (SnpEff) → interpretation and review.

| `PIPELINE_MODE` | Use |
| --- | --- |
| `simulated` | Local development, smoke tests and demo fixtures |
| `production` | Bioinformatics worker and real tools; requires a validated reference bundle and appropriate authorized inputs |

See [reference setup](data/reference/README.md), [pipeline validation](docs/validation/PIPELINE_VALIDATION.md) and [integrated AI development](docs/architecture/INTEGRATED_AI_DEVELOPMENT.md) for details.

## Research and publications

- [PGx population-equity research](research/pgx_equity/) and its [article status](docs/research/ARTICLE.md).
- [Cell Reports Methods manuscript materials](research/manuscripts/cell-reports-methods/README.md).
- [Recorded public reference evidence](docs/validation/PUBLIC_REFERENCE_EVIDENCE.md) and its limitations.

Development, simulations and research materials must not be used as evidence of clinical readiness on their own. Keep identifiable patient and partner data out of this public repository.
