#!/usr/bin/env bash
# LabelSure — Run repeatable verification suites (native and optional Docker test profile).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PY="${PYTHON:-python3}"
if [ -x .venv/bin/python ]; then
  PY=".venv/bin/python"
fi

echo "=== Node checks & tests ==="
npm run check
npm run lint
npm run build
npm test

echo "=== Python checks & tests ==="
"$PY" -m ruff check backend tests
"$PY" -m unittest tests/test_engine_candidates.py
"$PY" -m pytest -q

if [ "${RUN_DOCKER_TESTS:-0}" = "1" ]; then
  echo "=== Docker Compose test profile ==="
  docker compose --profile test run --rm test python -m pytest -q
  docker compose --profile test run --rm test python tests/smoke.py
fi
