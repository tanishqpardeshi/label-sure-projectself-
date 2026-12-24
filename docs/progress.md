# LabelSure Progress Record

Consolidated status against `docs/labelsure-reference.md` (`LS-DEV-001` v1.0) and `docs/feature-matrix.md`.

## Recent Changes

### Turn 1 — AI Studio Node Preview Migration
- Removed `/bun.lock`; installed `tsx` devDependency; updated `package.json` scripts (`dev`, `start`) and `engines.node` (`>=22.0.0`) for Node 22.
- Added pure-Node PNG/JPEG dimension parsing, byte-hashed sample fallback, and pure-Node PDF 1.4 writer in `server/ocr.ts` when Python `PIL`/`pytesseract`/`tesseract` are unavailable.
- Preserved detected upload `media_type` in `server.ts` under `X-Content-Type-Options: nosniff` and disabled HMR in Vite middleware config.

### Turn 2 — LS-DEV-001 Alignment, P0 Hardening & Documentation
- **`frontend/src/api.ts`**: Added `API_BASE` reading optional `VITE_API_BASE_URL` (normalizes trailing `/api` or `/api/v1`) and centralized `apiUrl(path)`.
- **`frontend/src/Login.tsx`, `Intake.tsx`, `Report.tsx`, `Operations.tsx`, `Special.tsx`**: Replaced all remaining hardcoded `/api/...` URLs with `apiUrl(...)`.
- **`frontend/src/Intake.tsx`**: Accepted empty mobile browser `file.type` when filename ends in `.png`/`.jpg`/`.jpeg` (server magic-byte validation remains authoritative).
- **`frontend/src/Report.tsx`**:
  - Upgraded `Exports.download` with `credentials: 'same-origin'`, `401` `session-expired` event dispatch, and server error detail surfacing.
  - Enhanced `Checks` (`LS-32`) with 4-way filter (`All`, `Failed`, `Needs review`, `Unverified`) and deterministic sort by outcome (`Fail` > `Unverified` > `Warning` > `Pass`) then severity (`blocking` > `advisory`).
- **`frontend/src/Workspace.tsx`**: Added exponential backoff polling (up to 8 s) on active jobs and fetch errors.
- **`server.ts`**: Added `expected_digest` conflict check returning `409` on `POST /api/rules/:version/publish` (parity with `backend/review.py`).
- **`.env.example`**: Updated with sanitized empty placeholders grouped across Vite frontend, shared settings, Python/FastAPI + Docker Compose, Node preview host, and feature gates. Zero secret values.
- **Documentation added** (kept under `docs/`, never `public/`): `docs/labelsure-reference.md`, `docs/feature-matrix.md`, `docs/environment.md`, `docs/progress.md`; cross-linked from `docs/HANDOFF.md` and `docs/FEATURE_TRACKER.md`.

## Status Summary (see `docs/feature-matrix.md` for full table)

- **Verified (within local / fixture scope)**: `LS-01`, `LS-02`, `LS-03`, `LS-07`, `LS-10`, `LS-11`, `LS-12`, `LS-13`, `LS-14`, `LS-15`, `LS-18`, `LS-19`, `LS-20`, `LS-21`, `LS-24`, `LS-25`, `LS-26`, `LS-27`, `LS-28`, `LS-29`, `LS-30`, `LS-31`, `LS-32`, `LS-33`, `LS-34`, `LS-35`, `LS-36`, `LS-41`, `LS-44`, `LS-46`, `LS-53`, `LS-56`.
- **Partial**: `LS-04`, `LS-05`, `LS-06`, `LS-08`, `LS-09`, `LS-17`, `LS-22`, `LS-23`, `LS-37`, `LS-38`, `LS-39`, `LS-40`, `LS-42`, `LS-43`, `LS-45`, `LS-48`, `LS-54`, `LS-55`, `LS-57`, plus `R-01`–`R-03`, `R-05`–`R-10`.
- **Missing**: `R-04` (USP rule pending review).
- **Blocked (external dependencies / legal review / hardware)**: `LS-16`, `LS-47`, `LS-49`, `LS-50`, `LS-51`, `LS-52`, `R-11`, `R-12`, `R-13`.
- **Deferred (P2)**: `LS-58`–`LS-63`.

## Verification Log

- **`compile_applet`** (frontend `tsc`, server `tsc`, Vite production build): **Passed**.
- **`lint_applet`** (`eslint` over `frontend/src`, `server.ts`, `server`, `scripts/node-account.ts`, `tests/node`): **Passed**.
- **Feature matrix completeness check**: All 63 `LS-01`–`LS-63` and all 13 `R-01`–`R-13` IDs verified present in `docs/feature-matrix.md`.
- **Node unit tests** (`tests/node/vision.test.ts`, `persistence.test.ts`, `production.test.ts`): **11 / 11 passed**.
- **Node OCR tests** (`tests/node/ocr.test.ts`): **1 / 6 passed, 5 / 6 failed** — expected in this container because `PIL`, `pytesseract`, and `tesseract` are absent, so `server/ocr.ts` uses `sample-fixture-ocr` fallback rather than live Tesseract/PIL crop/rotation/decode.
- **Python suites (`pytest`) & `tests/node/http.test.ts`**: Not runnable end-to-end here without Python imaging deps / PostgreSQL / MinIO.
- **Live HTTP smoke checks** (`http://127.0.0.1:3000` after `restart_dev_server`):
  - `GET /health` → `200` (`{"database":"local","worker":"online"}`)
  - `GET /api/demo` → `200` (`{"enabled":true,"oidc":false}`)
  - CSRF enforcement (`POST /api/demo` without `X-LabelSure: 1` / `Origin`) → `403`
  - Manufacturer demo login → `200`; `POST /api/sample` → `200` (`status: completed`, `outcome: Pass`)
  - `GET /api/analyses/:aid/report.json` → `200 application/json` (`nosniff`)
  - `GET /api/analyses/:aid/report.pdf` → `200 application/pdf` (`%PDF-1.4`, `6774` bytes, `nosniff`)
  - `GET /api/images/:iid` → `200 image/png` (`39237` bytes)
  - Unauthenticated `GET /api/images/:iid`, `/api/analyses/:aid`, `/api/analyses/:aid/report.pdf` → `401`
  - `POST /api/logout` → `200`; subsequent `GET /api/me` → `401`
- **Headless Chromium check** (`playwright-cli`, `1440×900`): Login screen, manufacturer demo sign-in, saved workspace list, and sample report view (including `Filter checkpoints` 4-way toggle `All` / `Failed` / `Needs review` / `Unverified`, evidence crop viewer, `Download PDF`/`JSON`, and `DEMO RULES` disclaimer) rendered cleanly with zero runtime console errors (only expected pre-login `401` on `/api/me`).
- **Secret & bundle leak scan**: `frontend/dist/` contains no private docs or server secret variable names; `frontend/src`, `server.ts`, `server`, `backend/`, `.env.example`, and `docs/` contain no hardcoded secret patterns.

## Consolidated External / Production Setup Requirements (No Values)

Only required when running the full **Python/FastAPI + Docker Compose** stack or **Node `postgres-s3` production** mode (NOT required for the AI Studio local demo preview):
- **Python OCR & PDF runtime**: `PIL`/`Pillow`, `pytesseract`, `tesseract` binary (with `eng`/`hin` traineddata), `reportlab`, and optional `NOTO_FONT_DIR` for Devanagari PDF glyphs; optional `OCR_ENGINE=paddle` + `PADDLE_MODEL_DIR`.
- **Database & private object storage**: `DATABASE_URL`, `POSTGRES_PASSWORD` (Compose), `MINIO_ENDPOINT`, `MINIO_BUCKET`, `MINIO_TLS`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD` (or `S3_ENDPOINT`, `S3_BUCKET`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_REGION` for Node `postgres-s3`).
- **Production auth & origin**: `APP_ORIGIN`, `COOKIE_SECURE=true`, `SESSION_SECRET` (≥32 chars), `LABELSURE_DEMO=0`, and optional `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_REDIRECT_URI`.
- **Domain / external integrations (feature gates remain off)**: Qualified legal rule pack (`ENABLE_LEGAL_PACKS`), authorized product/barcode catalogue (`ENABLE_PRODUCT_LOOKUP`), marketplace partner API (`ENABLE_MARKETPLACE`), approved nutrition scoring rubric (`ENABLE_NUTRITION_SCORE`), calibrated weighing hardware (`ENABLE_SCALE`), live complaint routing (`COMPLAINT_ROUTES`, `COMPLAINT_ESCALATIONS`).

## Exact Next Unfinished Task

1. Run full Python/Tesseract + PostgreSQL + MinIO end-to-end acceptance tests (`python tests/smoke.py` and `tests/service_profile.py`) in an environment with Python imaging deps, PostgreSQL, and MinIO available.
2. Complete qualified legal review of the 45 provisions in `docs/LEGAL_REVIEW.csv` (including `R-04` USP rule) before publishing any non-demo rule pack.
3. Benchmark multilingual OCR (`eng` + `hin`, optional PaddleOCR) and calibrate confidence thresholds (TBD-02 / TBD-04) on a consented real-world label corpus.
