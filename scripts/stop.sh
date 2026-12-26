#!/usr/bin/env bash
# LabelSure — Stop Docker Compose services WITHOUT deleting persistent volumes.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

docker compose down
echo "[ok] Services stopped. Persistent volumes (database, bucket, data) were preserved."
