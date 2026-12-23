# Infrastructure and deployment

This directory contains deployment-specific assets. Compose entrypoints and the default API Dockerfile stay at the repository root so existing local and staging commands remain unchanged.

| Directory | Purpose |
| --- | --- |
| [docker/bio/](docker/bio/) | Bioinformatics worker image and Conda environment |
| [docker/minio/](docker/minio/) | Source-built MinIO image for the local staging demo |
| [kubernetes/](kubernetes/) | Pipeline Job template and scheduling resources |
| [aws-batch/](aws-batch/) | AWS Batch job definition |
| [observability/](observability/) | Prometheus, Grafana, Loki, Promtail and Alertmanager |

The computational pipeline definitions remain in [workflows/](../workflows/).

## Deployment entrypoints

- [Dockerfile](../Dockerfile): default API and simulated staging worker image.
- [docker-compose.yml](../docker-compose.yml): local infrastructure and production-mode worker definitions.
- [docker-compose.staging.yml](../docker-compose.staging.yml): simulated staging stack.
- [docker-compose.observability.yml](../docker-compose.observability.yml): optional monitoring overlay.

Run Compose commands from the repository root. The default application Dockerfile builds the React dashboard in a separate Node stage; the staging stack uses the image rather than mounting a host build. Use `docker compose --env-file .env.staging -f docker-compose.staging.yml` for direct staging commands after generating your ignored credentials with `python scripts/prepare_staging_env.py`.

The local staging MinIO container is built from the pinned [upstream source release](https://github.com/minio/minio/releases/tag/RELEASE.2025-10-15T17-29-55Z), rather than pulling the unavailable floating `minio/minio:latest` image. The upstream community repository is archived; this staging-only configuration is not a recommendation to deploy it as a new production object store. See the [architecture guide](../docs/architecture/INFRASTRUCTURE.md) and [operator guide](../docs/operations/OPERATOR_GUIDE.md) for deployment instructions.

The application and Alembic explicitly normalize legacy driverless PostgreSQL URLs to the installed `psycopg2` driver. Existing `postgresql://` environment values still work; new staging configurations specify `postgresql+psycopg2://` directly.

If an existing local environment still contains the previous Kubernetes template location, update the setting to `KUBERNETES_JOB_TEMPLATE=infra/kubernetes/pipeline-job.yaml`. The runner also recognizes the previous default when no file exists there.
