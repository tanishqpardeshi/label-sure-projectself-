# LabelSure Feature Matrix (LS-DEV-001 v1.0 · Phase 3 Statuses)

Maps every feature ID (`LS-01`–`LS-63`) and candidate declaration rule (`R-01`–`R-13`) from `docs/labelsure-reference.md` to existing code, API contracts, tests, gaps, and exact Phase 3 status.

## Status Key

- `VERIFIED_REAL`: Verified working end-to-end with real logic/validation in this runtime.
- `VERIFIED_DEMO_ONLY`: Verified working using demo rules, synthetic fixtures, or demo accounts.
- `IMPLEMENTED_UNTESTED`: Implemented in source code, not executable/verified in this workspace.
- `PARTIALLY_IMPLEMENTED`: Partial capability working; remaining layers/environments pending.
- `BLOCKED_ENVIRONMENT`: Blocked by specific runtime/tooling limitations.
- `BLOCKED_EXTERNAL`: Requires external API credentials, datasets, or services not configured.
- `BLOCKED_LEGAL`: Requires qualified legal/domain approval (`docs/LEGAL_REVIEW.csv`).
- `BLOCKED_HARDWARE`: Requires calibrated physical hardware or reference scale.
- `NOT_IMPLEMENTED`: Not yet built.
- `DEFERRED`: P2 optional feature deferred until P0/P1 core is accepted.

> See `docs/IMPLEMENTATION_AUDIT.md` for preview vs production runtime boundaries and `docs/TEST_RESULTS.md` for exact executed test counts. No completion percentages are claimed.

---

## P0 Features — Intake, Capture Quality & Image Processing (`LS-01`–`LS-07`)

| ID | Feature | Priority | Existing Code Paths | API Endpoints | Tests | Status | Gaps / Notes |
|---|---|---|---|---|---|---|---|
| LS-01 | Analysis session | P0 | `backend/main.py`, `backend/models.py`, `server.ts`, `server/store.ts`, `frontend/src/Intake.tsx` | `POST /api/analyses`, `GET /api/analyses/{aid}` | `tests/test_flow.py`, `tests/node/http.test.ts` | `VERIFIED_REAL` | Unique ID, owner, context, timestamps, idempotent submission. |
| LS-02 | Multi-side upload | P0 | `frontend/src/Intake.tsx`, `backend/main.py`, `server.ts` | `POST /api/analyses/{aid}/images`, `DELETE /api/analyses/{aid}/images/{iid}` | `tests/test_flow.py`, live HTTP check | `VERIFIED_REAL` | Multiple side tags, preview, draft delete, mobile empty MIME fix. |
| LS-03 | Secure validation | P0 | `backend/vision.py`, `server/ocr.ts`, `server/security.ts`, `server.ts` | `POST /api/analyses/{aid}/images` | `tests/node/ocr.test.ts` (truncation/rotation/crop pass!), `tests/node/vision.test.ts` | `VERIFIED_REAL` | Phase 2 hardened `server/ocr.ts` fallback to verify PNG/JPEG trailers, extension match, rotation (`0/90/180/270`), and crop bounds; full pixel re-encode requires Python `PIL`. |
| LS-04 | Coverage & quality | P0 (Proposed) | `backend/vision_preprocess.py`, `backend/vision_multi.py`, `frontend/src/Intake.tsx`, `frontend/src/Report.tsx` | `POST /api/analyses/{aid}/images`, `GET /api/analyses/{aid}` | `tests/test_phase4_ocr.py`, `tests/test_vision.py` | `VERIFIED_REAL` | Quality scoring (sharpness, low-light, contrast, glare patch, edge clip, blank), retake feedback, and missing-panel prompts verified on synthetic fixtures; real commercial photo tuning pending. |
| LS-05 | Label detection | P0 | `backend/vision.py`, `backend/vision_codes.py`, `server/ocr.ts` | Internal pipeline | `tests/test_vision.py` | `PARTIALLY_IMPLEMENTED` | Whole-image fallback + bounding boxes + optional OpenCV 4-corner perspective helper; TensorFlow detector not trained/installed. |
| LS-06 | Preprocessing | P0 (Proposed) | `backend/vision.py`, `backend/vision_preprocess.py`, `backend/node_vision.py`, `server/ocr.ts` | Internal pipeline | `tests/test_phase4_ocr.py`, `tests/test_vision_ocr.py`, `tests/node/ocr.test.ts` | `VERIFIED_REAL` | EXIF transpose, rotation, crop, conditional gamma/autocontrast/unsharp/deskew with inverse box mapping, and clean `--psm 7` line crop upscaling verified. |
| LS-07 | Async processing | P0 | `backend/worker.py`, `server.ts`, `frontend/src/Workspace.tsx` | `POST /api/analyses/{aid}/submit`, `GET /api/analyses/{aid}`, `POST /api/analyses/{aid}/retry`, `POST /api/analyses/{aid}/rescan` | `tests/test_flow.py`, live Compose worker + 5x concurrency E2E | `VERIFIED_REAL` | Dedicated `worker` container with PostgreSQL job leases, retries, and 5x concurrent isolation verified live. |

---

## P0 Features — OCR & Structured Data Extraction (`LS-08`–`LS-14`)

| ID | Feature | Priority | Existing Code Paths | API Endpoints | Tests | Status | Gaps / Notes |
|---|---|---|---|---|---|---|---|
| LS-08 | Multilingual OCR | P0 | `backend/vision.py`, `backend/vision_currency.py`, `backend/vision_models/{eng,hin}.traineddata`, `requirements-paddle.txt`, `scripts/setup_ocr_models.{sh,ps1}`, `server/ocr.ts` | Internal pipeline | `tests/test_phase4_5_ocr.py`, `tests/test_phase4_ocr.py`, `tests/test_vision_ocr.py`, `tests/node/ocr.test.ts`, `benchmarks/ocr_benchmark.py` | `VERIFIED_REAL` | Phase 4.5 (`61267ce`): Tesseract `eng+hin` + selective `--psm 3` (`64–83%` skipped) + `--psm 13` + pixel NCC `₹`/`INR` verifier → `Synthetic v1` `269/288 (93.40%, MRP 42/46=91.30%, 0 FP)`, independent `Challenge v2b` `168/175 (96.00%, MRP 25/27=92.59%, 0 FP, 2.88 s)`. Rec-only `hybrid` peak RSS `521–928 MB`. Real photo corpus (`0/50`) remains `BLOCKED_EXTERNAL`. |
| LS-09 | Label element tagging | P0 | `backend/vision_fields.py`, `server/vision.ts` | `GET /api/analyses/{aid}` | `tests/test_phase4_5_ocr.py`, `tests/test_phase4_ocr.py`, `tests/test_vision.py`, `tests/node/screening.test.ts` (`33/33`) | `PARTIALLY_IMPLEMENTED` | Explicit-label expansion (30+ keys) + multi-line `MRP:`/`Product Name:` continuation; `"Imported Pasta"` regex edge case & real photo corpus pending. |
| LS-10 | Field parsing | P0 | `backend/vision_fields.py`, `backend/vision_currency.py`, `server/vision.ts` | `GET /api/analyses/{aid}` | `tests/test_phase4_5_ocr.py`, `tests/test_phase4_ocr.py`, `tests/test_vision.py` | `VERIFIED_DEMO_ONLY` | Raw/normalized kept separate; Hindi tax-inclusive, offer-price, phone/code, `O/0`/`I/1`/`S/5`/`B/8`, truncated-date colon, and zero-MRP fragment guards; no blind character rewrites. |
| LS-11 | Multi-image merge | P0 | `backend/vision_multi.py`, `backend/vision_fields.py`, `backend/engine.py`, `server/engine.ts` | `GET /api/analyses/{aid}` | `tests/test_phase4_ocr.py`, `tests/test_engine.py`, live E2E | `VERIFIED_REAL` | 8 panel labels, SHA-256 + dHash duplicate detection, quality ranking, missing-panel prompts, and variant/MRP conflict preservation. |
| LS-12 | Confidence display | P0 | `backend/calibration.py`, `frontend/src/Report.tsx`, `backend/views.py`, `server/engine.ts` | `GET /api/analyses/{aid}` | `tests/test_phase4_ocr.py`, Playwright UI check | `VERIFIED_REAL` | Default `0.85` threshold preserved; low-confidence highlights, script, and image quality readout; confidence calibration awaits `>=30` real samples (`UNCALIBRATED`). |
| LS-13 | Context classification | P0 | `backend/main.py`, `backend/catalog.py`, `frontend/src/Intake.tsx` | `POST /api/analyses`, `GET /api/regions` | `tests/test_catalog.py` | `VERIFIED_REAL` | Unknown context stays explicit and routes to `UNVERIFIED`. |
| LS-14 | Evidence provenance | P0 | `backend/vision.py`, `backend/vision_fields.py`, `backend/views.py`, `frontend/src/Report.tsx` | `GET /api/analyses/{aid}`, `GET /api/images/{iid}` | `tests/test_phase4_ocr.py`, `tests/service_profile.py`, Playwright UI check | `VERIFIED_REAL` | Preserves `raw_text`, `normalized_text`, `polygon`, `script`, `engine`, and `recovery` re-check metadata linked to private MinIO evidence boxes. |

---

## P0 Features — Rules-as-Data & Regulatory Governance (`LS-15`–`LS-22`)

| ID | Feature | Priority | Existing Code Paths | API Endpoints | Tests | Status | Gaps / Notes |
|---|---|---|---|---|---|---|---|
| LS-15 | Rule repository | P0 | `backend/models.py`, `backend/compliance.py`, `backend/compliance_api.py`, `backend/review.py`, `backend/engine.py`, `server/engine.ts` | `GET /api/rules`, `POST /api/rules`, `GET/POST/PUT /api/compliance/rules*` | `tests/test_phase5_compliance.py`, `tests/test_engine.py`, `tests/test_review.py` | `VERIFIED_DEMO_ONLY` | Phase 5 adds `regulatory_frameworks`, `regulatory_sources`, `compliance_rule_records`, `rule_test_fixtures`, `compliance_approvals` (Alembic `a9f3e2c1b4d8`). Normal reports still run demo pack only; `0` statutory rules active. |
| LS-16 | Regulation mapping | P0 | `backend/india.py`, `backend/compliance_api.py`, `backend/catalog.py`, `frontend/src/CompliancePanel.tsx`, `frontend/src/India.tsx`, `docs/LEGAL_REVIEW.csv`, `docs/REGULATORY_SOURCE_REGISTER.md` | `GET /api/compliance/registry`, `GET /api/india`, `PUT /api/india`, `POST /api/india/notes` | `tests/test_phase5_compliance.py`, `tests/test_india.py` | `BLOCKED_LEGAL` | All 45 entries preserved: `43` `SOURCE_VERIFIED`, `2` `SOURCE_IDENTIFIED` (`PC-04`, `KL-01`), `45` `PENDING_HUMAN_REVIEW`, `0` `APPROVED`/`ACTIVE`. |
| LS-17 | Product taxonomy | P0 | `backend/catalog.py`, `backend/compliance.py`, `backend/india.py`, `frontend/src/Intake.tsx` | `POST /api/analyses`, `GET /api/india` | `tests/test_phase5_compliance.py`, `tests/test_catalog.py` | `PARTIALLY_IMPLEMENTED` | Draft applicability categories (`food`, `domestic`/`imported`, `retail`/`industrial`, `pre-packaged`) wired; statutory taxonomy awaits legal review. |
| LS-18 | Rule selection | P0 | `backend/compliance.py` (`evaluate_applicability`), `backend/engine.py`, `server/engine.ts` | `POST /api/compliance/sandbox/evaluate` | `tests/test_phase5_compliance.py`, `tests/test_engine.py` | `VERIFIED_DEMO_ONLY` | 5 applicability states (`APPLICABLE`/`NOT_APPLICABLE`/`EXEMPT`/`CONTEXT_REQUIRED`/`SOURCE_PENDING`) + effective-date boundaries; pins rule version at run time. |
| LS-19 | Deterministic evaluation | P0 | `backend/compliance.py` (`CONTROLLED_OPERATORS`), `backend/engine.py`, `server/engine.ts` | `POST /api/compliance/sandbox/evaluate` | `tests/test_phase5_compliance.py` (`35/35` fixtures), `tests/test_engine.py` | `VERIFIED_DEMO_ONLY` | 16 whitelisted controlled operators (no arbitrary code execution); draft rules demote `Fail`→`Warning` and never emit `"Compliant"` with zero approved rules. |
| LS-20 | Prioritization | P0 | `backend/engine.py`, `backend/compliance.py`, `frontend/src/Report.tsx` | `GET /api/analyses/{aid}` | `compile_applet`, browser check | `VERIFIED_REAL` | Deterministic sort by outcome then severity (`blocking` > `advisory`). |
| LS-21 | Draft/publish rules | P0 (Should) | `backend/compliance_api.py`, `backend/review.py`, `frontend/src/Rules.tsx`, `frontend/src/CompliancePanel.tsx`, `server.ts` | `POST /api/compliance/rules/{id}/{fixtures/run,submit,decision,publish,retire}`, `GET /api/compliance/rules/{id}/history`, `POST /api/rules/{version}/publish` | `tests/test_phase5_compliance.py`, `tests/test_review.py` | `VERIFIED_DEMO_ONLY` | `maintainer` RBAC, separation of duties (no self-approval), `SOURCE_VERIFIED`-only approval gate, `APPROVED`-only publish superseding prior version while preserving historical snapshots. |
| LS-22 | Legal source tracking | P0 | `backend/compliance_api.py`, `backend/india.py`, `backend/review.py`, `docs/LEGAL_REVIEW.csv`, `docs/REGULATORY_SOURCE_REGISTER.md` | `GET /api/compliance/registry`, `GET /api/india`, `GET /api/rules` | `tests/test_phase5_compliance.py`, `tests/test_india.py` | `BLOCKED_LEGAL` | `43/45` `SOURCE_VERIFIED`, `2/45` `SOURCE_IDENTIFIED` (`PC-04`, `KL-01`); zero fabricated reviewer identities or approvals (`0/45` approved). |

---

## P0 Features — Confidence, Compliance & Human Review (`LS-23`–`LS-29`)

| ID | Feature | Priority | Existing Code Paths | API Endpoints | Tests | Status | Gaps / Notes |
|---|---|---|---|---|---|---|---|
| LS-23 | Confidence scoring | P0 | `backend/engine.py`, `backend/vision_fields.py`, `server/engine.ts` | `GET /api/analyses/{aid}` | `tests/test_engine.py` | `PARTIALLY_IMPLEMENTED` | 0–1 score visible; statistical calibration pending (TBD-04). |
| LS-24 | Threshold gating | P0 | `backend/engine.py`, `server/engine.ts` | Internal pipeline | `tests/test_engine.py` | `VERIFIED_DEMO_ONLY` | Below-threshold/missing/conflicting values return `UNVERIFIED`. |
| LS-25 | Status assignment | P0 | `backend/engine.py`, `server/engine.ts` | `GET /api/analyses/{aid}` | `tests/test_engine.py` | `VERIFIED_DEMO_ONLY` | Four statuses (`PASS`/`FAIL`/`WARNING`/`UNVERIFIED`); job failure kept separate. |
| LS-26 | Overall result | P0 | `backend/engine.py`, `server/engine.ts`, `frontend/src/Report.tsx` | `GET /api/analyses/{aid}` | `tests/test_engine.py` | `VERIFIED_DEMO_ONLY` | Never marks compliant with zero checks; TBD-05 precedence pending sign-off. |
| LS-27 | Explain finding | P0 | `backend/engine.py`, `backend/views.py`, `frontend/src/Report.tsx` | `GET /api/analyses/{aid}` | Browser check | `VERIFIED_REAL` | Inputs, evidence refs, pinned rule version, rationale always shown. |
| LS-28 | Review flag | P0 | `backend/review.py`, `backend/engine.py`, `frontend/src/Review.tsx` | `POST /api/analyses/{aid}/flags` | `tests/test_review.py` | `VERIFIED_DEMO_ONLY` | Uncertain findings flagged independently of rule outcome. |
| LS-29 | Review revision | P0 (Proposed) | `backend/review.py`, `frontend/src/Review.tsx`, `server.ts` | `GET /api/inspectors`, `POST /api/analyses/{aid}/assign`, `POST /api/analyses/{aid}/flags/{fid}/decide` | `tests/test_review.py` | `VERIFIED_DEMO_ONLY` | Linked immutable revisions; TBD-07 policy sign-off pending. |

---

## P0 Features — Reporting, History & Basic Administration (`LS-30`–`LS-37`)

| ID | Feature | Priority | Existing Code Paths | API Endpoints | Tests | Status | Gaps / Notes |
|---|---|---|---|---|---|---|---|
| LS-30 | Compliance report | P0 | `frontend/src/Report.tsx`, `backend/views.py`, `server.ts` | `GET /api/analyses/{aid}` | Browser check | `VERIFIED_REAL` | Disclaimer, watermark, context, rule version, counts, actions. |
| LS-31 | Evidence gallery | P0 | `frontend/src/Report.tsx`, `backend/main.py`, `server.ts` | `GET /api/images/{iid}` | Browser check, live HTTP | `VERIFIED_REAL` | Annotated boxes, crop zoom, side switch, `apiUrl()`. |
| LS-32 | Violation summary | P0 | `frontend/src/Report.tsx` | Client view | Browser check | `VERIFIED_REAL` | 4-way filter (`All`, `Failed`, `Needs review`, `Unverified`) + severity sort. |
| LS-33 | Corrective suggestions | P0 | `backend/engine.py`, `server/engine.ts`, `frontend/src/Report.tsx` | `GET /api/analyses/{aid}` | Browser check | `VERIFIED_REAL` | Rule-linked templates; no invented obligations. |
| LS-34 | PDF export | P0 (Must) | `backend/pdf.py`, `server/ocr.ts`, `server/pdf.ts`, `frontend/src/Report.tsx` | `GET /api/analyses/{aid}/report.pdf` | `tests/smoke.py`, `tests/service_profile.py`, E2E ReportLab check (`73,449` bytes, 5 pages, 4 crops, `₹` + Devanagari) | `VERIFIED_REAL` | ReportLab PDF verified live via FastAPI with embedded crops, `₹`, Devanagari, watermark, disclaimer, and no internal Docker hostnames. Node ASCII fallback remains preview-only. |
| LS-35 | Inspection history | P0 (Should) | `backend/main.py`, `backend/views.py`, `frontend/src/Workspace.tsx` | `GET /api/analyses` | Live HTTP, Playwright E2E, `web`/`db`/`objects` restart test | `VERIFIED_REAL` | Verified persisted across `docker compose restart web` and `docker compose restart db objects` on PostgreSQL 16 + MinIO. |
| LS-36 | Audit logs | P0 | `backend/review.py`, `backend/admin.py`, `server/store.ts` | Internal / admin views | `tests/test_review.py` | `VERIFIED_DEMO_ONLY` | No secrets logged; Postgres persistence unverified here. |
| LS-37 | Access controls | P0 | `backend/account.py`, `backend/identity.py`, `backend/config.py`, `server/auth.ts`, `server.ts`, `frontend/src/Login.tsx` | `POST /api/login`, `POST /api/logout`, `GET /api/me`, `GET /api/oidc`, `GET/POST /api/demo` | Live HTTP (`401`/`403` isolation), `tests/test_engine_candidates.py` | `VERIFIED_DEMO_ONLY` | CSRF, cookies, owner checks, logout invalidation verified; OIDC, HTTPS & pen-test pending. |

---

## P1 Features — Extended Platform Expansion (`LS-38`–`LS-57`)

| ID | Feature | Priority | Existing Code Paths | API Endpoints | Tests | Status | Gaps / Notes |
|---|---|---|---|---|---|---|---|
| LS-38 | Live mobile capture | P1 | `frontend/src/Intake.tsx`, `frontend/public/manifest.webmanifest` | `POST /api/analyses/{aid}/images` | `tests/browser.py` | `PARTIALLY_IMPLEMENTED` | Physical phone + HTTPS field test pending. |
| LS-39 | More scripts | P1 | `backend/vision.py` | Internal pipeline | `tests/test_vision_ocr.py` | `BLOCKED_EXTERNAL` | `tam`/`ben`/`tel` need datasets & models. |
| LS-40 | Barcode/digital label | P1 | `backend/vision_codes.py`, `server/integrations.ts` | `POST /api/analyses/{aid}/images` | `tests/node/production.test.ts` | `BLOCKED_EXTERNAL` | Checksum validation works; live catalogue API unconfigured. |
| LS-41 | Bulk upload | P1 | `backend/operations.py`, `frontend/src/Operations.tsx`, `server.ts` | `POST /api/batches/*`, `GET /api/batches/*` | `tests/test_operations.py` | `VERIFIED_REAL` | CSV manifest validation, retry/cancel, CSV export via `apiUrl()`. |
| LS-42 | External partner APIs | P1 | `backend/operations.py`, `frontend/src/Operations.tsx`, `server.ts` | `/api/partner-keys`, `/api/v1/submissions*` | `tests/test_operations.py` | `BLOCKED_EXTERNAL` | Sandbox works; signed webhooks & production rate gateway unconfigured. |
| LS-43 | Marketplace pre-listing | P1 | `backend/operations.py`, `server/integrations.ts` | `POST /api/v1/prelisting` | `tests/test_operations.py` | `BLOCKED_EXTERNAL` | Live marketplace credentials absent (`ENABLE_MARKETPLACE` off). |
| LS-44 | JSON export | P1 | `backend/main.py`, `frontend/src/Report.tsx`, `server.ts` | `GET /api/analyses/{aid}/report.json` | Live HTTP | `VERIFIED_REAL` | Private snapshot JSON matching UI/PDF. |
| LS-45 | Nutrient extraction | P1 | `backend/special.py`, `frontend/src/Special.tsx` | `GET /api/nutrition/{analysis_id}` | `tests/test_special.py` | `PARTIALLY_IMPLEMENTED` | Single-column parser; real table corpus pending. |
| LS-46 | Nutrient normalisation | P1 | `backend/special.py`, `frontend/src/Special.tsx` | `GET /api/nutrition/{analysis_id}` | `tests/test_special.py` | `VERIFIED_DEMO_ONLY` | Half-up conversion verified on fixtures. |
| LS-47 | Nutrition scoring | P1 | `backend/special.py`, `server/integrations.ts` | Disabled | none | `BLOCKED_LEGAL` | Needs approved scoring rubric (`ENABLE_NUTRITION_SCORE` off). |
| LS-48 | Nutrition insights/report | P1 | `frontend/src/Special.tsx`, `backend/special.py` | `GET /api/nutrition/{analysis_id}` | `tests/test_special.py` | `PARTIALLY_IMPLEMENTED` | Separate from LMPC status; scoring disabled. |
| LS-49 | Food-specific checks | P1 | `backend/india.py`, `docs/LEGAL_REVIEW.csv` | `GET /api/india` | `tests/test_india.py` | `BLOCKED_LEGAL` | Needs approved FSSAI rule pack (`ENABLE_LEGAL_PACKS` off). |
| LS-50 | IoT weighing integration | P1 | `backend/special.py`, `server/integrations.ts` | `GET/POST /api/scale/{analysis_id}` | `tests/test_special.py` | `BLOCKED_HARDWARE` | Simulator only (`ENABLE_SCALE` off). |
| LS-51 | MPE evaluation | P1 | `backend/special.py` | `GET/POST /api/scale/{analysis_id}` | `tests/test_special.py` | `BLOCKED_HARDWARE` | Needs calibrated scale + statutory tolerance approval. |
| LS-52 | Physical font/placement | P1 | `docs/LEGAL_REVIEW.csv` | none | none | `BLOCKED_HARDWARE` | Needs reference scale / verified dimensions. |
| LS-53 | Admin dashboard | P1 | `backend/operations.py`, `frontend/src/Operations.tsx`, `server.ts` | `GET /api/analytics` | `tests/test_operations.py` | `VERIFIED_REAL` | Scoped metrics, filters, explicit denominators. |
| LS-54 | Geo heatmaps | P1 | `backend/operations.py`, `frontend/src/Operations.tsx` | `GET /api/analytics`, `GET /api/regions` | `tests/test_operations.py` | `PARTIALLY_IMPLEMENTED` | Schematic grid + `REGION_MIN_COUNT` suppression only. |
| LS-55 | Notifications | P1 | `backend/account.py`, `frontend/src/Account.tsx`, `server.ts` | `GET /api/notifications`, `POST /api/notifications/{id}/read` | Live UI/API | `PARTIALLY_IMPLEMENTED` | In-app alerts work; email/SMS provider unconfigured. |
| LS-56 | Complaint system | P1 | `backend/special.py`, `frontend/src/Special.tsx`, `server.ts` | `GET/POST /api/complaints*` | `tests/test_special.py` | `VERIFIED_DEMO_ONLY` | Live desk routing & NCH integration unverified. |
| LS-57 | Feedback loop | P1 | `backend/account.py`, `backend/review.py` | `POST /api/feedback` | `tests/test_special.py` | `PARTIALLY_IMPLEMENTED` | Captures feedback; dataset export pipeline not built. |

---

## P2 Features — Optional Enhancements (`LS-58`–`LS-63`)

| ID | Feature | Priority | Existing Code Paths | API Endpoints | Tests | Status | Gaps / Notes |
|---|---|---|---|---|---|---|---|
| LS-58 | Label remediation | P2 | `backend/review.py` | `POST /api/analyses/{aid}/rescan` | `tests/test_review.py` | `DEFERRED` | Not started in Phase 2 stabilization. |
| LS-59 | Product catalogue | P2 | none | none | none | `DEFERRED` | Out of scope for Phase 2. |
| LS-60 | Rule change alerts | P2 | none | none | none | `DEFERRED` | Out of scope for Phase 2. |
| LS-61 | Offline capture | P2 | `frontend/public/sw.js`, `offline.html` | none | none | `DEFERRED` | Basic PWA shell only; encrypted sync deferred. |
| LS-62 | Explainable visual comparison | P2 | none | none | none | `DEFERRED` | Out of scope for Phase 2. |
| LS-63 | Team workspace | P2 | none | none | none | `DEFERRED` | Out of scope for Phase 2. |

---

## Candidate Declaration & Rule-Check Catalogue (`R-01`–`R-13`)

> All 13 entries are implemented as strictly **inactive** draft rules (`active=False`, `PENDING_HUMAN_REVIEW`) in `backend/compliance.py` (alongside legacy definitions in `backend/engine_candidates.py`), seeded into PostgreSQL via `backend/compliance_api.py`, and tracked as `Pending` in `docs/LEGAL_REVIEW.csv` (`0` approved, `0` active).

| Rule ID | Field / Check | Scope | Existing Code / Fixture | Status | Gaps / Notes |
|---|---|---|---|---|---|
| R-01 | Generic product name | P0 | `backend/compliance.py` (`product_identity`, 3 fixtures), `backend/vision_fields.py` | `BLOCKED_LEGAL` | `PC-05` `SOURCE_VERIFIED`, `TESTED_DRAFT`, inactive (`active=False`). |
| R-02 | Net quantity | P0 | `backend/compliance.py` (`net_quantity`, 3 fixtures), `DEMO-QTY` | `BLOCKED_LEGAL` | `PC-06` `SOURCE_VERIFIED`, `TESTED_DRAFT`, inactive; only `DEMO-QTY` runs on normal reports. |
| R-03 | MRP | P0 | `backend/compliance.py` (`mrp_declaration`, 3 fixtures), `DEMO-MRP` | `BLOCKED_LEGAL` | `PC-08` `SOURCE_VERIFIED`, `TESTED_DRAFT`, inactive; only `DEMO-MRP` runs on normal reports. |
| R-04 | Unit sale price (USP) | P0 (after review) | `backend/compliance.py` (`usp_decimal_check`, 3 fixtures), `backend/engine_candidates.py` (`evaluate_usp_candidate`), `tests/test_engine_candidates.py` | `BLOCKED_LEGAL` | `PC-12` `SOURCE_VERIFIED`, `TESTED_DRAFT`, inactive; effective-date boundary tested. |
| R-05 | Manufacture/packing/import date | P0 | `backend/compliance.py` (`date_declaration`, 2 fixtures), `DEMO-DATE` | `BLOCKED_LEGAL` | `PC-07` `SOURCE_VERIFIED`, `TESTED_DRAFT`, inactive; only `DEMO-DATE` runs on normal reports. |
| R-06 | Best-before / use-by | P0 candidate | `backend/compliance.py` (`shelf_life_order`, 3 fixtures), `backend/vision_fields.py` | `BLOCKED_LEGAL` | `FS-09` `SOURCE_VERIFIED` (`FSSAI`), `TESTED_DRAFT`, inactive; non-food excluded. |
| R-07 | Batch / lot | P0 candidate | `backend/compliance.py` (`batch_identifier`, 2 fixtures), `backend/vision_fields.py` | `BLOCKED_LEGAL` | `FS-08` `SOURCE_VERIFIED` (`FSSAI`), `TESTED_DRAFT`, inactive. |
| R-08 | Responsible entity (mfr/packer/importer) | P0 | `backend/compliance.py` (`responsible_entity`, 3 fixtures), `backend/vision_fields.py` | `BLOCKED_LEGAL` | `PC-02` `SOURCE_VERIFIED`, `TESTED_DRAFT`, inactive; domestic vs imported roles checked. |
| R-09 | Consumer care contact | P0 candidate | `backend/compliance.py` (`consumer_care`, 2 fixtures), `backend/vision_fields.py` | `BLOCKED_LEGAL` | `PC-10` `SOURCE_VERIFIED`, `TESTED_DRAFT`, inactive. |
| R-10 | Country of origin | P0 candidate | `backend/compliance.py` (`country_of_origin`, 3 fixtures), `backend/vision_fields.py` | `BLOCKED_LEGAL` | `PC-04` `SOURCE_IDENTIFIED` (exact Rule 6(1)(aa) insertion G.S.R. pending), `TESTED_DRAFT`, inactive; approval blocked until `SOURCE_VERIFIED`. |
| R-11 | Placement, units & font height | P1 / limited P0 | `backend/compliance.py` (`physical_placement`, 2 fixtures), `docs/LEGAL_REVIEW.csv` | `BLOCKED_HARDWARE` | `PC-13` `SOURCE_VERIFIED`, `IMPLEMENTED_DRAFT`, inactive; refuses pixel→mm conversion without calibrated reference scale. |
| R-12 | FSSAI licence / ingredients | P1 / demo candidate | `backend/compliance.py` (`food_specific_fssai`, 3 fixtures), `docs/LEGAL_REVIEW.csv` | `BLOCKED_LEGAL` | `FS-06` `SOURCE_VERIFIED`, separate `FSSAI` framework, `TESTED_DRAFT`, inactive; non-food excluded. |
| R-13 | Actual quantity / MPE | P1 | `backend/compliance.py` (`hardware_mpe`, 3 fixtures), `backend/special.py` | `BLOCKED_HARDWARE` | `LM-03` `SOURCE_VERIFIED` (`LM_ACT`), `TESTED_DRAFT`, inactive; refuses actual weight inference without calibrated device readings. |
