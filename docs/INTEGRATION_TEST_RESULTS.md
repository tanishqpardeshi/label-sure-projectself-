# LabelSure Phase 3 Integration Test Results

All results below were executed directly in this Linux VM (Ubuntu 24.04 x86_64, 4 vCPU, 15 GiB RAM, 85 GiB free disk, Docker 29.10.0, Compose v5.8.0, Node v22.23.5, Python 3.12.16). **Zero unexecuted tests are reported as passed.**

## Automated Suite Summary

| Suite / Command | Classification | Exact Counts / Result | Notes |
|---|---|---|---|
| `docker compose config --quiet` (with & without `.env`) | `PASSED` | Exit `0` | Valid Compose schema & variable interpolation |
| `docker compose build` + `--profile test build test` | `PASSED` | `labelsure:local` + `labelsure:test` built | Production image omits `tests/`; verified `test ! -d /app/tests` |
| `docker compose up -d` (`db`, `objects`, `web`, `worker`) | `PASSED` | **4 / 4 healthy** | Postgres 16, Chainguard MinIO (`wget` probe), FastAPI, worker |
| `alembic current` & `alembic check` (in container) | `PASSED` | `755cb25bbd57 (head)` | No new upgrade operations detected |
| `tests/smoke.py` (in `labelsure:test` against live stack) | `PASSED` | `Pass {'Pass': 3, 'Fail': 0, 'Warning': 0, 'Unverified': 0}` | Real Tesseract 5.3.0 `eng+hin`, 5-page ReportLab PDF |
| `tests/service_profile.py` (live PostgreSQL 16 + MinIO) | `PASSED` | 1 / 1 passed | Verified migration rev, 2 original objects, private displays, JSON/PDF match |
| `npm ci` (after syncing `package-lock.json` for `tsx`) | `PASSED` | 314 packages | Also `npm --prefix frontend ci` (175 packages) passed |
| `npm run check` (`frontend` + `server` TypeScript) | `PASSED` | Exit `0` | Fixed `Admin.tsx` `useData` arity + restored `store.ts`/`remote.ts`/`persistence.ts`/`engine.ts` contracts |
| `npm run lint` (ESLint) | `PASSED` | Exit `0` | Zero errors |
| `npm run build` (Vite production build) | `PASSED` | Exit `0` | Clean bundle in `5.16 s` |
| `npm test` (`tests/node/*.test.ts`) | `PASSED` | **24 / 24 passed, 0 failed** | `ocr.test.ts` **6/6** (up from 3/6 in Phase 2), `http.test.ts` **1/1**, `persistence.test.ts` **3/3**, `production.test.ts` **5/5**, `resilience.test.ts` **3/3**, `screening.test.ts` **3/3** (`32/33` exact matches), `vision.test.ts` **3/3** |
| `.venv/bin/python -m ruff check backend tests` | `PASSED` | All checks passed | Fixed `I001` import sort in `backend/engine_candidates.py` |
| `.venv/bin/python -m unittest tests/test_engine_candidates.py` | `PASSED` | **4 / 4 passed, 0 failed** | Config validation & strictly inactive `R-01`–`R-13` + `R-04` USP math |
| `.venv/bin/python -m pytest -q` (host `.venv`) | `PASSED` | **161 / 161 passed, 0 failed** | 2 httpx2 deprecation warnings; fixed `_paddle_model` mock signature in `tests/test_vision_ocr.py` |
| `docker compose --profile test run --rm --no-deps test` (`ruff` + `unittest` + `pytest -q`) | `PASSED` | **161 / 161 passed, 0 failed** | Rebuilt `labelsure:test` rerun `test_vision_ocr.py`: **19 / 19 passed** |
| Live E2E (`tests/e2e_phase3.py` vs live stack) | `PASSED` | All assertions passed | Unseen 5-product synthetic benchmark (`21/23`), PDF, negatives, concurrency, isolation, restarts |
| Playwright headless Chromium (`1440×900` & `360×800`) | `PASSED` | `PLAYWRIGHT_E2E_UI=OK` | Login, workspace, report, evidence image, tabs, readiness check icons, 0 mobile overflow, 0 console errors |
| Built-in `browser` subagent webview probe | `BLOCKED_ENVIRONMENT` | Blocked at demo POST (`403` empty non-JSON body) | Webview proxy blocked `POST /api/demo`; same endpoint returned `200 OK` via `curl`, `httpx`, and Playwright Chromium |
| Live PaddleOCR inference (`OCR_ENGINE=paddle`) | `BLOCKED_EXTERNAL` | Wheel dry-run OK only | Requires pre-staged PP-OCRv4 `det`/`rec`/`cls` models in `PADDLE_MODEL_DIR` |
| Real commercial package photograph accuracy | `BLOCKED_EXTERNAL` | Not executed | No authorized real-world labelled photo corpus provided |
| Legal approval of active rule pack (`docs/LEGAL_REVIEW.csv`) | `BLOCKED_EXTERNAL` | 0 / 45 approved | Requires qualified legal/domain review |
| `tests/node/benchmark.py` / `tests/node/confidentiality.py` / `tests/node/browser_suite.py` | `NOT_EXECUTED` | Deferred to full CI | Core Node/Python/Docker/Playwright checks prioritized |

## Live End-to-End & Negative Scenario Evidence

- **PostgreSQL + MinIO restart persistence**:
  - After `docker compose restart web`: `snapshot_identical: true`, `image_accessible: true`.
  - After `docker compose restart db objects`: `snapshot_identical: true`, `image_accessible: true`.
- **ReportLab PDF (`Masala Oats Pouch`, English + Hindi + `₹`)**:
  - `73,449` bytes, `5` pages, `4` embedded evidence crops.
  - Verified present: analysis ID, product name, `₹` symbol, Devanagari text, `DEMO RULES` watermark, `Preliminary screening` disclaimer, outcome.
  - Verified absent: internal Docker hostnames (`objects:9000`, `db:5432`).
- **Negative scenarios**:
  - Empty submit → HTTP `422`
  - Corrupted PNG → HTTP `422`
  - Unsupported GIF format → HTTP `422`
  - Empty uploaded file → HTTP `422`
  - Missing `X-LabelSure` CSRF header → HTTP `403`
  - Blurry synthetic label → `completed` with outcome `Unverified`
  - Conflicting MRP across panels → `Unverified` + `needs_review: true`
- **Cross-user & role isolation**:
  - Unauthenticated report/image → HTTP `401`
  - `inspector`, `maintainer`, `consumer` reading manufacturer report/PDF/image → HTTP `404`
- **Concurrency**:
  - 5 simultaneous analyses submitted via `ThreadPoolExecutor(5)` → 5 unique IDs, all product names intact, zero cross-contamination.
- **Health & Readiness**:
  - `GET /health` → `200`: `{"backend":"ok","database":"postgresql","object_storage":"minio","ocr_engine":"tesseract","rule_engine":"demo","pdf_generation":"reportlab","worker":"online"}`.
  - `GET /api/readiness` → unauth `401`, manufacturer `403`, maintainer `200` (all 12 items; healthy services render check icons, unapproved/sandbox items render warning icons).

## Phase 4 Regression & Multi-Engine Verification (Dec 2026)

| Check | Status | Result | Notes |
|---|---|---|---|
| `ruff check backend tests benchmarks` | `PASSED` | 0 errors | Cleaned 3 lint items (`E741`, `I001`) |
| `unittest tests/test_engine_candidates.py` | `PASSED` | **4 / 4 passed** | Deterministic inactive `R-04` fixtures |
| Host `.venv` `pytest -q` | `PASSED` | **200 / 200 passed, 0 failed** | 2 `httpx2` deprecation warnings (+39 new tests in `tests/test_phase4_ocr.py`) |
| Docker `labelsure:test` `pytest -q` | `PASSED` | **200 / 200 passed, 0 failed** | Sanitized `datasets/` templates added to `test` stage only |
| `npm run check && npm run lint && npm run build` | `PASSED` | 0 errors | Extended `Region`/`Field`/`Snapshot` types + provenance UI |
| `npm test` | `PASSED` | **24 / 24 passed** | `screening.test.ts` improved `32/33` → **`33/33`** |
| `tests/smoke.py` (live Docker stack) | `PASSED` | `Pass`, 5-page PDF | `web`, `worker`, `db`, `objects` healthy |
| `tests/service_profile.py` (Docker `test`) | `PASSED` | Verified | Postgres migration, MinIO private displays, immutable snapshots |
| `tests/e2e_phase3.py --skip-restart` | `PASSED` | **`23 / 23` exact (100.0%)**, 5/5 outcomes | Up from `21/23` (91.3%); mean turnaround `1.04 s` (down from `1.25 s`); ReportLab PDF `73,568` B |
| Real PaddleOCR PP-OCRv4 inference (`.venv-paddle`) | `PASSED` | Executed live | `en` (`25/33`, `46/56`), `devanagari` (`14/33`, `31/56`), `hybrid` (**`33/33`, `48/56`**); ~2.7 GiB RSS |
| Real commercial package photograph accuracy | `BLOCKED_EXTERNAL` | `0` photos supplied | Unverified; target 50 products / ~150 photos |
| Legal review approval (`docs/LEGAL_REVIEW.csv`) | `BLOCKED_LEGAL` | `0 / 45` approved | Inactive candidates only |

