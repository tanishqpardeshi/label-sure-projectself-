# LabelSure Feature Matrix (LS-DEV-001 v1.0 Traceability)

Maps every feature ID (`LS-01`–`LS-63`) and candidate declaration rule (`R-01`–`R-13`) from `docs/labelsure-reference.md` to existing code, API contracts, tests, gaps, and honest status.

## Status Key & Runtime Context

- **Status values**: `verified`, `partial`, `missing`, `blocked`, `deferred`.
- **Two runtimes exist in this repository**:
  - **Python/FastAPI (`backend/`)**: Primary architecture specified in `LS-DEV-001` (SQLAlchemy + Alembic, worker queue, Tesseract/PaddleOCR adapters, MinIO/local storage, ReportLab PDF). Not runnable end-to-end inside the AI Studio Node preview container because `PIL`, `pytesseract`, `tesseract`, `cv2`, `numpy`, and `reportlab` are absent here.
  - **Node/Express preview host (`server.ts`, `server/`)**: Used for AI Studio web preview on port `3000` with atomic local checkpoint (`.local/node`) and optional `postgres-s3`. When Python imaging binaries are absent, `server/ocr.ts` falls back to pure-Node PNG/JPEG header decoding, byte-hashed sample matching (`server/vision.ts`), and a pure-Node PDF 1.4 writer.
- **API contract note**: `LS-DEV-001` §15 lists `/api/v1/...` MVP routes as *proposals*. This repository preserves its existing `/api/...` contracts (with external partner APIs under `/api/v1/...`). `frontend/src/api.ts` centralizes the public base URL via optional `VITE_API_BASE_URL` and `apiUrl()`.
- **Legal disclaimer**: No approved, effective-dated legal rule pack exists in this repository. Only `DEMO RULES — illustrative checks only` (`DEMO-QTY`, `DEMO-MRP`, `DEMO-DATE`) is active. All 45 India provisions in `docs/LEGAL_REVIEW.csv` / `backend/india.py` are draft reference guidance only.

---

## P0 Features — Intake, Capture Quality & Image Processing (`LS-01`–`LS-07`)

| ID | Feature | Priority | Existing Code Paths | API Endpoints | Tests | Status | Gaps / Notes |
|---|---|---|---|---|---|---|---|
| LS-01 | Analysis session | P0 | `backend/main.py`, `backend/models.py`, `server.ts`, `server/store.ts`, `frontend/src/Intake.tsx` | `POST /api/analyses`, `GET /api/analyses/{aid}` | `tests/test_flow.py`, `tests/node/http.test.ts` | `verified` | Unique ID, owner, product context, timestamps, idempotent submission. Note: existing route is `POST /api/analyses` (not `/api/v1/analyses`). |
| LS-02 | Multi-side upload | P0 | `frontend/src/Intake.tsx`, `backend/main.py`, `server.ts` | `POST /api/analyses/{aid}/images`, `DELETE /api/analyses/{aid}/images/{iid}` | `tests/test_flow.py`, `tests/node/http.test.ts` | `verified` | Multiple images per analysis with side tags, preview, draft delete, rejects zero-image submit. `Intake.tsx` updated to allow empty mobile `file.type` when extension is `.png`/`.jpg`/`.jpeg` (server magic-byte validation remains authoritative). |
| LS-03 | Secure validation | P0 | `backend/vision.py`, `server/ocr.ts`, `server/security.ts`, `server.ts` | `POST /api/analyses/{aid}/images` | `tests/test_vision.py`, `tests/node/vision.test.ts` | `verified` | Magic-byte MIME detection, size/pixel limits (`MAX_IMAGE_BYTES`, `MAX_PIXELS`, `MAX_IMAGES`), actual `media_type` preserved under `nosniff`. Full pixel decode requires Python `PIL` (preview fallback parses PNG/JPEG headers only). |
| LS-04 | Coverage & quality | P0 (Proposed) | `backend/vision.py`, `frontend/src/Intake.tsx`, `frontend/src/Report.tsx` | `POST /api/analyses/{aid}/images`, `GET /api/analyses/{aid}` | `tests/test_vision.py` | `partial` | Tracks captured sides, blank/low-text detection, and warnings; full glare/blur/perspective scoring requires calibrated CV dataset and live Python/OpenCV pipeline. |
| LS-05 | Label detection | P0 | `backend/vision.py`, `backend/vision_codes.py`, `server/ocr.ts` | Internal pipeline | `tests/test_vision.py`, `tests/test_vision_ocr.py` | `partial` | Retains bounding boxes and originals with whole-image fallback. TensorFlow/CV detector not installed or trained; Tesseract/fallback used. |
| LS-06 | Preprocessing | P0 (Proposed) | `backend/vision.py`, `backend/node_vision.py`, `server/ocr.ts` | Internal pipeline | `tests/test_vision.py`, `tests/test_vision_ocr.py` | `partial` | Orientation/crop/contrast/grayscale in Python `vision.py` while preserving originals. Inactive in pure-Node preview fallback when Python `PIL`/`tesseract` are missing. |
| LS-07 | Async processing | P0 | `backend/worker.py`, `backend/main.py`, `server.ts`, `frontend/src/Workspace.tsx` | `POST /api/analyses/{aid}/submit`, `GET /api/analyses/{aid}`, `POST /api/analyses/{aid}/retry`, `POST /api/analyses/{aid}/rescan` | `tests/test_flow.py`, `tests/node/http.test.ts` | `verified` | Durable worker leases/fencing in Python; async queue/retry in Node. `Workspace.tsx` polling now uses exponential backoff up to 8 s on active jobs/errors. Duplicate submit prevented; network partition untested. |

---

## P0 Features — OCR & Structured Data Extraction (`LS-08`–`LS-14`)

| ID | Feature | Priority | Existing Code Paths | API Endpoints | Tests | Status | Gaps / Notes |
|---|---|---|---|---|---|---|---|
| LS-08 | Multilingual OCR | P0 | `backend/vision.py`, `backend/vision_models/{eng,hin}.traineddata`, `backend/node_vision.py`, `server/ocr.ts` | Internal pipeline | `tests/test_vision_ocr.py`, `tests/node/ocr.test.ts` | `partial` | Python integrates Tesseract (English + Hindi/Devanagari traineddata bundled) and PaddleOCR adapter interface (`OCR_ENGINE`, `PADDLE_MODEL_DIR`). Live PaddleOCR and physical Hindi corpus unverified. Node preview container lacks Tesseract and falls back to byte-hashed samples. |
| LS-09 | Label element tagging | P0 | `backend/vision_fields.py`, `server/vision.ts` | `GET /api/analyses/{aid}` | `tests/test_vision.py`, `tests/test_vision_ocr.py` | `partial` | Tags product name, quantity, MRP, dates, batch, manufacturer, consumer care, FSSAI, ingredients. Python test covers 32/33 synthetic fields; raw OCR always preserved for review. |
| LS-10 | Field parsing | P0 | `backend/vision_fields.py`, `server/vision.ts` | `GET /api/analyses/{aid}` | `tests/test_vision.py`, `tests/test_vision_ocr.py` | `verified` | Keeps raw and normalized values separate; ambiguous/unknown values stay `null`/unverified, never guessed. |
| LS-11 | Multi-image merge | P0 | `backend/vision_fields.py`, `backend/engine.py`, `server/engine.ts` | `GET /api/analyses/{aid}` | `tests/test_vision.py`, `tests/test_engine.py` | `verified` | Deduplicates matching observations, retains source refs, routes conflicts to review instead of arbitrary selection. |
| LS-12 | Confidence display | P0 | `frontend/src/Report.tsx`, `backend/views.py`, `server/engine.ts` | `GET /api/analyses/{aid}` | `tests/test_engine.py`, `tests/browser.py` | `verified` | Displays per-field reliability/status, OCR confidence, and evidence region highlights. |
| LS-13 | Context classification | P0 | `backend/main.py`, `backend/catalog.py`, `frontend/src/Intake.tsx` | `POST /api/analyses`, `GET /api/regions` | `tests/test_catalog.py`, `tests/test_flow.py` | `verified` | Uses user-supplied category, origin/import status, and region; unknown context remains explicit and drives `Unverified`. |
| LS-14 | Evidence provenance | P0 | `backend/vision_fields.py`, `backend/views.py`, `frontend/src/Report.tsx` | `GET /api/analyses/{aid}`, `GET /api/images/{iid}` | `tests/test_flow.py`, `tests/test_engine.py` | `verified` | Structured fields link to `image_id`, normalized bounding box, raw OCR text, and engine metadata. |

---

## P0 Features — Rules-as-Data & Regulatory Governance (`LS-15`–`LS-22`)

| ID | Feature | Priority | Existing Code Paths | API Endpoints | Tests | Status | Gaps / Notes |
|---|---|---|---|---|---|---|---|
| LS-15 | Rule repository | P0 | `backend/models.py`, `backend/review.py`, `backend/engine.py`, `server/engine.ts` | `GET /api/rules`, `POST /api/rules` | `tests/test_engine.py`, `tests/test_review.py` | `verified` | Versioned rule records with ID, citation field, effective date, applicability, condition, severity, rationale/suggestion templates, approval status. Active pack is demo-only. |
| LS-16 | Regulation mapping | P0 | `backend/india.py`, `backend/catalog.py`, `server/catalog.ts`, `frontend/src/India.tsx`, `docs/LEGAL_REVIEW.csv` | `GET /api/india`, `PUT /api/india`, `POST /api/india/notes` (Node: `POST /api/india/notes/{id}/review`) | `tests/test_india.py`, `tests/test_catalog.py` | `blocked` | 45 draft India references and territory/date-gated annotation review exist, **but zero provisions have qualified legal sign-off**; state coverage is partial. |
| LS-17 | Product taxonomy | P0 | `backend/catalog.py`, `backend/india.py`, `frontend/src/Intake.tsx` | `POST /api/analyses`, `GET /api/india` | `tests/test_catalog.py`, `tests/test_india.py` | `partial` | Supports core categories/origin/import flags and draft category scopes; full statutory taxonomy requires legal review. |
| LS-18 | Rule selection | P0 | `backend/engine.py`, `server/engine.ts` | Internal pipeline | `tests/test_engine.py`, `tests/test_review.py` | `verified` | Pins exact rule version at job start; separates excluded/non-applicable rules from unknown applicability (`Unverified`). |
| LS-19 | Deterministic evaluation | P0 | `backend/engine.py`, `server/engine.ts` | Internal pipeline | `tests/test_engine.py`, `tests/test_engine_admin.py` | `verified` | Whitelisted deterministic operators only; no arbitrary code execution. |
| LS-20 | Prioritization | P0 | `backend/engine.py`, `frontend/src/Report.tsx` | `GET /api/analyses/{aid}` | `tests/test_engine.py` | `verified` | Rule severity (`blocking`/`advisory`) independent of OCR confidence; `Report.tsx` now deterministically sorts by outcome then severity. |
| LS-21 | Draft/publish rules | P0 (Should) | `backend/review.py`, `frontend/src/Rules.tsx`, `server.ts` | `POST /api/rules`, `PUT /api/rules/{version}`, `POST /api/rules/{version}/validate`, `POST /api/rules/{version}/publish` | `tests/test_review.py`, `tests/node/http.test.ts` | `verified` | Maintainer drafts, validates fixtures, publishes immutable version with audit event. Node `POST /api/rules/:version/publish` updated to enforce `expected_digest` returning `409` on conflict (parity with Python). |
| LS-22 | Legal source tracking | P0 | `backend/india.py`, `backend/review.py`, `docs/LEGAL_REVIEW.csv` | `GET /api/india`, `GET /api/rules` | `tests/test_india.py`, `tests/test_review.py` | `partial` | Schema tracks title, section, URL, effective date, review date, approver; legal entries remain draft/unverified pending domain sign-off. |

---

## P0 Features — Confidence, Compliance & Human Review (`LS-23`–`LS-29`)

| ID | Feature | Priority | Existing Code Paths | API Endpoints | Tests | Status | Gaps / Notes |
|---|---|---|---|---|---|---|---|
| LS-23 | Confidence scoring | P0 | `backend/engine.py`, `backend/vision_fields.py`, `server/engine.ts` | `GET /api/analyses/{aid}` | `tests/test_engine.py` | `partial` | Uses 0–1 OCR confidence with visible components; formal statistical calibration against consented real corpus pending (TBD-04). |
| LS-24 | Threshold gating | P0 | `backend/engine.py`, `server/engine.ts` | Internal pipeline | `tests/test_engine.py` | `verified` | Below-threshold, missing, or conflicting values become `Unverified` (never fabricated certainty). Thresholds configurable; domain sign-off pending. |
| LS-25 | Status assignment | P0 | `backend/engine.py`, `server/engine.ts` | `GET /api/analyses/{aid}` | `tests/test_engine.py` | `verified` | Deterministic `Pass`/`Fail`/`Warning`/`Unverified` per check; job failure remains separate from compliance failure. |
| LS-26 | Overall result | P0 | `backend/engine.py`, `server/engine.ts`, `frontend/src/Report.tsx` | `GET /api/analyses/{aid}` | `tests/test_engine.py` | `verified` | Never reports compliant when zero approved checks ran; preserves mixed `Fail` + `Unverified` counts and demo disclaimer. Proposed precedence awaits TBD-05 sign-off. |
| LS-27 | Explain finding | P0 | `backend/engine.py`, `backend/views.py`, `frontend/src/Report.tsx` | `GET /api/analyses/{aid}` | `tests/test_engine.py`, `tests/test_flow.py` | `verified` | Attaches inputs, evidence refs, pinned rule version, and rationale (including why `Unverified`). |
| LS-28 | Review flag | P0 | `backend/review.py`, `backend/engine.py`, `frontend/src/Review.tsx` | `POST /api/analyses/{aid}/flags` | `tests/test_review.py` | `verified` | Uncertain/conflicting items flagged separately from rule outcome; no automatic fines/penalties. |
| LS-29 | Review revision | P0 (Proposed) | `backend/review.py`, `frontend/src/Review.tsx`, `server.ts` | `GET /api/inspectors`, `POST /api/analyses/{aid}/assign`, `POST /api/analyses/{aid}/flags/{fid}/decide` | `tests/test_review.py`, `tests/node/http.test.ts` | `verified` | Authorised reviewer inspects crop, decides/corrects with reason, produces linked immutable revision while preserving original report snapshot. Formal policy sign-off pending (TBD-07). |

---

## P0 Features — Reporting, History & Basic Administration (`LS-30`–`LS-37`)

| ID | Feature | Priority | Existing Code Paths | API Endpoints | Tests | Status | Gaps / Notes |
|---|---|---|---|---|---|---|---|
| LS-30 | Compliance report | P0 | `frontend/src/Report.tsx`, `backend/views.py`, `server.ts` | `GET /api/analyses/{aid}` | `tests/test_flow.py`, `tests/browser.py` | `verified` | Shows context, analysis ID, timestamp, rule version, overall status, counts, per-check rationale/suggestion, and screening disclaimer. |
| LS-31 | Evidence gallery | P0 | `frontend/src/Report.tsx`, `backend/main.py`, `server.ts` | `GET /api/images/{iid}` | `tests/test_flow.py`, `tests/browser.py` | `verified` | Renders original images with annotated bounding boxes, OCR text, zoom, and explicit reason when no region exists. Uses `apiUrl()`. |
| LS-32 | Violation summary | P0 | `frontend/src/Report.tsx` | Client view over `GET /api/analyses/{aid}` | `compile_applet`, `lint_applet` | `verified` | Enhanced with 4-way filter (`All`, `Failed`, `Needs review`, `Unverified`) and deterministic sort by outcome (`Fail` > `Unverified` > `Warning` > `Pass`) then severity (`blocking` > `advisory`). |
| LS-33 | Corrective suggestions | P0 | `backend/engine.py`, `server/engine.ts`, `frontend/src/Report.tsx` | `GET /api/analyses/{aid}` | `tests/test_engine.py` | `verified` | Rule-linked suggestion templates (e.g., clearer side photo for uncertainty); no invented legal obligations. |
| LS-34 | PDF export | P0 (Must) | `backend/pdf.py`, `server/ocr.ts`, `server/pdf.ts`, `frontend/src/Report.tsx` | `GET /api/analyses/{aid}/report.pdf` | `tests/test_flow.py`, `tests/node/http.test.ts` | `verified` | Authorised download from saved snapshot; export errors keep report intact. `Report.tsx` updated with `credentials: 'same-origin'`, `401` session-expired dispatch, server error detail surfacing. Node preview uses pure-Node PDF 1.4 writer when Python `reportlab` is absent (full embedded images/Devanagari glyphs require Python `pdf.py` + `NOTO_FONT_DIR`). |
| LS-35 | Inspection history | P0 (Should) | `backend/main.py`, `backend/views.py`, `frontend/src/Workspace.tsx` | `GET /api/analyses` | `tests/test_flow.py`, `tests/node/http.test.ts` | `verified` | Persists scans, reports, ownership; survives reload. Lists only own/assigned records. |
| LS-36 | Audit logs | P0 | `backend/review.py`, `backend/admin.py`, `server/store.ts` | Internal / admin views | `tests/test_review.py`, `tests/test_engine_admin.py` | `verified` | Logs actor, action, target, timestamp, outcome for rule publication, review, and admin events without secrets. |
| LS-37 | Access controls | P0 | `backend/account.py`, `backend/identity.py`, `backend/main.py`, `server/auth.ts`, `server.ts`, `frontend/src/Login.tsx` | `POST /api/login`, `POST /api/logout`, `GET /api/me`, `GET /api/oidc`, `GET/POST /api/demo` | `tests/test_flow.py`, `tests/test_special.py`, `tests/node/http.test.ts` | `partial` | Role/owner/assignment isolation and logout invalidation enforced. Demo accounts gated by `LABELSURE_DEMO=1`. Enterprise OIDC, HTTPS ingress, and independent security audit remain pending. |

---

## P1 Features — SIH Expansion (`LS-38`–`LS-57`)

| ID | Feature | Priority | Existing Code Paths | API Endpoints | Tests | Status | Gaps / Notes |
|---|---|---|---|---|---|---|---|
| LS-38 | Live mobile capture | P1 | `frontend/src/Intake.tsx` (`CameraDialog`), `frontend/public/manifest.webmanifest` | Reuses `POST /api/analyses/{aid}/images` | `tests/browser.py` | `partial` | Browser `getUserMedia` capture, denied-permission fallback, and mobile upload work in desktop/headless tests; physical phone camera & HTTPS field validation pending. |
| LS-39 | More scripts | P1 | `backend/vision.py`, `backend/vision_models/hin.traineddata` | Internal pipeline | `tests/test_vision_ocr.py` | `partial` | English + Hindi/Devanagari bundled for Python/Tesseract. Additional Indian scripts require benchmarked datasets and models (TBD-02). |
| LS-40 | Barcode/digital label | P1 | `backend/vision_codes.py`, `server/integrations.ts` | `POST /api/analyses/{aid}/images` | `tests/test_vision.py`, `tests/node/http.test.ts` | `partial` | Barcode format/check-digit extraction implemented; **live external product catalogue lookup is blocked** (`ENABLE_PRODUCT_LOOKUP` off, no authorized provider). |
| LS-41 | Bulk upload | P1 | `backend/operations.py`, `frontend/src/Operations.tsx`, `server.ts` | `POST /api/batches/validate`, `POST/GET /api/batches`, `GET /api/batches/{batch_id}`, `POST /api/batches/{batch_id}/rows/{analysis_id}/{action}`, `GET /api/batches/{batch_id}/summary.csv` | `tests/test_operations.py`, `tests/node/http.test.ts` | `verified` | Manifest validation, per-SKU jobs, row retry/cancel, CSV export (now via `apiUrl()`). |
| LS-42 | External partner APIs | P1 | `backend/operations.py`, `frontend/src/Operations.tsx`, `server.ts` | `GET/POST /api/partner-keys`, `DELETE /api/partner-keys/{token_id}`, `POST /api/v1/submissions`, `GET /api/v1/submissions/{analysis_id}`, `GET /api/v1/submissions/{analysis_id}/report` | `tests/test_operations.py`, `tests/node/http.test.ts` | `partial` | Scoped sandbox tokens, tenant isolation, idempotency, partner fetch (now via `apiUrl()`). Signed webhook callbacks and production rate/quota gateway unverified. |
| LS-43 | Marketplace pre-listing | P1 | `backend/operations.py`, `server/integrations.ts`, `frontend/src/Operations.tsx` | `POST /api/v1/prelisting` | `tests/test_operations.py` | `partial` | Pre-listing comparison endpoint works with uploaded photos; **live marketplace connector is blocked** (`ENABLE_MARKETPLACE` off, no authorized credentials). |
| LS-44 | JSON export | P1 | `backend/main.py`, `frontend/src/Report.tsx`, `server.ts` | `GET /api/analyses/{aid}/report.json` | `tests/test_flow.py`, `tests/node/http.test.ts` | `verified` | Private authenticated snapshot export matching UI/PDF; `Report.tsx` uses `apiUrl()` and handles `401`/errors. |
| LS-45 | Nutrient extraction | P1 | `backend/special.py`, `frontend/src/Special.tsx`, `server.ts` | `GET /api/nutrition/{analysis_id}` | `tests/test_special.py` | `partial` | Single-column panel arithmetic and provenance regions verified on synthetic fixtures; annotated real-world table dataset pending. |
| LS-46 | Nutrient normalisation | P1 | `backend/special.py`, `frontend/src/Special.tsx` | `GET /api/nutrition/{analysis_id}` | `tests/test_special.py` | `verified` | Converts to per 100 g/ml only when serving size and basis are known; preserves raw values and half-up rounding. |
| LS-47 | Nutrition scoring | P1 | `backend/special.py`, `server/integrations.ts` | Disabled (`ENABLE_NUTRITION_SCORE` off) | none | `blocked` | Requires versioned, domain-approved scoring rubric; intentionally disabled. |
| LS-48 | Nutrition insights/report | P1 | `frontend/src/Special.tsx`, `backend/special.py` | `GET /api/nutrition/{analysis_id}` | `tests/test_special.py` | `partial` | Displays extracted/converted values separately from LMPC screening status; scoring insights unavailable until LS-47 rubric is approved. |
| LS-49 | Food-specific checks | P1 | `backend/india.py`, `backend/vision_fields.py`, `docs/LEGAL_REVIEW.csv` | `GET /api/india` | `tests/test_india.py` | `blocked` | FSSAI licence/ingredient prompts exist as draft references only; requires verified FSSAI regulatory pack (`ENABLE_LEGAL_PACKS` off). |
| LS-50 | IoT weighing integration | P1 | `backend/special.py`, `server/integrations.ts`, `frontend/src/Special.tsx` | `GET/POST /api/scale/{analysis_id}` | `tests/test_special.py` | `blocked` | Simulator validation only; **real calibrated weighing device driver/hardware absent** (`ENABLE_SCALE` off). |
| LS-51 | MPE evaluation | P1 | `backend/special.py` | `GET/POST /api/scale/{analysis_id}` | `tests/test_special.py` | `blocked` | Arithmetic works on simulator data; regulatory tolerance/sampling rule approval and calibrated hardware pending. |
| LS-52 | Physical font/placement | P1 | `backend/vision.py`, `docs/LEGAL_REVIEW.csv` | none | none | `blocked` | Cannot establish millimetres from uncalibrated pixels alone; requires physical reference scale or verified packaging dimensions. |
| LS-53 | Admin dashboard | P1 | `backend/operations.py`, `frontend/src/Operations.tsx`, `server.ts` | `GET /api/analytics` | `tests/test_operations.py` | `verified` | Scoped counts, rule/severity/status trends, review backlog, date/category/version filters, explicit denominators. |
| LS-54 | Geo heatmaps | P1 | `backend/operations.py`, `frontend/src/Operations.tsx` | `GET /api/analytics`, `GET /api/regions` | `tests/test_operations.py` | `partial` | Opt-in state/UT suppression (`REGION_MIN_COUNT`) and schematic tile grid verified; geographic map tiles and live regional consent rollout pending. |
| LS-55 | Notifications | P1 | `backend/account.py`, `frontend/src/Account.tsx`, `server.ts` | `GET /api/notifications`, `POST /api/notifications/{notice_id}/read` | `tests/test_special.py`, `tests/node/http.test.ts` | `partial` | In-app notifications and unread badge work with polling; email/SMS delivery channels not configured. |
| LS-56 | Complaint system | P1 | `backend/special.py`, `frontend/src/Special.tsx`, `server.ts` | `GET/POST /api/complaints`, `GET /api/complaints/{receipt_id}`, `POST /api/complaints/{receipt_id}/triage` | `tests/test_special.py`, `tests/node/http.test.ts` | `verified` | Photo complaint, consent check, private receipt ID, duplicate candidates, escalation routing, assigned-officer triage. Live desk routing (`COMPLAINT_ROUTES`) & NCH integration unverified. |
| LS-57 | Feedback loop | P1 | `backend/account.py`, `backend/review.py` | `POST /api/feedback` | `tests/test_special.py` | `partial` | Captures user/reviewer feedback without auto-modifying rules/models; curated dataset export pipeline for model retraining not built. |

---

## P2 Features — Optional Enhancements (`LS-58`–`LS-63`)

| ID | Feature | Priority | Existing Code Paths | API Endpoints | Tests | Status | Gaps / Notes |
|---|---|---|---|---|---|---|---|
| LS-58 | Label remediation | P2 | `backend/review.py`, `frontend/src/Report.tsx` | `POST /api/analyses/{aid}/rescan` | `tests/test_review.py` | `deferred` | Rescan/revision links exist; side-by-side prior-vs-revised remediation checklist deferred. |
| LS-59 | Product catalogue | P2 | none | none | none | `deferred` | Reusable SKU/versioned identity catalogue not implemented; requires authorized identity strategy. |
| LS-60 | Rule change alerts | P2 | `backend/review.py`, `backend/account.py` | none | none | `deferred` | Automated notifications to affected users on new rule publication not implemented. |
| LS-61 | Offline capture | P2 | `frontend/public/sw.js`, `frontend/public/offline.html`, `frontend/public/manifest.webmanifest` | none | none | `deferred` | Basic PWA shell/offline page present; encrypted local upload queue + background sync deferred. |
| LS-62 | Explainable visual comparison | P2 | none | none | none | `deferred` | Side-by-side revision diff of bounding boxes and values deferred. |
| LS-63 | Team workspace | P2 | none | none | none | `deferred` | Multi-tenant organisation seats and RBAC administration deferred. |

---

## Candidate Declaration & Rule-Check Catalogue (`R-01`–`R-13`)

> All entries below are **candidate checks** from `LS-DEV-001` §7, **not legally validated active rules**. Production enforcement is blocked pending qualified legal review (`docs/LEGAL_REVIEW.csv`).

| Rule ID | Field / Check | Scope | Existing Code / Fixture | Status | Gaps / Notes |
|---|---|---|---|---|---|
| R-01 | Generic product name | P0 | `backend/vision_fields.py`, `backend/india.py`, `docs/LEGAL_REVIEW.csv` | `partial` | Extracted as candidate field; no approved executable legal rule active. |
| R-02 | Net quantity | P0 | `backend/vision_fields.py`, `backend/engine.py` (`DEMO-QTY`) | `partial` | Active only as illustrative `DEMO-QTY` check; legal unit/format/placement thresholds pending review. |
| R-03 | MRP | P0 | `backend/vision_fields.py`, `backend/engine.py` (`DEMO-MRP`) | `partial` | Active only as illustrative `DEMO-MRP` check; tax-inclusive wording rules pending legal review. |
| R-04 | Unit sale price (USP) | P0 (after review) | `backend/india.py`, `docs/LEGAL_REVIEW.csv` | `missing` | Draft reference only; calculation/rounding rule awaiting domain approval. |
| R-05 | Manufacture/packing/import date | P0 | `backend/vision_fields.py`, `backend/engine.py` (`DEMO-DATE`) | `partial` | Active only as illustrative `DEMO-DATE` check; calendar/ambiguity legal applicability pending review. |
| R-06 | Best-before / use-by | P0 candidate | `backend/vision_fields.py`, `backend/india.py` | `partial` | Extraction candidate present; food-specific consistency rule pending legal review. |
| R-07 | Batch / lot | P0 candidate | `backend/vision_fields.py`, `backend/india.py` | `partial` | Extraction candidate present; conditional applicability pending legal review. |
| R-08 | Responsible entity (mfr/packer/importer) | P0 | `backend/vision_fields.py`, `backend/india.py` | `partial` | Extraction candidate present; required address components pending legal review. |
| R-09 | Consumer care contact | P0 candidate | `backend/vision_fields.py`, `backend/india.py` | `partial` | Extraction candidate present; no active executable legal rule. |
| R-10 | Country of origin | P0 candidate | `backend/vision_fields.py`, `backend/india.py` | `partial` | Import context tracked; legal enforcement pending approval. |
| R-11 | Placement, units & font height | P1 / limited P0 | `docs/LEGAL_REVIEW.csv` | `blocked` | Pixel sizes cannot verify physical millimetres without calibrated scale/dimensions. |
| R-12 | FSSAI licence / ingredients | P1 / demo candidate | `backend/vision_fields.py`, `backend/india.py`, `docs/LEGAL_REVIEW.csv` | `blocked` | Draft guidance only; requires distinct approved FSSAI rule family. |
| R-13 | Actual quantity / MPE | P1 | `backend/special.py` (simulator only) | `blocked` | Requires calibrated physical measurement device, tare, and approved sampling/tolerance rules. |
