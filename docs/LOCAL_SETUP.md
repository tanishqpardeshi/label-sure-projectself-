# LabelSure Local Setup Guide (Docker Desktop / Linux / macOS)

Run the full **approved architecture** locally: React frontend (served by FastAPI), Python + FastAPI backend, background worker, PostgreSQL 16, private MinIO object storage, and Tesseract OCR (optional PaddleOCR).

## 1. Prerequisites

- **Docker Desktop** (Windows 10/11 with WSL 2 backend, macOS, or Linux with Docker Engine + Compose v2).
- Optional for local non-Docker Python tests: Python 3.12+, `tesseract-ocr`, and Node.js 22+.

## 2. Configure Environment

Copy `.env.example` to `.env` (`.env` is gitignored — never commit secrets):

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Recommended local-dev values to set inside `.env` (use strong random values for shared/staging deployments):

- `APP_ENV=development`
- `LABELSURE_DEMO=1` *(synthetic demo accounts only; set `0` in production)*
- `COOKIE_SECURE=false` *(HTTPS required in production)*
- `OCR_ENGINE=tesseract` *(default, includes bundled `eng` + `hin` traineddata)*
- `OCR_LANGUAGES=eng+hin`
- `POSTGRES_PASSWORD=<choose-local-password>`
- `MINIO_ROOT_USER=<choose-local-user>`
- `MINIO_ROOT_PASSWORD=<choose-local-password>`
- `MINIO_ACCESS_KEY=<same-as-minio-root-user>`
- `MINIO_SECRET_KEY=<same-as-minio-root-password>`

Optional `GEMINI_API_KEY`: **leave blank**. It is NOT required for OCR, authentication, rule checks, history, or PDF generation.

## 3. Start the Full Stack

```bash
docker compose up --build
```

What starts automatically:
- **`db`**: PostgreSQL 16 with persistent volume `database` and `pg_isready` healthcheck.
- **`objects`**: MinIO private object storage with persistent volume `bucket`, API on internal port `9000`, console on `http://127.0.0.1:9001`, and `/minio/health/live` healthcheck.
- **`web`**: FastAPI + built React UI on `http://127.0.0.1:3000`. Runs `python -m backend.admin init` (Alembic migrations + initial demo rule set) before starting Uvicorn.
- **`worker`**: Background OCR/evaluation worker (`python -m backend.worker`) consuming PostgreSQL jobs and writing evidence to MinIO.

Verify health:

```bash
curl http://127.0.0.1:3000/health
```

Expected non-sensitive output:
- `"backend": "ok"`
- `"database": "postgresql"`
- `"object_storage": "minio"`
- `"ocr_engine": "tesseract"` (or `"paddle"` when configured)
- `"rule_engine": "demo"`
- `"pdf_generation": "reportlab"`
- `"worker": "online"`

## 4. Optional: Enable PaddleOCR (`OCR_ENGINE=paddle`)

PaddleOCR is intentionally opt-in so default Docker builds remain small and offline-safe (workers never download models mid-inspection):

1. Pre-stage PP-OCRv4 `det/`, `rec/`, and `cls/` model directories (each containing `inference.pdmodel`) in a host folder.
2. In `.env`, set:
   - `INSTALL_PADDLE=1`
   - `OCR_ENGINE=paddle`
   - `PADDLE_MODEL_DIR=/models/paddle` *(mount that folder into `web` and `worker` in `compose.yaml`)*
   - `OCR_LANGUAGES=eng+hin` (or `OCR_PADDLE_LANG=en` / `devanagari` override)
3. Rebuild: `docker compose up --build`.

## 5. Database Migrations (Alembic)

Migrations run automatically on container startup via `python -m backend.admin init`. To run manually inside the container:

```bash
docker compose exec web alembic upgrade head
```

Never drop tables or reset existing databases during upgrades.

## 6. Run Test Suites Locally

`tests/` and `pyproject.toml` are kept out of the lean production `runtime` image (`web`/`worker`). Run suites via the isolated Compose `test` profile (with Python, Pillow, Tesseract, ReportLab, PostgreSQL, and MinIO):

```bash
docker compose --profile test build test
docker compose --profile test run --rm --no-deps test python -m pytest -q
docker compose --profile test run --rm --no-deps test python tests/smoke.py
docker compose --profile test run --rm --no-deps test python tests/service_profile.py
docker compose --profile test run --rm --no-deps test python -m unittest tests/test_engine_candidates.py
```

On the host with Node 22+:

```bash
npm run check
npm run lint
npm test
```

## 7. Stopping & Persistence

Stop containers while keeping PostgreSQL and MinIO data volumes intact:

```bash
docker compose down
```

Do **not** pass `-v` unless you intentionally want to wipe local development volumes.
