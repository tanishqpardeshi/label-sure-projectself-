# LabelSure Test Results (Updated Phase 5 + CI Repair)

Updated from Phase 3 results to reflect live **Mode A (Docker Compose: FastAPI + Worker + PostgreSQL 16 at `a9f3e2c1b4d8` + Chainguard MinIO + Tesseract + ReportLab)**, **Phase 5 compliance engine & sandbox**, and the **GitHub Actions CI repair** (`scripts/verify.sh` parity). See [CI_REPAIR_REPORT.md](CI_REPAIR_REPORT.md), [RULE_TEST_RESULTS.md](RULE_TEST_RESULTS.md), [INTEGRATION_TEST_RESULTS.md](INTEGRATION_TEST_RESULTS.md), and [OCR_BENCHMARK.md](OCR_BENCHMARK.md).

## Executed Suites Summary (Phase 5 + CI Repair)

| Suite / Check | Classification | Exact Result |
|---|---|---|
| `npm run check` (`frontend` + `server` TS) | `PASSED` | Exit `0` |
| `npm run lint` (`eslint`) | `PASSED` | Exit `0` |
| `npm run build` (`vite build`) | `PASSED` | Exit `0` (`Admin`, `Rules`, `CompliancePanel`, `Report` built cleanly) |
| `npm test` (`tests/node/*.test.ts`) | `PASSED` | **24 / 24 passed, 0 failed** (`screening.test.ts` **33/33**, `0/8` guessed values, `http.test.ts` **1/1**) |
| `ruff check backend tests benchmarks` | `PASSED` | All checks passed |
| `python -m unittest tests/test_engine_candidates.py` | `PASSED` | **4 / 4 passed, 0 failed** |
| `python -m pytest -q` (Phase 4.5 host `.venv`) | `PASSED` | **219 / 219 passed, 0 failed** (2 httpx2 warnings) |
| `python -m pytest -q` (Phase 5 host `.venv` & Docker `labelsure:test`) | `PASSED` | **227 / 227 passed, 0 failed** (2 httpx2 warnings) |
| `tests/node/browser_suite.py` (`smoke.py` + `tests/browser.py`) | `PASSED` | `login`, `workspace`, `report`, `intake`, camera, denied-camera upload fallback OK |
| `tests/node/pilot_browser.py` | `PASSED` | Login validation, deep link, complaint context, timeout/retry, `204` notice, MSME, `Retry PDF`, isolation, draft recovery, review revision, `#rules`/`#audit`/`#users`/`#privacy` |
| `tests/node/review_browser.py` | `PASSED` | Two-maintainer India reference review & replacement flow |
| `tests/node/benchmark.py` (Phase 4.5 / Phase 5) | `PASSED` | `30/30` completed, `6×5` concurrent, `120/120` peer denials (Phase 5 `upload p95=1.334s`, `processing p95=2.230s`, `report p95=0.116s`) |
| `tests/node/confidentiality.py` (Phase 5 HEAD) | `PASSED` | **Zero matches** in `237` tracked files, `39` build files, `1` exported PDF, `23` unique raster images |
| `docker compose build` + `labelsure:test` | `PASSED` | `db`, `objects`, `web`, `worker` healthy; `alembic current = a9f3e2c1b4d8 (head)` |
| Live `tests/smoke.py` & `tests/e2e_phase3.py --skip-restart` | `PASSED` | **23/23** exact fields, `73,835` B ReportLab PDF (5 pages, 4 crops, `₹` + Devanagari, zero internal hostnames) |
| Live FastAPI Draft Registry + Draft Sandbox UI (Playwright) | `PASSED` | `R-01`–`R-13` (`43/45` verified), `Draft Sandbox` tab desktop & `360px` mobile OK (`No approved applicable rules`) |
| FastAPI `/api/users`, `/api/audit`, `/api/privacy` parity | `NOT_IMPLEMENTED` | Returns `404` on FastAPI today (served on Express via `server/admin.ts`; Phase 6 backlog) |
| GitHub Actions **PR #2** (`eacd27b`) | `PASSED` | `verify` pass on `push` (`51791127601`, 2m12s) and `pull_request` (`51791131934`, 2m41s) |
| Real commercial photo accuracy (`0/50`) | `BLOCKED_EXTERNAL` | Synthetic benchmarks only (`LabelSure_Synthetic_v1` `93.40%`, `Challenge v2b` `96.00%`) |
| Qualified legal pack (`docs/LEGAL_REVIEW.csv`) | `BLOCKED_LEGAL` | `43/45` `SOURCE_VERIFIED`, `2/45` `SOURCE_IDENTIFIED`, **0 / 45** approved/active |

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
