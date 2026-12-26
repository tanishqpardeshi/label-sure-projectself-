# LabelSure Test Results (Updated Phase 5.6 + Prompt 5)

Updated to reflect **PR #4 (`feature/inspection-evidence` → `main` @ `e2efa6d`)**, live **Mode A (Docker Compose: FastAPI + Worker + PostgreSQL 16 at `a9f3e2c1b4d8` + Chainguard MinIO + Tesseract + ReportLab)**, **FastAPI admin parity (`/api/users`, `/api/audit`, `/api/privacy`)**, and **Prompt 5 two-panel verification**. See [INSPECTION_TRACKER.md](INSPECTION_TRACKER.md#checkpoint-log), [CI_REPAIR_REPORT.md](CI_REPAIR_REPORT.md), [RULE_TEST_RESULTS.md](RULE_TEST_RESULTS.md), [INTEGRATION_TEST_RESULTS.md](INTEGRATION_TEST_RESULTS.md), and [OCR_BENCHMARK.md](OCR_BENCHMARK.md).

## Executed Suites Summary (Phase 5.6 on `feature/phase-5-6-fastapi-parity`)

| Suite / Check | Classification | Exact Result |
|---|---|---|
| `npm run check` (`frontend` + `server` TS) | `PASSED` | Exit `0` |
| `npm run lint` (`eslint`) | `PASSED` | Exit `0` |
| `npm run build` (`vite build`) | `PASSED` | Exit `0` (`5.13s`) |
| `npm test` (`tests/node/*.test.ts`) | `PASSED` | **24 / 24 passed, 0 failed, 0 skipped** (`screening.test.ts` **33/33**, `0/8` guessed values, `http.test.ts` **1/1**) |
| `ruff check backend tests benchmarks` | `PASSED` | All checks passed |
| `python -m unittest tests/test_engine_candidates.py` | `PASSED` | **4 / 4 passed, 0 failed** (`0.002s`) |
| `python -m pytest -q` (Phase 5.6 host `.venv` & Docker `labelsure:test`) | `PASSED` | **243 / 243 passed, 0 failed** (2 httpx2 warnings; `63.35s` host, `74.66s` Docker) |
| `tests/node/browser_suite.py` (`smoke.py` + `tests/browser.py`) | `PASSED` | `login`, `workspace`, `report`, `intake`, camera, denied-camera upload fallback, 5-page PDF OK |
| `tests/node/pilot_browser.py` | `PASSED` | Exit `0` (auth, deep link, complaint context, timeout/retry, `204` notice, `Retry PDF`, isolation, `#rules`/`#audit`/`#users`/`#privacy`) |
| `tests/node/review_browser.py` | `PASSED` | Exit `0` (two-maintainer India reference review & replacement flow) |
| `tests/node/benchmark.py` (Phase 5.6) | `PASSED` | **`30/30` completed, `6×5` concurrent, `120/120` peer denials** (`upload p95=1.322s max=1.327s`, `processing p95=2.094s max=2.155s`, `report p95=0.260s max=0.402s`) |
| `tests/node/confidentiality.py` (Phase 5.6 HEAD) | `PASSED` | **Zero matches** in `244` tracked files, `39` build files, `1` exported PDF, `23` unique raster images |
| `docker compose build` + `labelsure:test` | `PASSED` | `db`, `objects`, `web`, `worker` healthy; `TZ=Asia/Kolkata`; `alembic current = a9f3e2c1b4d8 (head)` |
| Alembic round-trip (disposable SQLite) | `PASSED` | `upgrade head` (`a9f3e2c1b4d8`) → `downgrade 755cb25bbd57` → `upgrade head` (`a9f3e2c1b4d8`) |
| FastAPI `/api/users`, `/api/audit`, `/api/privacy` parity + Playwright UI | `PASSED` | `tests/test_admin_api.py` **4/4**, live PG/MinIO RBAC/provisioning/revocation/privacy DELETE (`200 confirmed`), `#users`/`#audit`/`#privacy` desktop & `360px` mobile zero overflow |
| Prompt 5 synthetic two-panel E2E (`Rs. 0.50/g` + cropped contact) | `PASSED` | `mrp='40.00' INR` (`0.9253`), `net_quantity='120' g` (`0.9013`), `unit_price='0.50' INR/g` (`0.9136`), Sandbox `R-04=Warning` + `R-09=Unverified` (`"No approved applicable rules"`), PDF `65,784` B / 5 pages (zero draft leak), rescan immutable, peer `404` (`5/5`) |
| Prompt 5 literal `Unit price: ₹ 0.50/g` OCR honesty check | `UNVERIFIED_AS_EXPECTED` | Tesseract read `'= 0.50/g'` / `'रे 0.50/g'` (`value=''`, `Unverified`); NCC rupee recheck is currently scoped to `mrp` only |
| GitHub Actions **PR #4** (`feature/inspection-evidence` → `main`) | `PASSED` | `pull_request` run `51923628370` & post-merge `main` run `51923969740` (`e2efa6d`) succeeded |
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
