# Bring up a local simulated staging stack, with the dashboard built into the image.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

python scripts/prepare_staging_env.py
if ($LASTEXITCODE -ne 0) { throw "Staging environment preparation failed." }

Write-Host "==> [staging] Building and starting the stack..."
docker compose --env-file .env.staging -f docker-compose.staging.yml up -d --build --wait --wait-timeout 180
if ($LASTEXITCODE -ne 0) {
    docker compose --env-file .env.staging -f docker-compose.staging.yml logs --tail=80 api worker
    throw "Staging stack failed to start."
}

Write-Host "==> [staging] Creating demo accounts in the staging database..."
docker compose --env-file .env.staging -f docker-compose.staging.yml exec -T api python scripts/seed_staging_users.py
if ($LASTEXITCODE -ne 0) { throw "Staging demo account creation failed." }

Write-Host "==> [staging] Checking dashboard, dependencies and worker..."
docker compose --env-file .env.staging -f docker-compose.staging.yml exec -T api python scripts/smoke_staging.py --attempts 12
if ($LASTEXITCODE -ne 0) {
    docker compose --env-file .env.staging -f docker-compose.staging.yml logs --tail=80 api worker
    throw "Staging smoke check failed."
}

Write-Host "Staging ready (local simulated demo, not a clinical deployment)."
Write-Host "  Dashboard / API: http://localhost:8000"
Write-Host "  MinIO console:   http://localhost:9011"
Write-Host "  Postgres:        localhost:5433"
