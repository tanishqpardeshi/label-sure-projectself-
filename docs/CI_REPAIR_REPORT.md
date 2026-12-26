# LabelSure GitHub CI Repair Report

- **Date:** 2026-12-25
- **Workflow:** `.github/workflows/verification.yml` → `scripts/verify.sh`
- **Branches repaired:**
  - `feature/phase-4-5-ocr-optimization` (PR #2) — commit `eacd27b21b463c0c321df15d481cd9e402f41c6b` (**GitHub Actions PASSED**)
  - `feature/phase-5-compliance-engine` (PR #3) — merged `eacd27b` + restored `Draft Sandbox` tab button in `frontend/src/Report.tsx`

## 1. Root Causes Identified

1. **Obsolete demo environment variable (`ENABLE_DEMO_ACCOUNTS="true"` → `LABELSURE_DEMO="1"`):**
   - `tests/node/browser_suite.py:12` — fixed earlier in `dcfa4d0` (merged into Phase 5 in `91a8391`).
   - `tests/node/pilot_browser.py:184` — still set `ENABLE_DEMO_ACCOUNTS="true", LABELSURE_DEMO="0"`.
   - `tests/node/benchmark.py:89` — still set `ENABLE_DEMO_ACCOUNTS="true"`.
   - Production fail-closed checks (`LABELSURE_DEMO=0` when `APP_ENV=production` / `NODE_ENV=production`) remain strictly enforced.

2. **Outdated browser selectors & hardcoded Chromium paths:**
   - `tests/browser.py` expected pre-restyle button names (`Manufacturer` exact, `Run sample analysis`, `Evidence gallery`, `Use camera`, `Start analysis`, `Camera unavailable.`, `Choose panel photos`).
   - `tests/node/pilot_browser.py` expected `Evidence gallery` (now `Grouped findings` for `.rv-crop` and `Detailed inspection` for `min `, `Condition`, `Next step`), shared a single `BrowserContext` cookie jar for `maker`, and checked `role == "msme"` (both backends now intentionally model MSME as `role="manufacturer"` with `perspective="MSME"`).
   - `tests/node/review_browser.py` and `tests/node/pilot_browser.py` hardcoded `/usr/bin/chromium`; updated to resolve `CHROMIUM_PATH` or Playwright default.

3. **Real functional & accessibility regressions accidentally introduced in commit `f716b2b`:**
   - `frontend/src/Login.tsx`: dropped `noValidate`, `aria-describedby`, `id="login-error"`, and client-side `input:invalid` validation guard.
   - `frontend/src/Report.tsx`: `Exports` dropped `AbortSignal.timeout(35000)`, `%PDF-`/JSON ID integrity checks, DOM anchor append/remove, and the `Retry PDF`/`Retry JSON` button.
   - `frontend/src/main.tsx`: dropped `Admin`/`Audit`/`Privacy` routes (`users`, `audit`, `privacy`), wiped `location.hash` on login (breaking deep-link redirects like `/#complaints`), and dropped canonical `#<tab>` hash replacement.
   - `server.ts`: dropped `adminRoutes(app, requireUser)` import/mount (`/api/users`, `/api/audit`, `/api/privacy`).
   - `frontend/src/Special.tsx` & `server.ts`: dropped optional complaint package details (`package_type`, `category`, `origin`, `sales_channel`, `claimed_exception`) from both form and `POST /api/complaints`.
   - `frontend/src/data.ts` & `frontend/src/Account.tsx`: dropped optional `timeout` / `loading` support and the HTTP `204` empty-preference notice.
   - `frontend/src/Intake.tsx` & `server.ts`: dropped idempotent `request_id` draft deduplication, `history.replaceState` draft hash persistence, and reload-on-matching-hash post-submit navigation.
   - `tests/node/http.test.ts`: dropped writing `report.pdf` to `LABELSURE_TEST_PDF_DIR` (required by `scripts/verify.sh` line 19 `confidentiality.py "$scratch"`).

4. **Phase 5 unreachable UI tab regression:**
   - `frontend/src/Report.tsx`: `SandboxRunner` was rendered when `tab === 'Draft Sandbox'`, but `'Draft Sandbox'` was missing from the `tabs` array. Restored `'Draft Sandbox'` in `tabs` and verified live desktop + `360px` mobile rendering against FastAPI.

5. **Confidentiality & secret scan (`tests/node/confidentiality.py`) hits:**
   - Restricted team/event labels removed and replaced with neutral LabelSure wording in `README.md`, `docs/PHASE_3_REPORT.md`, `docs/PROJECT_CONTEXT.md`, `docs/feature-matrix.md`, and `docs/labelsure-reference.md`.
   - Unreferenced duplicate staging files removed via `git rm`: `public/assets/aistudio/LabelSure_Complete_Development_Reference_04b6ce0f.pdf` (had restricted labels on pages 1, 2, 11, 20, 21) and `public/assets/aistudio/Paste_December_24__2026_-_11_35AM_5c9e85be`.
   - `tests/node/http.test.ts:14`: replaced hardcoded synthetic password literal matching the secret regex with `crypto.randomBytes(16).toString('hex')`.
   - OCR-scanned all 19 tracked raster images: **0 hits**.
   - `tests/node/confidentiality.py` was **not** weakened or modified.

## 2. Historical Git Commits (Separate Disclosure)

No Git history rewrite was performed. Immutable historical commits (`f716b2b` and earlier) still contain pre-cleanup text and the two deleted `public/assets/aistudio/` staging files. Current branch HEADs pass `tests/node/confidentiality.py` with **0 matches**.

## 3. Verified CI Status

- **PR #2 (`feature/phase-4-5-ocr-optimization` @ `eacd27b21b463c0c321df15d481cd9e402f41c6b`):**
  - `push`: **PASS** (2m12s) — https://github.com/tanishqpardeshi/label-sure-projectself-/actions/runs/51791127601/job/160112504292
  - `pull_request`: **PASS** (2m41s) — https://github.com/tanishqpardeshi/label-sure-projectself-/actions/runs/51791131934/job/160112517430
- **PR #3 (`feature/phase-5-compliance-engine`):** Pushed workflow run recorded in [GITHUB_BRANCH_STATUS.md](GITHUB_BRANCH_STATUS.md) and final report.

## 4. Known Runtime Parity Gap (Documented, Not Weakened)

- Express (`server/admin.ts`) serves `/api/users`, `/api/audit`, and `/api/privacy`, and `pilot_browser.py` verifies all three admin pages end-to-end.
- FastAPI (`backend/`) currently returns `404` for `/api/users`, `/api/audit`, and `/api/privacy` (Phase 6 parity item). FastAPI serves all 12 `/api/compliance/*` routes verified live on PostgreSQL 16.
