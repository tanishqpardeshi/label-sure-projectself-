# LabelSure Test Results (Updated Phase 6.1)

Updated to reflect **PR #5 (`feature/phase-5-6-fastapi-parity` → `main` @ `2a8d0bb`)** and **Phase 6.1 (`feature/phase-6-dataset-engineering`, PR #6)**: dataset cleaning (`618` clusters, `0` cross-split overlaps), shared 4-layer ground-truth validator, separated metrics + isolated subprocess runner, and maintainer-only `/api/dataset/*` collection API. See [PHASE_6_1_DATASET_CLEANING.md](PHASE_6_1_DATASET_CLEANING.md), [BENCHMARK_METHODOLOGY.md](BENCHMARK_METHODOLOGY.md), [DATA_COLLECTION_GUIDE.md](DATA_COLLECTION_GUIDE.md), and [INSPECTION_TRACKER.md](INSPECTION_TRACKER.md#checkpoint-log).

## Executed Suites Summary (Phase 6.1 on `feature/phase-6-dataset-engineering`)

| Suite / Check | Classification | Exact Result |
|---|---|---|
| `npm run check` (`frontend` + `server` TS) | `PASSED` | Exit `0` |
| `npm run lint` (`eslint`) | `PASSED` | Exit `0` |
| `npm run build` (`vite build`) | `PASSED` | Exit `0` (`4.03s`) |
| `npm test` (`tests/node/*.test.ts`) | `PASSED` | **24 / 24 passed, 0 failed, 0 skipped** (`screening.test.ts` **33/33**, `0/8` guessed values, `http.test.ts` **1/1**) |
| `ruff check backend tests benchmarks` | `PASSED` | All checks passed |
| `python -m pytest -q` (Phase 6.1 host `.venv`) | `PASSED` | **255 / 255 passed, 0 failed** (2 httpx2 warnings; `58.54s`) |
| `tests/node/browser_suite.py` (`smoke.py` + `tests/browser.py`) | `PASSED` | `login`, `workspace`, `report`, `intake`, camera, denied-camera upload fallback, 5-page PDF OK |
| `tests/node/pilot_browser.py` | `PASSED` | Exit `0` |
| `tests/node/review_browser.py` | `PASSED` | Exit `0` |
| `tests/node/benchmark.py` (Phase 6.1) | `PASSED` | **`30/30` completed, `6×5` concurrent, `120/120` peer denials** (`upload p95=1.091s`, `processing p95=1.574s`, `report p95=0.105s`) |
| `tests/node/confidentiality.py` (Phase 6.1 HEAD) | `PASSED` | **Zero matches** in `250` tracked files, `39` build files, `1` exported PDF, `23` unique raster images |
| `benchmarks/dataset_cleaning.py` (`.local/hf_legal_metrology/`) | `PASSED` | `618` clusters, **`637`/`157`** split (`3,730`/`1,030` annotations), `0` product/EAN/SHA-256/`dHash ≤ 6` overlaps |
| `tests/test_phase6_1.py` & `tests/test_dataset_audit.py` | `PASSED` | Included in `255/255` (grouping, determinism, 4-layer validation, frozen guard, separated metrics, subprocess RSS, `/api/dataset/*` RBAC) |
| GitHub Actions **PR #5** (`ffc632f` → `main` `2a8d0bb`) | `PASSED` | `pull_request` `51937242247` (`2m46s`) & `push` rerun `51937236071` (`2m41s`) succeeded |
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
