#!/usr/bin/env bash
# LabelSure Phase 3 — Idempotent local/Linux setup script.
# Preserves any existing .env credentials; never prints secrets.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "=== LabelSure Setup ==="
for cmd in git docker python3 node npm; do
  if command -v "$cmd" >/dev/null 2>&1; then
    echo "[ok] $cmd: $(command -v "$cmd")"
  else
    echo "[missing] $cmd"
  fi
done

if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  echo "[ok] Docker daemon is reachable."
  docker compose version
else
  echo "[warn] Docker daemon unavailable. Native Python/Node fallback mode will be used."
fi

if [ ! -f .env ]; then
  if [ ! -f .env.example ]; then
    echo "[error] .env.example is missing." >&2
    exit 1
  fi
  umask 077
  rand_hex() { python3 -c "import secrets; print(secrets.token_hex($1))"; }
  PG_PW="$(rand_hex 20)"
  MINIO_USER="lsadmin_$(rand_hex 4)"
  MINIO_PW="$(rand_hex 20)"
  SESS_SEC="$(rand_hex 32)"
  cat > .env <<EOF
# Auto-generated isolated local development environment (never commit).
VITE_API_BASE_URL=
APP_ENV=development
APP_ORIGIN=http://localhost:3000
ALLOWED_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
COOKIE_SECURE=false
SESSION_SECRET=${SESS_SEC}
LABELSURE_DEMO=1
LABELSURE_WORKER=0
DATABASE_URL=postgresql+psycopg://labelsure:${PG_PW}@db:5432/labelsure
POSTGRES_PASSWORD=${PG_PW}
MINIO_ENDPOINT=objects:9000
MINIO_BUCKET=labelsure
MINIO_SECURE=false
MINIO_TLS=false
MINIO_ROOT_USER=${MINIO_USER}
MINIO_ROOT_PASSWORD=${MINIO_PW}
MINIO_ACCESS_KEY=${MINIO_USER}
MINIO_SECRET_KEY=${MINIO_PW}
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
EOF
  chmod 600 .env
  echo "[ok] Created private .env with random local development credentials (mode 600)."
else
  echo "[ok] Existing .env preserved untouched."
fi

if command -v docker >/dev/null 2>&1; then
  docker compose config --quiet
  echo "[ok] docker compose config validated."
fi

if [ "${SETUP_NATIVE:-0}" = "1" ]; then
  if [ ! -d .venv ]; then
    python3 -m venv .venv
  fi
  .venv/bin/pip install --upgrade pip -q
  .venv/bin/pip install -r requirements.txt -q
  npm ci --no-audit --no-fund
  npm --prefix frontend ci --no-audit --no-fund
  echo "[ok] Native .venv and npm dependencies installed."
else
  echo "[info] Pass SETUP_NATIVE=1 to also provision local .venv and node_modules."
fi

echo "Setup complete. Next: bash scripts/start.sh"
