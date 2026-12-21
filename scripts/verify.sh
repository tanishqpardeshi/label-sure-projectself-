#!/usr/bin/env bash
# From a provisioned checkout. Playwright runs with the calling Python.
set -euo pipefail
cd "$(dirname "$0")/.."
unset DATABASE_URL MINIO_ENDPOINT LABELSURE_PYTHON APP_ORIGIN
export COOKIE_SECURE=false LABELSURE_STORAGE=local OCR_ENGINE=tesseract
scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
export LABELSURE_TEST_PDF_DIR="$scratch"
npm run lint
npm run build
.venv/bin/python -m ruff check backend tests
.venv/bin/python -m pytest -q
npm test
python tests/node/browser_suite.py
python tests/node/pilot_browser.py
python tests/node/review_browser.py
.venv/bin/python tests/node/benchmark.py
.venv/bin/python tests/node/confidentiality.py "$scratch"
