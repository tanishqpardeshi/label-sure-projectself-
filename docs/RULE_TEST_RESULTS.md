# LabelSure Phase 5 Rule & Regression Test Results

All results below were executed directly on branch `feature/phase-5-compliance-engine` (based on `b04d925a9be0f9944a3adfe290620ac150c641d3`) on 2026-12-25.

> **Important:** Passing software tests verify deterministic technical behavior of **draft** rules and governance gates. They do **not** represent legal approval, statutory certification, or real-world commercial photo accuracy.

## 1. Suite Summary

| Suite / Command | Environment | Result | Notes |
|---|---|---|---|
| `ruff check backend tests benchmarks` | Host `.venv` (Python 3.12) | **PASSED** (`All checks passed!`) | Clean after removing 3 unused imports. |
| `python -m unittest tests/test_engine_candidates.py` | Host `.venv` | **PASSED** (`4/4`, `0.002s`) | Legacy `R-04` USP math/rounding/`UNVERIFIED` checks. |
| `npm run check && npm run lint && npm run build` | Host Node v22 | **PASSED** | `CompliancePanel.tsx` built cleanly (`11.32 kB`, gzip `3.21 kB`). |
| `npm test` (`tests/node/*.test.ts`) | Host Node v22 | **PASSED** (`24/24`, `24.06s`) | `screening.test.ts` `33/33`, `0/8` guessed values, `15` deterministic fixtures. |
| `.venv/bin/python -m pytest -q` | Host `.venv` | **PASSED** (`227/227`, `2` httpx2 deprecation warnings, `54.20s`) | Includes `tests/test_phase5_compliance.py` (`8/8`). |
| `docker run --rm labelsure:test python -m pytest -q` | Docker `labelsure:test` | **PASSED** (`227/227`, `2` warnings, `53.62s`) | Production `runtime` stage remains lean (copies `docs/LEGAL_REVIEW.csv` only for seeding, no `tests/`). |
| `.venv/bin/python tests/smoke.py` | Live Compose stack | **PASSED** (`Pass 3/0/0/0`, `5`-page PDF) | `tesseract 5.3.0 • tessdata_fast 4.1.0 • eng+hin • PSM 6`. |
| `.venv/bin/python tests/e2e_phase3.py --skip-restart` | Live Compose stack | **PASSED** (`23/23` exact fields, `73,836` B PDF, `5` pages, `4` embedded crops) | `₹` + Devanagari + watermark + disclaimer + zero internal Docker hostnames. Mean latency `0.86–1.28 s`. |
| Live PostgreSQL 16 Phase 5 API verification | `http://127.0.0.1:3000` (`alembic current` = `a9f3e2c1b4d8 (head)`) | **PASSED** | See §3 below. |

## 2. Draft Regulatory Rule Fixtures (`R-01`–`R-13`)

Executed via `backend.compliance.run_rule_fixtures()` — **`35/35 PASSED`** (`valid: True`):

| Rule | Framework | Source Code | Source Status | Fixtures | Cases Verified |
|---|---|---|---|---|---|
| `R-01` | `LMPC` | `PC-05` | `SOURCE_VERIFIED` | `3/3` | Valid generic name (`Pass`), Brand-only warning (`Warning`), Missing `product_name` (`Unverified`) |
| `R-02` | `LMPC` | `PC-06` | `SOURCE_VERIFIED` | `3/3` | Valid `250 g` (`Pass`), Zero quantity demoted in draft (`Warning`), Low confidence (`Unverified`) |
| `R-03` | `LMPC` | `PC-08` | `SOURCE_VERIFIED` | `3/3` | Valid `₹50 incl taxes` (`Pass`), Missing tax-inclusive note (`Warning`), Ambiguous missing currency (`Unverified`) |
| `R-04` | `LMPC` | `PC-12` | `SOURCE_VERIFIED` | `3/3` | Matching USP (`Pass`), Mismatched USP (`Warning`), Before effective date (`NOT_APPLICABLE`) |
| `R-05` | `LMPC` | `PC-07` | `SOURCE_VERIFIED` | `2/2` | Valid ISO date (`Pass`), Ambiguous date (`Unverified`) |
| `R-06` | `FSSAI` | `FS-09` | `SOURCE_VERIFIED` | `3/3` | Ordered dates (`Pass`), Reversed dates (`Warning`), Non-food excluded (`NOT_APPLICABLE`) |
| `R-07` | `FSSAI` | `FS-08` | `SOURCE_VERIFIED` | `2/2` | Valid batch (`Pass`), Missing batch (`Unverified`) |
| `R-08` | `LMPC` | `PC-02` | `SOURCE_VERIFIED` | `3/3` | Domestic manufacturer (`Pass`), Imported missing importer (`Warning`), Imported with importer (`Pass`) |
| `R-09` | `LMPC` | `PC-10` | `SOURCE_VERIFIED` | `2/2` | Valid phone contact (`Pass`), Missing phone/email (`Warning`) |
| `R-10` | `LMPC` | `PC-04` | `SOURCE_IDENTIFIED` | `3/3` | Imported with origin (`Pass`), Domestic excluded (`NOT_APPLICABLE`), Missing origin context (`CONTEXT_REQUIRED`) |
| `R-11` | `LMPC` | `PC-13` | `SOURCE_VERIFIED` | `2/2` | No physical scale → `Unverified`, Calibrated height passes (`Pass`) |
| `R-12` | `FSSAI` | `FS-06` | `SOURCE_VERIFIED` | `3/3` | Valid FSSAI + ingredients (`Pass`), Short FSSAI warns (`Warning`), Non-food excluded (`NOT_APPLICABLE`) |
| `R-13` | `LM_ACT` | `LM-03` | `SOURCE_VERIFIED` | `3/3` | No device → `Unverified`, Calibrated within MPE (`Pass`), Calibrated short weight demoted in draft (`Warning`) |

## 3. Live PostgreSQL 16 Phase 5 Checks

- `docker compose ps`: `db`, `objects`, `web`, `worker` all `running (healthy)`.
- `docker compose exec -T web alembic current`: `a9f3e2c1b4d8 (head)`.
- `/api/readiness` (`maintainer`): `Rule library: Demo only — 43/45 sources verified, 13 draft families, 0 approved, 0 active.`
- `GET /api/compliance/registry`: `frameworks=6`, `sources_total=45`, `source_verified=43`, `source_identified=2`, `source_pending=0`, `sources_approved=0`, `rule_records_total=13`, `rule_families_implemented=13`, `rules_approved=0`, `rules_active=0`.
- `GET /api/compliance/rules`: `13` rules, `0` active.
- `POST /api/compliance/sandbox/evaluate` (missing `date` context): `banner="DRAFT REGULATORY SIMULATION — NOT AN OFFICIAL COMPLIANCE DETERMINATION"`, `overall_outcome="No approved applicable rules"`, `missing_context=12`, `exempt_or_non_applicable=1`.
- `POST /api/compliance/sandbox/evaluate` (with `date="2026-12-25"`, `origin="domestic"`, `category="Food"`, `package="retail"`, no linked image evidence): `overall_outcome="No approved applicable rules"`, `exempt_or_non_applicable=1` (`R-10`), `draft_simulation_findings=12` (fields without evidence honestly return `Unverified`).
- RBAC negative checks: `manufacturer` `POST /api/compliance/rules` (valid schema) → `403`; unauthenticated `GET /api/compliance/registry` → `401`.

## 4. Issues Found & Fixed During Verification

1. `docs/LEGAL_REVIEW.csv`: Literal commas in `thc.nic.in` URLs (`EC-01`–`EC-04`) shifted columns until quoted.
2. `backend/pdf.py`: Restored `"Excluded checks"` prefix in `"Excluded checks (non-applicable / exempt)"` so `tests/test_engine.py::test_pdf_long_name_unknown_data_and_exclusions` passes.
3. `backend/views.py`: Kept `d["snapshot"] = a.snapshot` strictly immutable & identical to `report.json`, moving derived `explainability` to top-level `d["explainability"]` so `tests/test_flow.py::test_real_upload` and `tests/test_review.py::test_assignment_correction_history_and_revocation` pass.
4. `Dockerfile` & `.dockerignore`: Added `!docs/LEGAL_REVIEW.csv` and copied it into `runtime` stage so seeding works inside Docker containers.
5. Ruff cleanup: Removed 3 unused imports in `backend/compliance_api.py` and `tests/test_phase5_compliance.py`.

## 5. OCR Regression Note

Zero OCR logic (`backend/vision*.py`) was changed during Phase 5. `tests/smoke.py`, `tests/e2e_phase3.py --skip-restart` (`23/23`), and `tests/node/ocr.test.ts` (`6/6`) / `screening.test.ts` (`33/33`) all pass identically. Phase 4.5 synthetic benchmarks (`LabelSure_Synthetic_v1` `269/288 = 93.40%`, `LabelSure_Challenge_v2b` `168/175 = 96.00%`) remain unchanged; real commercial packaging photos remain `0/50` (`BLOCKED_EXTERNAL`).
