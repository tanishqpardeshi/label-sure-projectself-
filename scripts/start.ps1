# LabelSure — Start full Docker Compose stack (web, worker, db, objects).
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (-not (Test-Path .env)) {
  & "$PSScriptRoot\setup.ps1"
}

docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'docker compose config failed.' }

docker compose up --build -d
if ($LASTEXITCODE -ne 0) { throw 'docker compose up failed.' }

docker compose ps
& "$PSScriptRoot\healthcheck.ps1"
