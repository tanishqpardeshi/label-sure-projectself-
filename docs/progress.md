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

### Turn 3 — Phase 2 Stabilization, OCR Honesty, Config & Docker
- **`server/ocr.ts` & `server.ts`**:
  - Fixed `canUsePythonVision()` to probe `PIL` + `tesseract` binary (or `paddleocr` when `OCR_ENGINE=paddle`) instead of unused `pytesseract`.
  - **Removed silent `sample-fixture-ocr` fallback from normal upload workflows**; sample recognition now runs only on explicit `POST /api/sample` when `LABELSURE_DEMO=1` and emits a visible report notice.
  - Hardened fallback `prepareImage()` validation (PNG/JPEG trailers, extension match, rotation `0/90/180/270`, dimension swap metadata, crop bounds).
  - Upgraded `/health` and `/api/readiness` to report non-sensitive honest service availability (`backend`, `database`, `object_storage`, `ocr_engine`, `rule_engine`, `pdf_generation`, `worker`).
- **`backend/config.py`** (new): Centralized settings loader + fail-closed production validator supporting `APP_ENV`, `ALLOWED_ORIGINS`, `MINIO_SECURE`, `OCR_LANGUAGES`, `MAX_UPLOAD_MB`, `MAX_IMAGES_PER_ANALYSIS`, and optional `GEMINI_API_KEY` (unused by local OCR/rules/PDF).
- **`backend/vision.py` & `backend/storage.py` & `backend/main.py` & `backend/core.py`**: Added `OCR_LANGUAGES` handling for both Tesseract and PaddleOCR, `engine_status()`, `MINIO_SECURE` alias, `storage.status()`, `storage.presigned_get()`, `ALLOWED_ORIGINS` guard, and multi-service `/health`.
- **`backend/engine_candidates.py` & `tests/test_engine_candidates.py`** (new): Strictly inactive `R-01`–`R-13` definitions and deterministic `R-04` USP math/rounding/`UNVERIFIED` test fixtures (4/4 passing).
- **`requirements-paddle.txt`, `Dockerfile`, `compose.yaml`, `.env.example`**: Added opt-in `INSTALL_PADDLE=0` build arg and updated `compose.yaml` to launch `web`, `worker`, `db` (Postgres 16), and `objects` (MinIO with healthcheck) directly via `docker compose up --build`.
- **Docs added/updated**: `IMPLEMENTATION_AUDIT.md`, `LOCAL_SETUP.md`, `TEST_RESULTS.md`, `REMAINING_BLOCKERS.md`, `DEPLOYMENT_READINESS.md`, updated `feature-matrix.md` (Phase 2 status enum), `environment.md`, `HANDOFF.md`, `FEATURE_TRACKER.md`.

### Turn 4 — Phase 3 Real Backend, Docker, PostgreSQL 16, MinIO, OCR & E2E
- **Docker & Registry**: Fixed `.dockerignore` (added `requirements-paddle.txt`, `tests/**`, `pyproject.toml`, `benchmark.py`, `samples/*.jpg`, `samples/ground_truth.json`), added isolated `test` stage in `Dockerfile` (kept `runtime` lean without `tests/`), switched discontinued Docker Hub/Quay MinIO image to digest-pinned Chainguard MinIO (`wget` healthcheck, non-root UID 65532), added Compose `test` profile & `start_period`, and pinned `numpy>=1.26,<2` in `requirements-paddle.txt`.
- **Config & API**: Hardened blank `.env` variable reads across 8 backend modules; rejected URL scheme in `MINIO_ENDPOINT`; added `safe_summary()`; fail-closed SQLite rejection at import time when `APP_ENV=production`; verified Noto fonts in `_pdf_status()`; added `Backend` & `Database` to `/api/readiness` (FastAPI + Node); returned HTTP `503` from `/health` on DB failure; updated `Account.tsx` readiness badge icon matching.
- **Node/TS & Test Repairs**: Synced `package-lock.json` (`tsx@4.23.16`); fixed `Admin.tsx` `useData` arity (`TS2554`); restored `f532b2e` types/fault isolation in `server/store.ts`, `server/remote.ts`, `server/persistence.ts`, and `server/engine.ts`; sorted imports in `backend/engine_candidates.py`; fixed `_paddle_model` mock signature in `tests/test_vision_ocr.py`.
- **Automation Scripts**: Added `scripts/{setup,start,stop,test,healthcheck}.{sh,ps1}` (preserve `.env` and volumes).
- **Verified**: All 4 Docker services healthy; `alembic check` clean; `tests/smoke.py` & `tests/service_profile.py` PASS; `npm ci`/`check`/`lint`/`build` PASS; `npm test` **24/24** (`ocr.test.ts` 6/6, `http.test.ts` 1/1, `resilience.test.ts` 3/3); `ruff` clean; `unittest` **4/4**; `pytest -q` **161/161** (host & Docker `labelsure:test`); 5-product unseen synthetic OCR benchmark (**21/23**, 0 false Pass); ReportLab PDF (`73,449` B, 5 pages, 4 crops, `₹` + Devanagari); negative scenarios, 5x concurrency, cross-user isolation, `web`/`db`/`objects` restarts; Playwright Chromium (`1440×900` & `360×800`).
- **Docs added**: `PHASE_3_REPORT.md`, `CONFIGURATION_STATUS.md`, `INTEGRATION_TEST_RESULTS.md`, `OCR_BENCHMARK.md`, `DEVELOPMENT_SETUP.md`.

### Turn 5 — Phase 4 Advanced OCR, AI Reliability & Field Extraction
- **PaddleOCR Runtime**: Fixed Python 3.12 missing `setuptools` in `requirements-paddle.txt` (`setuptools>=69,<82`), verified live PP-OCRv4 CPU inference in `.venv-paddle` (`numpy=1.26.4`, `cv2=4.11.0`, `protobuf=7.37.1`, `paddle=2.6.2`, `paddleocr=2.10.0`), staged official Apache-2.0 `det`/`en/rec`/`devanagari/rec`/`cls` models with SHA-256 verification via `scripts/setup_ocr_models.{sh,ps1}`.
- **OCR & Preprocessing**: Added `backend/vision_preprocess.py` (fixed 1px Laplacian border artifact, glare patch check, guarded `MedianFilter(3)`, projection deskew with inverse box mapping, optional OpenCV perspective, clean crop upscaling), `backend/vision_multi.py` (8 panel labels, SHA-256 + dHash duplicates, quality ranking, missing-panel prompts, variant conflict alerts), and upgraded `backend/vision.py` (`tesseract`/`paddle`/`hybrid`, real pixel `--psm 7` crop re-OCR, conflict preservation, structured line metadata).
- **Extraction, Calibration & Datasets**: Upgraded `backend/vision_fields.py` (explicit-label expansion, multipack math, promo `TypeError` bug fix, non-destructive unit/`O`-`0`/decimal-comma/multi-price/date-ambiguity flags), added `backend/calibration.py` (`0.85` default unchanged, `MIN_CALIBRATION_SAMPLES=30` guard), `backend/dataset.py` + `datasets/` templates/schema, and `benchmarks/ocr_benchmark.py`.
- **UI & Docker**: Added `Left/Right/Top/Bottom` panel options (`Intake.tsx`), OCR provenance / low-confidence / image quality readout (`Report.tsx`, `api.ts`), optional hybrid/per-script Paddle env vars (`compose.yaml`), and sanitized `datasets/` templates inside `Dockerfile` `test` stage only.
- **Verified**: `samples/` `32/33` → **`33/33`** (`tesseract_improved` & `hybrid`); `phase4_regression_synthetic` `44/56` → `47/56` (`tesseract_improved`) / **`48/56`** (`hybrid`); `tests/e2e_phase3.py --skip-restart` `21/23` → **`23/23`** (`1.04 s` mean, `Zero-Quantity` `Fail`, `Assam Tea` `Warning`); `npm test` **24/24** (`screening.test.ts` **33/33**); `ruff` clean; `unittest` **4/4**; `pytest -q` **200/200** (host & Docker `labelsure:test`).
- **Docs added/updated**: `PHASE_4_REPORT.md`, `OCR_ARCHITECTURE.md`, `OCR_MODEL_SETUP.md`, `OCR_CALIBRATION.md`, `DATASET_GUIDE.md`, `FIELD_EXTRACTION.md`, `KNOWN_OCR_LIMITATIONS.md`, `OCR_BENCHMARK.md`, `INTEGRATION_TEST_RESULTS.md`, `feature-matrix.md`, `progress.md`, `HANDOFF.md`, `REMAINING_BLOCKERS.md`.

### Turn 5b — Phase 4 `LabelSure_Synthetic_v1` Dataset Integration (`SYNTHETIC`)
- Validated all 150 images (1200×900 JPEGs, `0` missing, `0` SHA-256 mismatches, `0` split overlap) across `30` dev / `10` cal / `10` held-out test SKUs in gitignored `datasets/synthetic/LabelSure_Synthetic_v1/`.
- Added leak-free runner [`tests/e2e_synthetic_dataset.py`](../tests/e2e_synthetic_dataset.py) (opaque `panel_1..3.jpg` filenames, never `/api/sample`) and offline scorer [`benchmarks/score_synthetic_v1.py`](../benchmarks/score_synthetic_v1.py) wrapping unmodified `score.py`.
- Applied generalizable `development`-split fixes (supplemental `--psm 3` boxed-callout merge, `₹` glyph `--psm 7 eng+hin` crop re-check, date-anchor `<0.85` safety cap, date-label regex boundary), confirmed `t=0.85` on `calibration`, and froze at `3bd490320cfcebff34c77f7cfe608eb2cf5b8b82` before running held-out `test` and all 50 SKUs through live FastAPI.
- **Verified (`SYNTHETIC` only):** Live FastAPI & `tesseract_improved` `257/288 (89.24%, 0 FP, 8/8 absent, 4/4 conflict, 259/259 evidence)` (`dev` `151/170`, `cal` `55/59`, held-out `test` `51/59` vs baseline `47/59`); `hybrid` `256/288 (88.89%, 0 FP)`; `paddle_en` `254/288 (88.19%, 9 FP, 4.1–5.2 GiB RSS)`; `paddle_dev` `123/288 (42.71%, 80 FP)`.
- **Reports generated:** `OCR_RESULTS.json`, `OCR_RESULTS.csv`, `OCR_ERROR_ANALYSIS.md`, `OCR_ENGINE_COMPARISON.md`, `PHASE_4_DATASET_REPORT.md`.

### Turn 6 — Phase 4.5 OCR Optimization, Reconciliation & MRP Extraction (`61267ce`)
- **Reconciliation**: Explained `257/288` vs `258/288` (`score.py` last-write-wins vs old CSV `cands[0]` across 5 conflicting/unverified fields incl. `LSX003` batch, `0` FP). Upgraded [`benchmarks/score_synthetic_v1.py`](../benchmarks/score_synthetic_v1.py) to canonical single-source scoring with mutually exclusive outcome buckets and `_assert_consistency()` (**`16` runs / `1,852` CSV rows verified, `0` discrepancies**).
- **MRP, Extraction & Speed**: Added pure-Pillow [`backend/vision_currency.py`](../backend/vision_currency.py) (`₹` + `INR`/`Rs.`/`Rs` NCC), fixed `eng+hin` MRP crop bug, added `--psm 13` 1.5x prefix recovery (`0.84` cap), rejected zero/truncated (`00`) MRP and truncated-date colons (`2027-02-1:`), added Hindi tax-inclusive/offer/phone/`O`/`I`/`S`/`B` guards, multi-line `MRP:`/`Product Name:`, conservative `batch` split recovery (`0.84` cap), selective `_needs_psm3()` (**`64–83%` panels skipped**), and rec-only PaddleOCR (`det=False, cls=False`, peak RSS **`521–928 MB`**, down ~82%).
- **Independent Challenge Dataset**: Created zero-backend-import [`benchmarks/generate_challenge_v2.py`](../benchmarks/generate_challenge_v2.py) (`30` new SKUs / `90` images). `LabelSure_Challenge_v2` (missing-glyph tofu-box neg control): `11/11` rejected (`0` FP). Valid-glyph `LabelSure_Challenge_v2b`: live FastAPI **`168/175 (96.00%)`**, **`mrp=25/27 (92.59%)`**, **`fp=0`**, **`mean=2.88 s`**; `hybrid` rec-only `167/175 (95.43%, cv=156, fp=0, 2.39 s, 928 MB)`.
- **`LabelSure_Synthetic_v1` (re-eval, prev. examined)**: Live FastAPI **`269/288 (93.40%)`**, **`mrp=42/46 (91.30%)`** (was `33/46 = 71.74%`), **`fp=0`**, **`iu=0`**, `legacy=267/288`, `mean=3.82–4.19 s` API (`3.16–3.36 s` direct).
- **Docker Test Stage Fix**: Copied `benchmarks/score_synthetic_v1.py` into `Dockerfile` `test` stage only (production `runtime` stays lean).
- **Docs added/updated**: `PHASE_4_5_REPORT.md`, `BENCHMARK_RECONCILIATION.md`, `MRP_EXTRACTION.md`, `OCR_OPTIMIZATION.md`, `OCR_ENGINE_COMPARISON.md`, `OCR_BENCHMARK.md`, `KNOWN_OCR_LIMITATIONS.md`, `OCR_RESULTS.{json,csv}`, `feature-matrix.md`, `progress.md`, `HANDOFF.md`.

### Turn 7 — Phase 5 Regulatory Compliance Engine, Legal Rule Registry & Sandbox
- **Primary-Source Research & 45-Entry Register**: Updated `docs/LEGAL_REVIEW.csv` (fixed quoting on `EC-01`–`EC-04` URLs) preserving all 45 IDs with separated status columns: **`43/45` `SOURCE_VERIFIED`**, **`2/45` `SOURCE_IDENTIFIED`** (`PC-04`, `KL-01`), **`0` `SOURCE_PENDING`**, **`45/45` `PENDING_HUMAN_REVIEW`**, **`0` `APPROVED`**, **`0` `ACTIVE`**. Zero fabricated reviewer identities or approval dates.
- **Draft Rule Engine & Sandbox**: Added `backend/compliance.py` (`16` controlled operators, all `13` draft families `R-01`–`R-13` with `active=False`, `5`-state `evaluate_applicability()`, `evaluate_sandbox()` with `DRAFT REGULATORY SIMULATION` banner & `Fail`→`Warning` demotion, `35/35` fixtures passing, `R-11` scale & `R-13` hardware guards, `R-12` under separate `FSSAI` framework, zero-rule `"No approved applicable rules"` guard).
- **DB, RBAC API & UI**: Added 5 additive tables via reversible Alembic migration `a9f3e2c1b4d8` (`down_revision=755cb25bbd57`, verified upgrade→downgrade→upgrade + live PostgreSQL 16); added `backend/compliance_api.py` (12 `/api/compliance/*` routes with `maintainer` RBAC, separation of duties, `SOURCE_VERIFIED` approval gate, immutable snapshot preservation), live `/api/readiness` registry counts, `frontend/src/CompliancePanel.tsx`, `Rules.tsx` tab toggle, and `Report.tsx` opt-in `Draft Sandbox` tab; kept `detail()["snapshot"]` immutable alongside top-level `explainability` (`backend/views.py`) and restored `"Excluded checks (non-applicable / exempt)"` (`backend/pdf.py`). Added `!docs/LEGAL_REVIEW.csv` to `.dockerignore` & `Dockerfile` `runtime` stage for container seeding.
- **Verified**: `ruff` clean; `unittest` **4/4**; `npm check/lint/build` clean; `npm test` **24/24**; host & Docker `labelsure:test` `pytest -q` **227/227**; live `tests/smoke.py` PASS; live `tests/e2e_phase3.py --skip-restart` **23/23** (`73,836` B PDF); live PostgreSQL 16 `/api/compliance/*` & RBAC `401`/`403` PASS.
- **Docs added/updated**: `PHASE_5_REPORT.md`, `REGULATORY_SOURCE_REGISTER.md`, `RULE_ENGINE_ARCHITECTURE.md`, `RULE_APPLICABILITY.md`, `REGULATORY_REVIEW_GUIDE.md`, `RULE_TEST_RESULTS.md`, `COMPLIANCE_LIMITATIONS.md`, `LEGAL_REVIEW.csv`, `feature-matrix.md`, `progress.md`, `HANDOFF.md`.

### Turn 8 — GitHub CI Repair & Branch Stabilization (Phase 4.5 / PR #2 & Phase 5 / PR #3)
- **CI Root Causes Fixed on Phase 4.5 (`eacd27b21b463c0c321df15d481cd9e402f41c6b`)**:
  - Replaced obsolete `ENABLE_DEMO_ACCOUNTS="true"` with `LABELSURE_DEMO="1"` in `tests/node/pilot_browser.py` and `tests/node/benchmark.py` (already fixed in `tests/node/browser_suite.py` by `dcfa4d0`); production demo guard unchanged.
  - Updated outdated selectors in `tests/browser.py` and `tests/node/pilot_browser.py`, isolated `BrowserContext` cookies, resolved `CHROMIUM_PATH` or Playwright default in `review_browser.py`/`pilot_browser.py`/`browser.py`.
  - Restored `f716b2b` regressions: `Login.tsx` a11y + `input:invalid` guard, `Report.tsx` `Exports` timeout/`%PDF-` check/`Retry PDF`, `main.tsx` `Admin`/`Audit`/`Privacy` routes + hash preservation, `server.ts` `adminRoutes` mount + complaint context + `createDraft` idempotency, `Special.tsx` optional package details, `data.ts`/`Account.tsx` timeout + `204` notice, `Intake.tsx` `request_id` + matching-hash reload, `tests/node/http.test.ts` `LABELSURE_TEST_PDF_DIR` write.
  - Confidentiality cleanup (without weakening `tests/node/confidentiality.py` or rewriting history): sanitized `README.md`, `docs/PHASE_3_REPORT.md`, `docs/PROJECT_CONTEXT.md`, `docs/feature-matrix.md`, `docs/labelsure-reference.md`; removed unreferenced `public/assets/aistudio/` staging files; randomized synthetic password in `tests/node/http.test.ts`.
- **Phase 4.5 PR #2 GitHub Actions**: **PASSED** (`push` `51791127601`, `pull_request` `51791131934`).
- **Phase 5 Merge & Additional Fix**: Clean zero-conflict merge of `eacd27b` into `feature/phase-5-compliance-engine`; restored missing `'Draft Sandbox'` tab button in `frontend/src/Report.tsx` (verified live desktop + `360px` mobile on FastAPI).
- **Verified on Phase 5**: `npm run lint`, `npm run build`, `ruff` clean, host & Docker `pytest` **227/227**, `npm test` **24/24**, `browser_suite.py` PASS, `pilot_browser.py` PASS, `review_browser.py` PASS, `benchmark.py` `30/30` (`120/120` denials), `confidentiality.py` **0 matches** (`237` tracked, `39` built, `1` PDF, `23` raster images), live `e2e_phase3.py --skip-restart` **23/23** (`73,835` B PDF).
- **Docs added/updated**: `CI_REPAIR_REPORT.md`, `GITHUB_BRANCH_STATUS.md`, `TEST_RESULTS.md`, `DEPLOYMENT_READINESS.md`, `REMAINING_BLOCKERS.md`, `progress.md`, `HANDOFF.md`.

## Exact Next Unfinished Task

1. Owner reviews and merges **PR #2** into `feature/india-regulatory-guidance`, retargets and merges **PR #3**, and optionally creates protected `main` before starting Phase 6.
2. Complete qualified human legal review of all 45 rows in `docs/LEGAL_REVIEW.csv` (`PC-04`, `KL-01`, and pending 2026–2027 dates) before publishing any non-demo rule.
3. Collect authorized real-world commercial package label photos (`50` products / `~150` photos) to validate OCR beyond synthetic fixtures, and add FastAPI parity for `/api/users`, `/api/audit`, `/api/privacy` if desired.
4. Configure production TLS ingress, `DATABASE_URL` (`sslmode=verify-full`), `MINIO_SECURE=true`, OIDC, OpenTelemetry/SigNoz exporter, and rehearse PostgreSQL+MinIO backup/restore.
