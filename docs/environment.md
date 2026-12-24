# LabelSure Environment Configuration Guide

Every environment variable consumed across the **Vite frontend**, **Node/Express preview host**, **Python/FastAPI backend**, and **Docker Compose** stack is listed below by name only. **Never commit secret values or paste them into chat, client bundles, or `VITE_*` variables.**

Sanitized placeholders live in `/.env.example`.

## Setup Modes

1. **AI Studio Web Preview (Node host)**: Runs `LABELSURE_DEMO=1 tsx server.ts` on `0.0.0.0:3000` with atomic local checkpoint storage (`.local/node`). When Python imaging packages (`PIL`, `pytesseract`, `tesseract`) are absent, `server/ocr.ts` falls back to pure-Node header validation, byte-hashed sample matching, and a pure-Node PDF 1.4 writer. No API key or external database is needed for preview demo mode.
2. **Standalone Python/FastAPI + Docker Compose**: Uses `compose.yaml` (`api`, `worker`, `postgres`, `minio`). Set variables in a local ignored `.env` (copied from `.env.example`) or host secret manager. Restart affected containers/processes after changing any variable.
3. **Separate Frontend Origin**: Only `VITE_API_BASE_URL` is read at frontend build time. Rebuild the frontend (`npm run build`) and restart the preview/static host whenever it changes.

---

## Frontend (Vite Build-Time Public Config)

| Variable | Service | Required | Purpose | Config Location | Restart Required |
|---|---|---|---|---|---|
| `VITE_API_BASE_URL` | Frontend (`frontend/src/api.ts`) | Optional | Public API origin or base path (trailing `/api` or `/api/v1` stripped to avoid duplication). Blank uses same-origin `/api`. **Public only — never secrets.** | Frontend build env / `.env` | Rebuild frontend + restart server |

## Shared Limits, Origin & Session Variables

| Variable | Service | Required | Purpose | Config Location | Restart Required |
|---|---|---|---|---|---|
| `APP_ENV` | Python API (`backend/config.py`) | Optional | `development` or `production` (fails closed in prod for missing security settings) | Server env / `.env` | Restart API & worker |
| `APP_ORIGIN` / `ALLOWED_ORIGINS` | Python API, Node host | Required in prod | Exact public origin URL(s) (comma-separated in `ALLOWED_ORIGINS`), HTTPS required in prod | Server env / `.env` | Restart API / Node host |
| `COOKIE_SECURE` | Python API, Node host | Required in prod | Set `true` over HTTPS (`false` only for local HTTP dev) | Server env / `.env` | Restart API / Node host |
| `SESSION_SECRET` | Python API, Node host | Required in prod | Secret for signing sessions (≥32 random characters in prod) | Server secret store / `.env` | Restart API / Node host |
| `SESSION_TTL_SECONDS` | Node host | Optional | Session lifetime in seconds (`1`–`86400`) | Server env / `.env` | Restart Node host |
| `LABELSURE_DEMO` | Python API, Node host | Optional | Enables synthetic demo identities (`1` only in isolated non-production demos; `0` in prod) | Server env / `.env` | Restart API / Node host |
| `MAX_IMAGES` / `MAX_IMAGES_PER_ANALYSIS` | Python API, Node host | Optional | Max uploaded images per analysis (default `6`) | Server env / `.env` | Restart API / Node host |
| `MAX_IMAGE_BYTES` / `MAX_UPLOAD_MB` | Python API, Node host | Optional | Max upload bytes or MiB per image (default `10 MiB`) | Server env / `.env` | Restart API / Node host |
| `MAX_PIXELS` | Python API, Node host | Optional | Max decoded pixels per image (decompression-bomb guard) | Server env / `.env` | Restart API / Node host |
| `REGION_MIN_COUNT` | Python API, Node host | Optional | Minimum analysis count required before displaying regional aggregate cells | Server env / `.env` | Restart API / Node host |
| `COMPLAINT_ROUTES` | Python API, Node host | Optional | JSON map of complaint category/region to assigned routing desk | Server env / `.env` | Restart API / Node host |
| `COMPLAINT_ESCALATIONS` | Python API, Node host | Optional | JSON configuration for complaint escalation paths | Server env / `.env` | Restart API / Node host |
| `GEMINI_API_KEY` | Optional only | Optional | Unused by local OCR, rules, PDF, auth, or history. Leave blank unless an explicit Gemini integration is added later. | Server secret store only | Restart if added |

## Python / FastAPI Backend & Docker Compose

| Variable | Service | Required | Purpose | Config Location | Restart Required |
|---|---|---|---|---|---|
| `LABELSURE_WORKER` | Python worker | Optional | Worker role/loop enable flag (`compose.yaml` / `backend/worker.py`) | Container / `.env` | Restart worker |
| `LABELSURE_DATA` | Python API, worker | Optional | Local private directory for SQLite/evidence when not using Postgres/MinIO | Container / `.env` | Restart API & worker |
| `DATABASE_URL` | Python API, worker, Alembic | Required for Postgres | PostgreSQL connection URL (with TLS in production, e.g. `sslmode=verify-full`) | Secret store / `.env` | Restart API & worker |
| `POSTGRES_PASSWORD` | Docker Compose `postgres` | Required in Compose | Bootstrap password for PostgreSQL container | Secret store / `.env` | Recreate `postgres` container |
| `MINIO_ENDPOINT` | Python API, worker | Required for MinIO | MinIO/S3 endpoint host or URL | Container / `.env` | Restart API & worker |
| `MINIO_BUCKET` | Python API, worker | Required for MinIO | Private object-storage bucket name for evidence/exports | Container / `.env` | Restart API & worker |
| `MINIO_TLS` / `MINIO_SECURE` | Python API, worker | Optional | Enable HTTPS/TLS to MinIO (`true`/`false`; `MINIO_SECURE` takes precedence over `MINIO_TLS`) | Container / `.env` | Restart API & worker |
| `MINIO_ACCESS_KEY` | Python API, worker | Required for MinIO | Object-storage access key | Secret store / `.env` | Restart API & worker |
| `MINIO_SECRET_KEY` | Python API, worker | Required for MinIO | Object-storage secret key | Secret store / `.env` | Restart API & worker |
| `MINIO_ROOT_USER` | Docker Compose `minio` | Required in Compose | MinIO root admin username | Secret store / `.env` | Recreate `minio` container |
| `MINIO_ROOT_PASSWORD` | Docker Compose `minio` | Required in Compose | MinIO root admin password | Secret store / `.env` | Recreate `minio` container |
| `OCR_ENGINE` | Python worker, Node probe | Optional | Selects OCR adapter (`tesseract` default; `paddle` requires `INSTALL_PADDLE=1` + `PADDLE_MODEL_DIR`) | Container / `.env` | Restart worker |
| `OCR_LANGUAGES` | Python worker | Optional | Configured OCR languages (default `eng+hin`; supports comma or `+` separator) | Container / `.env` | Restart worker |
| `OCR_PADDLE_LANG` | Python worker | Optional | Explicit PaddleOCR model language override (`en`, `devanagari`, etc.) | Container / `.env` | Restart worker |
| `INSTALL_PADDLE` | Docker build arg | Optional | Set `1` to install `requirements-paddle.txt` during `docker compose build` (default `0`) | `.env` / Compose build | Rebuild image |
| `PADDLE_MODEL_DIR` | Python worker | Optional | Directory containing pre-staged PaddleOCR `det`/`rec`/`cls` model files | Container / `.env` | Restart worker |
| `NOTO_FONT_DIR` | Python API / PDF | Optional | Path to Noto fonts for Devanagari/multilingual PDF rendering | Container / `.env` | Restart API |
| `OMP_THREAD_LIMIT` | Python worker / Tesseract | Optional | Caps OpenMP threads per OCR subprocess | Container / `.env` | Restart worker |
| `OIDC_ISSUER` | Python API | Optional | Enterprise OIDC issuer discovery URL | Server env / `.env` | Restart API |
| `OIDC_CLIENT_ID` | Python API | Optional | OIDC client identifier | Server env / `.env` | Restart API |
| `OIDC_CLIENT_SECRET` | Python API | Optional | OIDC client secret | Secret store / `.env` | Restart API |
| `OIDC_REDIRECT_URI` | Python API | Optional | Registered callback URL (`/api/oidc/callback`) | Server env / `.env` | Restart API |

## Node Preview Host (`server.ts`, `server/`)

| Variable | Service | Required | Purpose | Config Location | Restart Required |
|---|---|---|---|---|---|
| `PORT` | Node host | Optional | Listen port (default `3000`) | Runtime env | Restart Node host |
| `NODE_ENV` | Node host | Optional | `development` or `production` (production rejects `local` storage and demo mode) | Runtime env | Restart Node host |
| `LABELSURE_STORAGE` | Node host | Optional | `local` (default dev checkpoint) or `postgres-s3` (required in prod) | Runtime env | Restart Node host |
| `LABELSURE_NODE_DATA` | Node host | Optional | Local checkpoint directory (default `.local/node`) | Runtime env | Restart Node host |
| `LABELSURE_PYTHON` | Node host (`server/ocr.ts`) | Optional | Explicit Python binary path to force `backend/node_vision.py` bridge | Runtime env | Restart Node host |
| `S3_ENDPOINT` | Node host (`server/remote.ts`) | Required for `postgres-s3` | HTTPS S3/MinIO origin | Runtime env / secret store | Restart Node host |
| `S3_BUCKET` | Node host (`server/remote.ts`) | Required for `postgres-s3` | Existing private bucket name | Runtime env | Restart Node host |
| `S3_ACCESS_KEY` | Node host (`server/remote.ts`) | Required for `postgres-s3` | S3/MinIO access key | Secret store | Restart Node host |
| `S3_SECRET_KEY` | Node host (`server/remote.ts`) | Required for `postgres-s3` | S3/MinIO secret key | Secret store | Restart Node host |
| `S3_REGION` | Node host (`server/remote.ts`) | Optional | Bucket region (default `us-east-1`) | Runtime env | Restart Node host |

## Feature Gates (`server/integrations.ts` — All Default Off)

| Variable | Purpose | Requirement Before Enabling |
|---|---|---|
| `ENABLE_LEGAL_PACKS` | Enables approved legal rule packs | Qualified legal review + effective-dated rule pack |
| `ENABLE_PRODUCT_LOOKUP` | Enables live barcode/GTIN catalogue adapter | Authorized provider API credentials + adapter implementation |
| `ENABLE_MARKETPLACE` | Enables live marketplace pre-listing adapter | Authorized marketplace credentials + webhook contract |
| `ENABLE_NUTRITION_SCORE` | Enables nutrition scoring | Versioned, domain-approved scoring rubric |
| `ENABLE_SCALE` | Enables live IoT weighing device ingestion | Calibrated hardware + certified device protocol |

---

## Security & Secret Rules

- Never place database passwords, storage secrets, `SESSION_SECRET`, or OIDC secrets in `VITE_*` variables, client bundles, query strings, logs, or `public/`.
- Do not add `GEMINI_API_KEY`: LabelSure does not use Gemini for OCR, rule checks, or dashboards.
- AI Studio secrets apply only to the AI Studio preview host; configure separately hosted FastAPI/Docker environments independently.
