# LabelSure — Stop Docker Compose services WITHOUT deleting persistent volumes.
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

docker compose down
if ($LASTEXITCODE -ne 0) { throw 'docker compose down failed.' }
Write-Host '[ok] Services stopped. Persistent volumes (database, bucket, data) were preserved.'
