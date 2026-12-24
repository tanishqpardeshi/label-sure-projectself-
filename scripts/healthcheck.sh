#!/usr/bin/env bash
# LabelSure — Safe non-sensitive health and readiness check.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PORT="${LABELSURE_PORT:-3000}"
URL="${BASE_URL:-http://127.0.0.1:${PORT}}/health"

if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  echo "=== Compose Services ==="
  docker compose ps || true
fi

echo "=== Health Probe: ${URL} ==="
python3 - <<PY
import json, sys, urllib.request, urllib.error
url = "${URL}"
try:
    with urllib.request.urlopen(url, timeout=6) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        print(f"HTTP {resp.status}")
        print(json.dumps(data, indent=2))
        if data.get("database") == "unavailable":
            sys.exit(1)
except urllib.error.HTTPError as exc:
    print(f"HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')}")
    sys.exit(1)
except Exception as exc:
    print(f"Unavailable: {type(exc).__name__}")
    sys.exit(1)
PY
