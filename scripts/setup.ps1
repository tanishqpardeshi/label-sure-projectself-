# LabelSure Phase 3 — Idempotent Windows PowerShell setup script.
# Preserves any existing .env credentials; never prints secrets.
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host '=== LabelSure Setup (PowerShell) ==='
foreach ($cmd in @('git', 'docker', 'python', 'node', 'npm')) {
  $found = Get-Command $cmd -ErrorAction SilentlyContinue
  if ($found) { Write-Host "[ok] $cmd`: $($found.Source)" }
  else { Write-Host "[missing] $cmd" }
}

$dockerReady = $false
if (Get-Command docker -ErrorAction SilentlyContinue) {
  try {
    docker info *> $null
    if ($LASTEXITCODE -eq 0) {
      $dockerReady = $true
      Write-Host '[ok] Docker daemon is reachable.'
      docker compose version
    }
  } catch { }
}
if (-not $dockerReady) {
  Write-Warning 'Docker daemon unavailable. Start Docker Desktop or use native Python/Node fallback.'
}

function New-RandomHex([int]$Bytes) {
  $buf = New-Object byte[] $Bytes
  $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  try { $rng.GetBytes($buf) } finally { $rng.Dispose() }
  return ($buf | ForEach-Object { $_.ToString('x2') }) -join ''
}

if (-not (Test-Path .env)) {
  if (-not (Test-Path .env.example)) { throw '.env.example is missing.' }
  $pgPw = New-RandomHex 20
  $minioUser = 'lsadmin_' + (New-RandomHex 4)
  $minioPw = New-RandomHex 20
  $sessSec = New-RandomHex 32
  @"
# Auto-generated isolated local development environment (never commit).
VITE_API_BASE_URL=
APP_ENV=development
APP_ORIGIN=http://localhost:3000
ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
COOKIE_SECURE=false
SESSION_SECRET=$sessSec
LABELSURE_DEMO=1
LABELSURE_WORKER=0
DATABASE_URL=postgresql+psycopg://labelsure:$pgPw@db:5432/labelsure
POSTGRES_PASSWORD=$pgPw
MINIO_ENDPOINT=objects:9000
MINIO_BUCKET=labelsure
MINIO_SECURE=false
MINIO_TLS=false
MINIO_ROOT_USER=$minioUser
MINIO_ROOT_PASSWORD=$minioPw
MINIO_ACCESS_KEY=$minioUser
MINIO_SECRET_KEY=$minioPw
OCR_ENGINE=tesseract
OCR_LANGUAGES=eng+hin
INSTALL_PADDLE=0
PADDLE_MODEL_DIR=
MAX_IMAGES=6
MAX_IMAGES_PER_ANALYSIS=6
MAX_IMAGE_BYTES=10485760
MAX_PIXELS=25000000
REGION_MIN_COUNT=5
GEMINI_API_KEY=
"@ | Set-Content -Path .env -Encoding UTF8 -NoNewline
  Write-Host '[ok] Created private .env with random local development credentials.'
} else {
  Write-Host '[ok] Existing .env preserved untouched.'
}

if (Get-Command docker -ErrorAction SilentlyContinue) {
  docker compose config --quiet
  if ($LASTEXITCODE -ne 0) { throw 'docker compose config validation failed.' }
  Write-Host '[ok] docker compose config validated.'
}

if ($env:SETUP_NATIVE -eq '1') {
  if (-not (Test-Path .venv)) { python -m venv .venv }
  & .\.venv\Scripts\python.exe -m pip install --upgrade pip -q
  & .\.venv\Scripts\python.exe -m pip install -r requirements.txt -q
  npm ci --no-audit --no-fund
  npm --prefix frontend ci --no-audit --no-fund
  Write-Host '[ok] Native .venv and npm dependencies installed.'
} else {
  Write-Host '[info] Set $env:SETUP_NATIVE="1" to also provision local .venv and node_modules.'
}

Write-Host 'Setup complete. Next: .\scripts\start.ps1'
