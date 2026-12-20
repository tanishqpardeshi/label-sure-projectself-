#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
command -v tesseract >/dev/null || { echo 'Install Tesseract 5 first.'; exit 1; }
if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv; fi
.venv/bin/python -m pip install -q -r requirements.txt
(cd frontend && npm ci --no-fund --no-audit && npm run build)
unset DATABASE_URL MINIO_ENDPOINT
export LABELSURE_DATA=.local/demo LABELSURE_DEMO=1 COOKIE_SECURE=false LABELSURE_WORKER=1
exec .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 3000 --no-access-log
