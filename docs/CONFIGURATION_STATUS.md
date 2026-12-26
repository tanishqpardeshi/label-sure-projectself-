# LabelSure Configuration Status (Phase 3)

Status of every environment variable used across **Vite frontend**, **Python/FastAPI + Docker Compose**, **Node/Express preview host**, and **feature gates**. **Zero secret values are recorded here.**

## Environment File Hygiene

- **`.env`**: Auto-generated for isolated local development on this VM (`chmod 600`, verified gitignored via `git check-ignore -q .env`). Contains random credentials for the isolated Docker Compose PostgreSQL 16 and MinIO volumes. Existing configured `.env` files are never overwritten by `scripts/setup.sh` or `scripts/setup.ps1`.
- **`.env.example`**: Sanitized template with empty placeholders only.
- **Empty-value hardening**: Fixed `os.getenv(...)` handling across `backend/config.py`, `backend/core.py`, `backend/storage.py`, `backend/vision.py`, `backend/main.py`, `backend/pdf.py`, `backend/operations.py`, and `backend/special.py` so blank `KEY=` lines from `.env.example` safely fall back to defaults instead of crashing (`ValueError` / `ArgumentError`).
- **Fail-closed production**: `backend/core.py` now rejects silent SQLite fallback at import time when `APP_ENV=production` and `DATABASE_URL` is not PostgreSQL; `backend/config.py` validates `MINIO_ENDPOINT` rejects `http://` / `https://` schemes.

## Variable Matrix (Names & State Only)

| Variable | Layer | Local Compose `.env` | Required in Prod | Notes |
|---|---|---|---|---|
| `VITE_API_BASE_URL` | Frontend | Blank (same-origin `/api`) | Optional | Public URL only; **never put secrets in `VITE_*`**. |
| `APP_ENV` | Shared | `development` | Required (`production`) | Triggers fail-closed validation in `production`. |
| `APP_ORIGIN` | Shared | `http://localhost:3000` | Required (HTTPS) | Exact public origin without trailing slash. |
| `ALLOWED_ORIGINS` | FastAPI | `http://localhost:3000,http://127.0.0.1:3000` | Required (HTTPS) | Comma-separated origin allowlist. |
| `COOKIE_SECURE` | Shared | `false` | Required (`true`) | Set `true` behind HTTPS ingress. |
| `SESSION_SECRET` | Shared | Random 64-hex (set locally) | Required (≥32 chars) | Generated locally by `scripts/setup.*`. |
| `SESSION_TTL_SECONDS` | Node host | Unset (dev default 12h) | Optional (`1–86400`) | Used in Node production mode. |
| `LABELSURE_DEMO` | Shared | `1` (isolated dev demo) | Required (`0`) | Enables synthetic demo role login only. |
| `LABELSURE_WORKER` | FastAPI | `0` (dedicated worker container) | `0` with worker svc | Prevents duplicate in-process worker thread. |
| `LABELSURE_DATA` | FastAPI | `/data` (container) | Optional | Private local directory for SQLite/files fallback. |
| `DATABASE_URL` | FastAPI / Worker | PostgreSQL URL (`db:5432`, set locally) | Required (PostgreSQL + TLS) | Uses `postgresql+psycopg://...`. |
| `POSTGRES_PASSWORD` | Compose `db` | Random 40-hex (set locally) | Required | Matched to `DATABASE_URL`. |
| `MINIO_ENDPOINT` | FastAPI / Worker | `objects:9000` | Required | `host:port` without scheme. |
| `MINIO_BUCKET` | FastAPI / Worker | `labelsure` | Required | Private bucket initialized automatically. |
| `MINIO_SECURE` / `MINIO_TLS` | FastAPI / Worker | `false` (private Docker network) | Required (`true`) | `MINIO_SECURE` takes precedence over `MINIO_TLS`. |
| `MINIO_ROOT_USER` / `MINIO_ACCESS_KEY` | Compose / Backend | Random local user (set locally) | Required | Matched automatically by `scripts/setup.*`. |
| `MINIO_ROOT_PASSWORD` / `MINIO_SECRET_KEY` | Compose / Backend | Random 40-hex (set locally) | Required | Matched automatically by `scripts/setup.*`. |
| `MINIO_IMAGE` | Compose `objects` | Default pinned Chainguard digest | Optional | Overrides `cgr.dev/chainguard/minio@sha256:74cc9f66...` (Docker Hub `minio/minio` & anonymous `quay.io/minio/minio` were discontinued). |
| `LABELSURE_PORT` / `MINIO_CONSOLE_PORT` | Compose ports | Default `3000` / `9001` | Optional | Bound to `127.0.0.1`. |
| `OCR_ENGINE` | OCR worker | `tesseract` | Required | `tesseract` (verified) or `paddle` (opt-in). |
| `OCR_LANGUAGES` | OCR worker | `eng+hin` | Optional | Bundled `eng.traineddata` + `hin.traineddata`. |
| `OCR_PADDLE_LANG` | OCR worker | Unset | Optional | Explicit Paddle language override. |
| `INSTALL_PADDLE` | Docker build arg | `0` | Optional | Set `1` to install `requirements-paddle.txt`. |
| `PADDLE_MODEL_DIR` | OCR worker | Blank | Required for Paddle | Must contain `det/`, `rec/`, `cls/` `inference.pdmodel`. |
| `NOTO_FONT_DIR` | FastAPI PDF | Default `/usr/share/fonts/truetype/noto` | Optional | Checked live by `/health` and `/api/readiness`. |
| `OMP_THREAD_LIMIT` | Tesseract | Set to `1` per subprocess | Optional | Prevents CPU oversubscription. |
| `MAX_IMAGES` / `MAX_IMAGES_PER_ANALYSIS` | Shared | `6` | Optional | Provisional limit (TBD-03). |
| `MAX_IMAGE_BYTES` / `MAX_UPLOAD_MB` | Shared | `10485760` (10 MiB) | Optional | Provisional limit (TBD-03). |
| `MAX_PIXELS` | Shared | `25000000` (25 MP) | Optional | Decompression bomb protection. |
| `REGION_MIN_COUNT` | Analytics | `5` | Optional | Minimum aggregate suppression threshold. |
| `COMPLAINT_ROUTES` / `COMPLAINT_ESCALATIONS` | Complaints | Unset | Optional for live desk | JSON mapping of state to provisioned account email. |
| `OIDC_ISSUER` / `OIDC_CLIENT_ID` / `OIDC_CLIENT_SECRET` / `OIDC_REDIRECT_URI` | FastAPI OIDC | Unset | Optional | Enterprise SSO only (`LABELSURE_DEMO=0`, HTTPS). |
| `GEMINI_API_KEY` | Optional only | Blank | **Not required** | Unused by local OCR, login, DB, storage, rules, or PDF. |
| `NODE_ENV` / `PORT` / `LABELSURE_STORAGE` / `LABELSURE_NODE_DATA` / `LABELSURE_PYTHON` | Node preview | Unset (dev defaults) | Node prod only | Compatibility preview runtime only. |
| `S3_ENDPOINT` / `S3_BUCKET` / `S3_ACCESS_KEY` / `S3_SECRET_KEY` / `S3_REGION` | Node `postgres-s3` | Unset | Node prod only | Not used by FastAPI/Docker stack. |
| `ENABLE_LEGAL_PACKS` / `ENABLE_PRODUCT_LOOKUP` / `ENABLE_MARKETPLACE` / `ENABLE_NUTRITION_SCORE` / `ENABLE_SCALE` | Feature gates | Off | Remain off | Blocked on legal review, partner APIs, rubric, hardware. |

## Consolidated Missing External / Production Variables (No Values)

Only needed when moving beyond isolated local development:
- **Production HTTPS / Auth**: `APP_ENV=production`, `LABELSURE_DEMO=0`, `COOKIE_SECURE=true`, `APP_ORIGIN`, `ALLOWED_ORIGINS`, `SESSION_SECRET` (≥32 chars), and optional `OIDC_*`.
- **Production TLS DB / Object Storage**: TLS `DATABASE_URL` (`sslmode=verify-full`), TLS `MINIO_ENDPOINT` + `MINIO_SECURE=true` + least-privilege `MINIO_ACCESS_KEY`/`MINIO_SECRET_KEY`.
- **Optional PaddleOCR**: `INSTALL_PADDLE=1`, `OCR_ENGINE=paddle`, `PADDLE_MODEL_DIR`.
- **Optional Complaint Routing**: `COMPLAINT_ROUTES`, `COMPLAINT_ESCALATIONS`.
- **No Gemini / cloud AI key required.**
