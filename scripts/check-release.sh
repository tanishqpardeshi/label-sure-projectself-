#!/usr/bin/env bash
# Run from a provisioned development checkout with its Python environment active.
set -euo pipefail
cd "$(dirname "$0")/.."
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
unset DATABASE_URL MINIO_ENDPOINT
export LABELSURE_DATA="$scratch" LABELSURE_DEMO=1 COOKIE_SECURE=false
python -m alembic upgrade head
python -m alembic check
python -m ruff check backend tests
python -m pytest -q
(cd frontend && npm run lint && npm run build)
