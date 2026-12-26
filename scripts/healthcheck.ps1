# LabelSure — Safe non-sensitive health and readiness check (PowerShell).
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Port = if ($env:LABELSURE_PORT) { $env:LABELSURE_PORT } else { '3000' }
$Base = if ($env:BASE_URL) { $env:BASE_URL.TrimEnd('/') } else { "http://127.0.0.1:$Port" }
$Url = "$Base/health"

if (Get-Command docker -ErrorAction SilentlyContinue) {
  try {
    docker info *> $null
    if ($LASTEXITCODE -eq 0) {
      Write-Host '=== Compose Services ==='
      docker compose ps
    }
  } catch { }
}

Write-Host "=== Health Probe: $Url ==="
try {
  $resp = Invoke-RestMethod -Uri $Url -TimeoutSec 6 -Method Get
  $resp | ConvertTo-Json -Depth 4
  if ($resp.database -eq 'unavailable') { exit 1 }
} catch {
  Write-Error "Health probe failed: $($_.Exception.Message)"
  exit 1
}
