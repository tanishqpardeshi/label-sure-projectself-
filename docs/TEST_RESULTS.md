# LabelSure Phase 2 Test Results

Exact results recorded in the AI Studio preview container (Node `v22.24.0`, Python `3.11.2` without third-party Python packages or `tesseract`/`docker`). **No unexecuted test is marked as passed.**

## Executed Test Suites

| Suite / Check | Result | Details |
|---|---|---|
| `compile_applet` (frontend `tsc` + server `tsc` + Vite build) | **PASS** | Clean production build. |
| `lint_applet` (`eslint` across `frontend/src`, `server.ts`, `server`, `scripts/node-account.ts`, `tests/node`) | **PASS** | Zero errors or warnings. |
| `python3 -m py_compile` (all modified/new `backend/*.py` + `tests/test_engine_candidates.py`) | **PASS** | Clean syntax compilation. |
| `python3 -m unittest tests/test_engine_candidates.py` | **4 / 4 PASS** | Defaults/aliases, fail-closed prod validation, all 13 `R-01`–`R-13` strictly inactive, `R-04` USP `PASS`/`WARNING`/`UNVERIFIED` edge cases. |
| `node --test tests/node/vision.test.ts tests/node/persistence.test.ts tests/node/production.test.ts` | **11 / 11 PASS** | Filename-spoof protection, atomic checkpoints, corrupt-store rejection, prod TLS/secret/demo fail-closed checks, stale write conflict, barcode checksum, disabled integration gates. |
| `node --test tests/node/ocr.test.ts` | **3 / 6 PASS, 3 / 6 FAIL** | **Improved from 1/6 → 3/6.** Rotation dimension swap (4), truncated/invalid rotation/invalid crop rejection (5), and missing Python failure (6) **PASS**. Tests 1, 2, 3 honestly fail with `"OCR unavailable in this preview runtime..."` because Python `PIL` + `tesseract`/`paddleocr` are not installed (silent sample fallback removed). |
| Secret & client bundle scan | **PASS** | Zero private docs or server secret var names in `frontend/dist/`; zero hardcoded secret patterns across repo. |

## Not Executed (Environment Limitations)

| Suite / Check | Reason Not Run |
|---|---|
| `tests/node/http.test.ts` | Requires live Python `PIL` + `tesseract` for real OCR upload assertions. |
| Python `pytest` suite (`tests/test_*.py`) | `pytest`, `fastapi`, `sqlalchemy`, `alembic`, `pydantic`, `pillow`, `reportlab`, `psycopg`, `minio` are not installed in this container. |
| `tests/smoke.py` & `tests/service_profile.py` | Requires live PostgreSQL + MinIO + Python runtime. |
| `docker compose up --build` | `docker` CLI is unavailable inside the AI Studio container. |
| Live PaddleOCR / TensorFlow benchmark | Optional `paddleocr` / `paddlepaddle` and `PADDLE_MODEL_DIR` models are not installed. |

## Phase 2 Scenario Verification Matrix (15 Scenarios)

| # | Scenario | Result | Evidence / Blocker |
|---|---|---|---|
| 1 | Upload previously unseen product image | **HONEST FAIL (OCR unavailable)** | Uploaded image submitted through `/api/analyses/:aid/submit` returned `status: failed`, `stage: "OCR failed"` — no fabricated/sample output. Real extraction requires Docker/Python runtime. |
| 2 | Different products yield independent values | **NOT RUN (needs real OCR)** | Blocked on Python OCR binaries in preview. |
| 3 | Multiple sides of same product | **PARTIALLY VERIFIED** | Upload/storage of multiple side panels verified (`POST /api/sample` & draft upload); real multi-side OCR requires Docker/Python runtime. |
| 4 | Blurry image | **NOT RUN (needs real OCR)** | Requires Python `PIL` + OCR engine. |
| 5 | Unsupported file | **VERIFIED** | Truncated/extension-mismatch/invalid-rotation/invalid-crop rejected by `server/ocr.ts` (`ocr.test.ts` #5 PASS); non-image upload rejected cleanly (HTTP `409` on submitted analysis). |
| 6 | Image with missing declarations | **NOT RUN (needs real OCR)** | Requires Python OCR engine. |
| 7 | Verify real OCR evidence | **NOT RUN (needs real OCR)** | Requires Python OCR engine (`tesseract` or `paddleocr`). |
| 8 | Confidence-based review | **VERIFIED (unit/demo)** | `R-04` low-confidence → `UNVERIFIED` (`test_engine_candidates.py`); demo threshold gating active. |
| 9 | Generate and download matching PDF | **PASS (preview fallback)** | `GET /api/analyses/:aid/report.pdf` → `200 application/pdf` (`%PDF-1.4`, `6941` bytes, `nosniff`). Full ReportLab image/Devanagari parity pending Docker run. |
| 10 | Refresh and retrieve saved analysis | **PASS (local checkpoint)** | Verified in browser & API on local preview checkpoint. |
| 11 | Restart services and verify persistence | **PARTIAL** | Local checkpoint tested via `persistence.test.ts`; live PostgreSQL + MinIO restart test pending Docker. |
| 12 | Unauthorized access protection | **PASS** | Unauth → `401`, missing CSRF → `403`, maintainer reading private analysis → `404`, manufacturer reading `/api/readiness` → `403`. |
| 13 | App behavior without optional keys | **PASS** | Runs cleanly with zero `GEMINI_API_KEY` or cloud keys. |
| 14 | No repeated API-key dialogs | **PASS** | Zero API-key prompts in UI. |
| 15 | Sample data cannot contaminate real workflows | **PASS** | Live upload of `samples/front.png` via `/api/analyses/:aid/submit` returned `status: failed` (`OCR unavailable`), while only explicit `POST /api/sample` used sample fixtures with visible notice. |

## Live HTTP Probe Snapshot (`http://127.0.0.1:3000`)

- `GET /health` → `{"backend":"ok","database":"local","object_storage":"local","ocr_engine":"unavailable","rule_engine":"demo","pdf_generation":"node-fallback","worker":"online"}`
- `GET /api/readiness` (maintainer) → `OCR engine: Unavailable`, `PDF generation: node-fallback`, `Rule library: Demo only`
- `POST /api/analyses/:aid/submit` (real upload of `samples/front.png`) → `status: "failed"`, `outcome: ""`, `stage: "OCR failed"`
- `POST /api/sample` (explicit demo) → `status: "completed"`, `outcome: "Pass"`, `notices: ["Demo sample recognition used because real OCR dependencies are unavailable in this runtime."]`, PDF `200 application/pdf` (`6941` bytes)
