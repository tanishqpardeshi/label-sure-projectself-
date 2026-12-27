#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
for item in node tesseract; do
  command -v "$item" >/dev/null || { echo "Missing $item" >&2; exit 1; }
done
for item in .venv/bin/python frontend/dist/index.html node_modules/express/package.json backend/vision_models/{eng,hin}.traineddata; do
  test -f "$item" || { echo "Missing $item. Complete setup before going offline." >&2; exit 1; }
done
.venv/bin/python -c 'import PIL, reportlab, numpy'
unset DATABASE_URL MINIO_ENDPOINT APP_ORIGIN LABELSURE_PYTHON
export NODE_ENV=test LABELSURE_LOOPBACK=1 LABELSURE_DEMO=1 COOKIE_SECURE=false
export LABELSURE_STORAGE=local LABELSURE_NODE_DATA="${REHEARSAL_DIR:-.local/rehearsal}" OCR_ENGINE=tesseract
export PORT="${PORT:-3000}"
exec node server.ts
