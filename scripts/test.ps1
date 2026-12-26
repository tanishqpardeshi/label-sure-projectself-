# LabelSure — Run repeatable verification suites (PowerShell).
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = if (Test-Path .\.venv\Scripts\python.exe) { '.\.venv\Scripts\python.exe' } else { 'python' }

Write-Host '=== Node checks & tests ==='
npm run check; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
npm run lint; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
npm run build; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
npm test; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host '=== Python checks & tests ==='
& $Py -m ruff check backend tests; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $Py -m unittest tests/test_engine_candidates.py; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $Py -m pytest -q; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if ($env:RUN_DOCKER_TESTS -eq '1') {
  Write-Host '=== Docker Compose test profile ==='
  docker compose --profile test run --rm test python -m pytest -q
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  docker compose --profile test run --rm test python tests/smoke.py
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
