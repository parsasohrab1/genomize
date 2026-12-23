# Build the dashboard as part of the application image.
FROM node:20-alpine AS dashboard-build

WORKDIR /build
COPY dashboard/package.json dashboard/package-lock.json ./
RUN npm ci
COPY dashboard/ ./
RUN npm run build

FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev fonts-noto-core \
    && rm -rf /var/lib/apt/lists/*

# Editable installation needs both the source tree and project metadata.
COPY pyproject.toml README.md ./
COPY src/ src/
RUN python -m pip install --no-cache-dir -e .

COPY alembic/ alembic/
COPY alembic.ini .
COPY scripts/seed_staging_users.py scripts/smoke_staging.py scripts/
COPY --from=dashboard-build /build/dist /app/dashboard/dist

ENV PYTHONPATH=/app/src
EXPOSE 8000

CMD ["uvicorn", "barekat_genomics.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
