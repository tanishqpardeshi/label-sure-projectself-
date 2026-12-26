# LabelSure Development Setup Guide

Reproducible setup for **Mode A (Docker Compose)**, **Mode B (Native Python + Node)**, and **Mode C (Restricted Cloud)**.

## Mode A — Docker Compose (Recommended, Verified in Phase 3)

Prerequisites: Docker Engine + Docker Compose v2.20+ (daemon reachable).

### Linux / macOS
```bash
bash scripts/setup.sh          # Detects prerequisites, creates private .env if missing (preserves existing), validates Compose
bash scripts/start.sh          # Runs docker compose up --build -d and checks /health
bash scripts/healthcheck.sh    # Prints service status and non-sensitive /health JSON
bash scripts/test.sh           # Runs Node + Python suites (set RUN_DOCKER_TESTS=1 for Docker profile)
bash scripts/stop.sh           # Stops containers via docker compose down (preserves volumes)
```

### Windows PowerShell
```powershell
.\scripts\setup.ps1
.\scripts\start.ps1
.\scripts\healthcheck.ps1
.\scripts\test.ps1             # Set $env:RUN_DOCKER_TESTS="1" to include Docker profile
.\scripts\stop.ps1             # Preserves volumes
```

### Direct Compose Commands
```bash
docker compose config --quiet
docker compose build
docker compose up -d
docker compose ps
```

Services started:
- **`db`**: `postgres:16-bookworm` (`database` volume, `pg_isready` healthcheck).
- **`objects`**: Chainguard MinIO (`cgr.dev/chainguard/minio@sha256:74cc9f66a90356f1313dfdaca8460bf03431d05a7e4fb1d0c1f1c1515758cc8a`, non-root UID 65532, `bucket` volume, `wget` healthcheck on `/minio/health/live`, console on `http://127.0.0.1:9001`). Note: upstream `minio/minio` and anonymous `quay.io/minio/minio` pulls were discontinued in 2025/2026; override via `MINIO_IMAGE` if using a private mirror.
- **`web`**: FastAPI + built React SPA (`target: runtime`, NO `tests/` directory, runs `python -m backend.admin init` Alembic migrations before Uvicorn on `http://127.0.0.1:3000`).
- **`worker`**: Dedicated `python -m backend.worker` container (`LABELSURE_WORKER=0` inside both containers so only `worker` polls jobs).

### Running Tests Against the Docker Stack (Isolated `test` Stage)
`tests/` and `pyproject.toml` are intentionally excluded from the production `runtime` image. Use the Compose `test` profile:
```bash
docker compose --profile test build test
docker compose --profile test run --rm --no-deps test python -m pytest -q
docker compose --profile test run --rm --no-deps test python tests/smoke.py
docker compose --profile test run --rm --no-deps test python tests/service_profile.py
```

For disposable/destructive integration tests, use a separate project name (never run `docker compose down -v` against existing user data):
```bash
docker compose -p labelsure-disposable up --build -d
# ...run tests...
docker compose -p labelsure-disposable down -v
```

### Safe Shutdown (Preserving Data)
```bash
docker compose down
```

## Mode B — Native Execution (Linux / macOS)

Prerequisites: Python 3.12+, Node.js 22+, `tesseract-ocr`, `fonts-noto-core`.
```bash
sudo apt-get update && sudo apt-get install -y --no-install-recommends tesseract-ocr fonts-noto-core
python3 -m venv .venv
.venv/bin/pip install --upgrade pip -r requirements.txt
npm ci
npm --prefix frontend ci
```
Verify:
```bash
npm run check && npm run lint && npm run build && npm test
.venv/bin/python -m ruff check backend tests
.venv/bin/python -m unittest tests/test_engine_candidates.py
.venv/bin/python -m pytest -q
```

## Mode C — Restricted Cloud / AI Studio Preview Host

When Docker, PostgreSQL, MinIO, or Python OCR binaries are unavailable:
- `npm run dev` starts the Node/Express preview compatibility host (`LABELSURE_DEMO=1`) with local atomic checkpoint storage (`.local/node`).
- Real uploads honestly report `"OCR unavailable"` rather than substituting sample fixtures.
- Explicit `POST /api/sample` uses byte-hashed demo fixtures with a visible notice.
- `GET /health` reports `database: "local"`, `object_storage: "local"`, `ocr_engine: "unavailable"`, `pdf_generation: "node-fallback"`.

## Optional: PaddleOCR (`OCR_ENGINE=paddle`)

PaddleOCR is opt-in so slim builds stay fast and offline-safe:
1. Pre-stage PP-OCRv4 `det/`, `rec/`, and `cls/` directories (each with `inference.pdmodel`) in a host folder.
2. In `.env`, set `INSTALL_PADDLE=1`, `OCR_ENGINE=paddle`, and `PADDLE_MODEL_DIR=/models/paddle` (bind-mounted into `web` and `worker`).
3. Rebuild: `docker compose up --build -d`.
4. Note: `requirements-paddle.txt` pins `numpy>=1.26,<2` for `paddlepaddle==2.6.2` compatibility; live runtime inference with pre-staged models remains unverified in this workspace.
