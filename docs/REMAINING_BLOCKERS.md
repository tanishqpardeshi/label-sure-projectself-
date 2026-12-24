# LabelSure Remaining Blockers

Consolidated list of blockers that cannot be resolved inside the AI Studio Node preview container alone.

## 1. Preview Container Environment Blockers

| Blocker | Affected Features | Impact | Resolution |
|---|---|---|---|
| Missing Python backend packages (`fastapi`, `sqlalchemy`, `alembic`, `pydantic`, `psycopg`, `minio`, `pillow`, `reportlab`, `pytest`, `ruff`) | Full FastAPI runtime, real OCR, ReportLab PDF, Alembic migrations, `pytest` suite | AI Studio preview uses the Node compatibility host; `tests/node/ocr.test.ts` fails real Tesseract/PIL assertions; normal uploads honestly return `"OCR unavailable"`. | Run `docker compose up --build` locally/staging using `docs/LOCAL_SETUP.md`. |
| Missing `tesseract` binary & `paddleocr` / `paddlepaddle` | `LS-08` real OCR, `tests/node/ocr.test.ts`, unseen image scans | Normal uploaded photos cannot run OCR inside AI Studio preview. | Run inside `Dockerfile` (includes `tesseract-ocr` + bundled `eng`/`hin`) or opt-in `INSTALL_PADDLE=1` with `PADDLE_MODEL_DIR`. |
| Missing `docker` CLI, PostgreSQL, and MinIO instances | `LS-35`, `LS-41`, live DB/storage tests (`tests/smoke.py`, `tests/service_profile.py`) | Preview stores state in local atomic checkpoint (`.local/node`). Live Postgres+MinIO persistence and multi-worker fencing remain unverified here. | Run `docker compose up --build` and execute `tests/smoke.py`. |

## 2. Legal & Domain Review Blockers (`BLOCKED_LEGAL`)

| Blocker | Affected IDs | Required Action |
|---|---|---|
| No approved, effective-dated legal rule pack | `LS-16`, `LS-22`, `LS-49`, `R-01`–`R-10`, `R-12` | Complete qualified legal review of all 45 rows in `docs/LEGAL_REVIEW.csv` (gazette citation, effective dates, exceptions, reviewer sign-off, positive/negative/uncertainty fixtures). Keep `DEMO RULES` separate. |
| Missing approved nutrition scoring rubric | `LS-47`, `LS-48` | Approve versioned scoring methodology before setting `ENABLE_NUTRITION_SCORE=1`. |
| Unapproved USP rounding / tolerance rule | `R-04` | Legal/domain sign-off on `backend/engine_candidates.py` (`evaluate_usp_candidate`) before enabling. |
| Unapproved MPE / sampling tolerance | `LS-51`, `R-13` | Approve statutory sampling/tolerance method. |

## 3. External Credentials & Hardware Blockers

| Blocker | Affected IDs | Required Action |
|---|---|---|
| Authorized barcode / GTIN product catalogue API | `LS-40` | Provide licensed API adapter & credentials before setting `ENABLE_PRODUCT_LOOKUP=1`. |
| Live marketplace partner API & webhook contract | `LS-42`, `LS-43` | Provide partner credentials & sandbox contract before setting `ENABLE_MARKETPLACE=1`. |
| Calibrated IoT weighing device & driver | `LS-50`, `LS-51`, `R-13` | Provide certified hardware interface before setting `ENABLE_SCALE=1`. |
| Physical reference scale / packaging dimensions | `LS-52`, `R-11` | Millimetre font height cannot be derived from uncalibrated pixels alone. |
| Additional Indian script datasets/models (`tam`, `ben`, `tel`) | `LS-39` | Collect benchmarked datasets and stage trained models (TBD-02). |
| Email/SMS provider & live complaint desk routing | `LS-55`, `LS-56` | Configure SMTP/SMS adapter, `COMPLAINT_ROUTES`, `COMPLAINT_ESCALATIONS`, and authorized NCH integration if required. |
| Enterprise OIDC & TLS ingress | `LS-37` | Configure HTTPS reverse proxy, `OIDC_*`, and `SESSION_SECRET`. |

## 4. Consolidated Missing Environment Variable Names (No Values)

Only needed when running outside AI Studio's local demo preview (details in `docs/environment.md`):
- **Production/Compose DB & storage:** `DATABASE_URL`, `POSTGRES_PASSWORD`, `MINIO_ENDPOINT`, `MINIO_BUCKET`, `MINIO_SECURE` (or `MINIO_TLS`), `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD` (or `S3_*` for Node `postgres-s3`).
- **Production auth & origin:** `APP_ENV=production`, `LABELSURE_DEMO=0`, `COOKIE_SECURE=true`, `SESSION_SECRET` (≥32 chars), `ALLOWED_ORIGINS` / `APP_ORIGIN` (HTTPS).
- **Optional PaddleOCR:** `INSTALL_PADDLE=1`, `OCR_ENGINE=paddle`, `PADDLE_MODEL_DIR`, `OCR_LANGUAGES` / `OCR_PADDLE_LANG`.
- **Optional OIDC / routing:** `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_REDIRECT_URI`, `COMPLAINT_ROUTES`, `COMPLAINT_ESCALATIONS`.
- **Optional `GEMINI_API_KEY`:** NOT required for OCR, rules, PDF, auth, or history.
