#!/usr/bin/env bash
# Bring up a local simulated staging stack, with the dashboard built into the image.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

python scripts/prepare_staging_env.py
compose=(docker compose --env-file .env.staging -f docker-compose.staging.yml)

echo "==> [staging] Building and starting the stack..."
if ! "${compose[@]}" up -d --build --wait --wait-timeout 180; then
  "${compose[@]}" logs --tail=80 api worker
  exit 1
fi

echo "==> [staging] Creating demo accounts in the staging database..."
"${compose[@]}" exec -T api python scripts/seed_staging_users.py

echo "==> [staging] Checking dashboard, dependencies and worker..."
if ! "${compose[@]}" exec -T api python scripts/smoke_staging.py --attempts 12; then
  "${compose[@]}" logs --tail=80 api worker
  exit 1
fi

echo "Staging ready (local simulated demo, not a clinical deployment)."
echo "  Dashboard / API: http://localhost:8000"
echo "  MinIO console:   http://localhost:9011"
echo "  Postgres:        localhost:5433"
