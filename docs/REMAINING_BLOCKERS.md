# LabelSure Remaining Blockers (Updated Phase 3)

## 1. Resolved in Phase 3 (Previously Blocked in AI Studio Preview)

- ~~Missing Python backend packages, `tesseract`, `reportlab`, Noto fonts, `pytest`, `ruff`~~ → **Resolved** (verified in both Docker `labelsure:local`/`labelsure:test` and host `.venv`).
- ~~Missing Docker CLI, PostgreSQL 16, and MinIO instances~~ → **Resolved** (Docker Compose stack runs healthy with Chainguard MinIO pinned by digest).
- ~~`tests/node/ocr.test.ts` failures (3/6)~~ → **Resolved** (`6/6` passing with real Tesseract + Pillow).
- ~~`tests/node/http.test.ts` & `resilience.test.ts` & `npm run check:server`~~ → **Resolved** (`24/24` Node tests passing).
- ~~`npm ci` lockfile mismatch (`tsx@4.23.16`) & `Admin.tsx` TS2554~~ → **Resolved**.
- ~~`.dockerignore` missing `requirements-paddle.txt` & Docker `test` stage discrepancy~~ → **Resolved**.
- ~~PaddleOCR runtime inference & Python 3.12 `setuptools` dependency~~ → **Resolved in Phase 4** (live PP-OCRv4 `en`, `devanagari`, and `hybrid` inference verified in `.venv-paddle` using `scripts/setup_ocr_models.{sh,ps1}`; ~2.7 GiB RSS, so kept opt-in).
- ~~Synthetic `250 6` / `0 ६` OCR unit misses on `crackers.jpg`, `Zero-Quantity`, and `Assam Tea`~~ → **Resolved in Phase 4** via real pixel `--psm 7` crop re-OCR (`33/33` `samples/`, `23/23` unseen synthetic E2E).

- ~~Unmounted legacy `frontend/src/Admin.tsx` & dropped `f716b2b` UI/server regressions~~ → **Resolved during CI Repair** (`Admin.tsx` mounted in `main.tsx`, `adminRoutes` restored in `server.ts`, `Login.tsx` a11y/validation, `Intake.tsx`/`server.ts` idempotent `request_id`, `Special.tsx`/`server.ts` complaint context, `data.ts`/`Account.tsx` timeout + `204` notice, `Report.tsx` `Retry PDF`/`JSON` timeout).
- ~~GitHub Actions CI failures (`ENABLE_DEMO_ACCOUNTS`, browser selectors, confidentiality scan)~~ → **Resolved**; PR #2 (`1bd0e2f`), PR #3 (`1a074b0`), and PR #4 (`e2efa6d`) merged into protected `main`.
- ~~FastAPI `/api/users`, `/api/audit`, `/api/privacy` parity gap~~ → **Resolved in Phase 5.6** (`backend/admin_api.py`, `tests/test_admin_api.py` `4/4`, live PG/MinIO/Playwright verified; pending PR review).

## 2. Legal & Domain Review Blockers (`BLOCKED_LEGAL`)

| Blocker | Affected IDs | Required Action |
|---|---|---|
| No approved, effective-dated legal rule pack | `LS-16`, `LS-22`, `LS-49`, `R-01`–`R-10`, `R-12` | Qualified legal review of all **45 pending rows** in `docs/LEGAL_REVIEW.csv` (`43` `SOURCE_VERIFIED`, `2` `SOURCE_IDENTIFIED`: `PC-04` and `KL-01`; `0` `APPROVED`, `0` `ACTIVE`). Keep `DEMO RULES` and Draft Sandbox separate. |
| Missing approved nutrition scoring rubric | `LS-47`, `LS-48` | Approve versioned scoring methodology before setting `ENABLE_NUTRITION_SCORE=1`. |
| Unapproved USP rounding / tolerance rule | `R-04` | Legal/domain sign-off on draft `R-04` (`backend/compliance.py` & `backend/engine_candidates.py`) before enabling. |
| Unapproved MPE / sampling tolerance | `LS-51`, `R-13` | Approve statutory sampling/tolerance method. |

## 3. External Credentials, Models, Datasets & Hardware Blockers

| Blocker | Affected IDs | Required Action |
|---|---|---|
| Real commercial package photograph corpus (`0/50` products) | `LS-08`, `LS-09`, `TBD-04` | Collect authorized real-world photos (`50` products / `~150` package-side photos) to validate production accuracy and fit confidence calibration (`MIN_CALIBRATION_SAMPLES = 30`). |
| Literal `₹` glyph OCR on `unit_price` lines (`=` / `रे`) | `LS-08`, `R-04` | NCC rupee glyph recheck in `backend/vision.py` currently covers `mrp` only; literal `Unit price: ₹ 0.50/g` safely stays `Unverified` (while `Rs. 0.50/g` parses cleanly). Extend to `unit_price` only after paired real-photo validation. |
| Dedicated RAM for opt-in PaddleOCR / Hybrid worker (`521–928 MB` rec-only; `~4.1–5.2 GiB` full) | `LS-08` (Hybrid option) | Allocate `>= 1.5 GiB` RAM per rec-only hybrid worker and mount staged PP-OCRv4 models read-only at `/models/paddle` before enabling `OCR_ENGINE=hybrid`. |
| Authorized barcode / GTIN product catalogue API | `LS-40` | Provide licensed API adapter & credentials before setting `ENABLE_PRODUCT_LOOKUP=1`. |
| Live marketplace partner API & webhook contract | `LS-42`, `LS-43` | Provide partner credentials & sandbox contract before setting `ENABLE_MARKETPLACE=1`. |
| Calibrated IoT weighing device & driver | `LS-50`, `LS-51`, `R-13` | Provide certified hardware interface before setting `ENABLE_SCALE=1`. |
| Physical reference scale / packaging dimensions | `LS-52`, `R-11` | Millimetre font height cannot be derived from uncalibrated pixels alone. |
| Additional Indian script datasets/models (`tam`, `ben`, `tel`) | `LS-39` | Collect benchmarked datasets and stage trained models (`TBD-02`). |
| Email/SMS provider & live complaint desk routing | `LS-55`, `LS-56` | Configure SMTP/SMS adapter, `COMPLAINT_ROUTES`, `COMPLAINT_ESCALATIONS`, and authorized NCH integration if required. |
| Production TLS ingress, OIDC, OpenTelemetry/SigNoz & backup drill | `LS-37`, Stage 6.14 | Provision HTTPS reverse proxy, TLS `DATABASE_URL` (`sslmode=verify-full`), TLS `MINIO_SECURE=true`, `OIDC_*`, SigNoz collector, and rehearse `pg_dump`/`pg_restore` + MinIO recovery. |
| Historical Git commits contain pre-cleanup docs/assets | Confidentiality policy | Current HEADs pass `tests/node/confidentiality.py` with **0 matches**. Prior commit `f716b2b` and earlier commits still retain pre-cleanup files in immutable Git history; no history rewrite performed without explicit owner authorization. |

## 4. Environment Notes

- Built-in remote browser webview proxy returned a synthetic `403` (empty non-JSON body) on `POST /api/demo`; real headless Chromium (Playwright), `curl`, and `httpx` all pass against `http://127.0.0.1:3000`.
- `minio/minio` on Docker Hub and anonymous `quay.io/minio/minio` pulls were discontinued; `compose.yaml` uses public non-root Chainguard MinIO pinned by digest (`MINIO_IMAGE` override available).
- `GEMINI_API_KEY` is **NOT** required for OCR, auth, rules, DB, storage, or PDF.
- Default branch is now protected **`main`** (`e2efa6d`, PR #2/#3/#4 merged); `feature/phase-5-6-fastapi-parity` PR awaits final review before merge.
