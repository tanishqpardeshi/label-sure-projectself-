#!/usr/bin/env bash
# LabelSure — Start full Docker Compose stack (web, worker, db, objects).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [ ! -f .env ]; then
  bash scripts/setup.sh
fi

docker compose config --quiet
docker compose up --build -d
docker compose ps
bash scripts/healthcheck.sh || true
