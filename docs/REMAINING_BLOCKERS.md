# LabelSure Remaining Blockers (Updated Phase 3)

## 1. Resolved in Phase 3 (Previously Blocked in AI Studio Preview)

- ~~Missing Python backend packages, `tesseract`, `reportlab`, Noto fonts, `pytest`, `ruff`~~ → **Resolved** (verified in both Docker `labelsure:local`/`labelsure:test` and host `.venv`).
- ~~Missing Docker CLI, PostgreSQL 16, and MinIO instances~~ → **Resolved** (Docker Compose stack runs healthy with Chainguard MinIO pinned by digest).
- ~~`tests/node/ocr.test.ts` failures (3/6)~~ → **Resolved** (`6/6` passing with real Tesseract + Pillow).
- ~~`tests/node/http.test.ts` & `resilience.test.ts` & `npm run check:server`~~ → **Resolved** (`24/24` Node tests passing).
- ~~`npm ci` lockfile mismatch (`tsx@4.23.16`) & `Admin.tsx` TS2554~~ → **Resolved**.
- ~~`.dockerignore` missing `requirements-paddle.txt` & Docker `test` stage discrepancy~~ → **Resolved**.

## 2. Legal & Domain Review Blockers (`BLOCKED_LEGAL`)

| Blocker | Affected IDs | Required Action |
|---|---|---|
| No approved, effective-dated legal rule pack | `LS-16`, `LS-22`, `LS-49`, `R-01`–`R-10`, `R-12` | Complete qualified legal review of all **45 pending rows** in `docs/LEGAL_REVIEW.csv` (gazette citation, effective dates, exceptions, reviewer sign-off, test fixtures). Keep `DEMO RULES` separate. |
| Missing approved nutrition scoring rubric | `LS-47`, `LS-48` | Approve versioned scoring methodology before setting `ENABLE_NUTRITION_SCORE=1`. |
| Unapproved USP rounding / tolerance rule | `R-04` | Legal/domain sign-off on `backend/engine_candidates.py` (`evaluate_usp_candidate`) before enabling. |
| Unapproved MPE / sampling tolerance | `LS-51`, `R-13` | Approve statutory sampling/tolerance method. |

## 3. External Credentials, Models, Datasets & Hardware Blockers

| Blocker | Affected IDs | Required Action |
|---|---|---|
| Pre-staged PP-OCRv4 models (`PADDLE_MODEL_DIR`) & `protobuf` runtime check | `LS-08` (Paddle option) | Stage `det/`, `rec/`, `cls/` `inference.pdmodel` files, set `INSTALL_PADDLE=1`, `OCR_ENGINE=paddle`, `PADDLE_MODEL_DIR`, and benchmark vs Tesseract. |
| Real commercial package photograph corpus | `LS-08`, `LS-09`, `TBD-04` | Collect consented real-world photos (glare, curves, blur, Hindi/mixed scripts) to measure production accuracy and calibrate confidence thresholds. |
| Authorized barcode / GTIN product catalogue API | `LS-40` | Provide licensed API adapter & credentials before setting `ENABLE_PRODUCT_LOOKUP=1`. |
| Live marketplace partner API & webhook contract | `LS-42`, `LS-43` | Provide partner credentials & sandbox contract before setting `ENABLE_MARKETPLACE=1`. |
| Calibrated IoT weighing device & driver | `LS-50`, `LS-51`, `R-13` | Provide certified hardware interface before setting `ENABLE_SCALE=1`. |
| Physical reference scale / packaging dimensions | `LS-52`, `R-11` | Millimetre font height cannot be derived from uncalibrated pixels alone. |
| Additional Indian script datasets/models (`tam`, `ben`, `tel`) | `LS-39` | Collect benchmarked datasets and stage trained models (`TBD-02`). |
| Email/SMS provider & live complaint desk routing | `LS-55`, `LS-56` | Configure SMTP/SMS adapter, `COMPLAINT_ROUTES`, `COMPLAINT_ESCALATIONS`, and authorized NCH integration if required. |
| Production TLS ingress, OIDC, OpenTelemetry/SigNoz & backup drill | `LS-37`, Stage 6.14 | Provision HTTPS reverse proxy, TLS `DATABASE_URL` (`sslmode=verify-full`), TLS `MINIO_SECURE=true`, `OIDC_*`, SigNoz collector, and rehearse `pg_dump`/`pg_restore` + MinIO recovery. |
| Unmounted legacy `frontend/src/Admin.tsx` | Admin UI | Calls `/users`, `/audit`, `/privacy` routes not exposed by current backend; decide whether to wire backend endpoints or remove dead component. |

## 4. Environment Notes

- Built-in remote browser webview proxy returned a synthetic `403` (empty non-JSON body) on `POST /api/demo`; real headless Chromium (Playwright), `curl`, and `httpx` all pass against `http://127.0.0.1:3000`.
- `minio/minio` on Docker Hub and anonymous `quay.io/minio/minio` pulls were discontinued; `compose.yaml` uses public non-root Chainguard MinIO pinned by digest (`MINIO_IMAGE` override available).
- `GEMINI_API_KEY` is **NOT** required for OCR, auth, rules, DB, storage, or PDF.
