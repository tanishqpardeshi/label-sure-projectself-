# LabelSure Phase 3 Test Results

Updated from Phase 2 preview results to reflect live **Mode A (Docker Compose: FastAPI + Worker + PostgreSQL 16 + Chainguard MinIO + Tesseract + ReportLab)** and host verification. See [INTEGRATION_TEST_RESULTS.md](INTEGRATION_TEST_RESULTS.md) and [OCR_BENCHMARK.md](OCR_BENCHMARK.md) for detailed breakdowns.

## Executed Suites Summary

| Suite / Check | Classification | Exact Result |
|---|---|---|
| `docker compose config --quiet` (with/without `.env`) | `PASSED` | Exit `0` |
| `docker compose build` + `--profile test build test` | `PASSED` | `labelsure:local` (no `tests/`) + `labelsure:test` built |
| `docker compose up -d` (`db`, `objects`, `web`, `worker`) | `PASSED` | 4 / 4 healthy |
| `alembic current` / `alembic check` | `PASSED` | `755cb25bbd57 (head)`, clean |
| `tests/smoke.py` (Docker `test` stage) | `PASSED` | 3/3 demo Pass, 5-page ReportLab PDF |
| `tests/service_profile.py` (live PostgreSQL 16 + MinIO) | `PASSED` | 1/1 (2 original objects, private displays, JSON/PDF match) |
| `npm ci` + `npm --prefix frontend ci` | `PASSED` | Lockfiles synced (`tsx@4.23.16`) |
| `npm run check` (`frontend` + `server` TS) | `PASSED` | Exit `0` |
| `npm run lint` (`eslint`) | `PASSED` | Exit `0` |
| `npm run build` (`vite build`) | `PASSED` | Exit `0` (`5.16 s`) |
| `npm test` (`tests/node/*.test.ts`) | `PASSED` | **24 / 24 passed, 0 failed** (`ocr.test.ts` **6/6**, `http.test.ts` **1/1**, `resilience.test.ts` **3/3**) |
| `ruff check backend tests` (host & Docker) | `PASSED` | All checks passed |
| `python -m unittest tests/test_engine_candidates.py` | `PASSED` | **4 / 4 passed, 0 failed** |
| `python -m pytest -q` (host `.venv`) | `PASSED` | **161 / 161 passed, 0 failed** (2 httpx2 warnings) |
| `python -m pytest -q` (Docker `labelsure:test`) | `PASSED` | **161 / 161 passed, 0 failed**; rebuilt `test_vision_ocr.py` **19 / 19** |
| Live E2E (`scratch/e2e_phase3.py`) | `PASSED` | Unseen 5-product synthetic benchmark (`21/23`, 0 false Pass), ReportLab PDF (`₹` + Devanagari + 4 crops), negative cases, 5x concurrency, isolation, `web` & `db`/`objects` restarts |
| Playwright Chromium (`1440×900` & `360×800`) | `PASSED` | `PLAYWRIGHT_E2E_UI=OK`, 0 mobile overflow, 0 console errors |
| Built-in `browser` subagent webview | `BLOCKED_ENVIRONMENT` | Proxy returned synthetic `403` (empty body) on `POST /api/demo`; direct `curl`/`httpx`/Playwright succeeded (`200`) |
| PaddleOCR live model inference | `BLOCKED_EXTERNAL` | Wheel dry-run OK (`numpy<2`); no pre-staged `PADDLE_MODEL_DIR` models |
| Real commercial photo accuracy | `BLOCKED_EXTERNAL` | No real-world labelled photo corpus supplied |
| Qualified legal pack (`docs/LEGAL_REVIEW.csv`) | `BLOCKED_EXTERNAL` | 0 / 45 provisions approved |

## Live Health Probe (`http://127.0.0.1:3000/health`)

```json
{
  "backend": "ok",
  "database": "postgresql",
  "object_storage": "minio",
  "ocr_engine": "tesseract",
  "rule_engine": "demo",
  "pdf_generation": "reportlab",
  "worker": "online"
}
```
