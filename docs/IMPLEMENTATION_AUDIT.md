# LabelSure Implementation Audit

Actual code-level audit of what runs through real implementation, sample/demo fixtures, fallback logic, local checkpoints, PostgreSQL/MinIO, or unavailable external dependencies.

**Status vocabulary:** `VERIFIED_REAL`, `VERIFIED_DEMO_ONLY`, `IMPLEMENTED_UNTESTED`, `PARTIALLY_IMPLEMENTED`, `BLOCKED_EXTERNAL`, `BLOCKED_LEGAL`, `BLOCKED_HARDWARE`, `NOT_IMPLEMENTED`, `DEFERRED`.

## Authoritative Architecture vs Preview Host

| Layer | Authoritative Production Target | AI Studio Preview Runtime | Notes |
|---|---|---|---|
| Frontend | React 19 + Vite (`frontend/src/`, custom CSS) | Same | Note: repo uses modular CSS (`style.css`, `review.css`, `operations.css`, `special.css`, `india.css`), NOT Tailwind CSS. Preserved in place without redesign. |
| API Backend | Python + FastAPI (`backend/main.py`) | Node/Express preview host (`server.ts`) | Express exists strictly for AI Studio preview compatibility; do NOT migrate Python business logic to Node. |
| OCR / Vision | Python `backend/vision.py` (PaddleOCR or Tesseract) | `server/ocr.ts` (strictly unavailable for real uploads when Python deps missing) | Turn 1 silent `sample-fixture-ocr` fallback **removed from normal upload workflows** in Phase 2. |
| Database | PostgreSQL via SQLAlchemy + Alembic (`backend/core.py`, `migrations/`) | Atomic local binary checkpoint (`.local/node`) | Optional Node `postgres-s3` adapter exists (`server/remote.ts`). |
| Object Storage | MinIO private bucket (`backend/storage.py`) | Local checkpoint blob map (`.local/node`) | `backend/storage.py` supports `MINIO_SECURE` alias + short-lived `presigned_get()`. |
| PDF Generation | ReportLab (`backend/pdf.py`) | Pure-Node ASCII PDF 1.4 fallback (`server/ocr.ts`) | Preview fallback omits embedded images and Devanagari glyphs. |
| Deployment | Docker (`Dockerfile`, `compose.yaml`) | Managed AI Studio port `3000` | `compose.yaml` starts `web`, `worker`, `db` (Postgres 16), and `objects` (MinIO). |
| Monitoring | OpenTelemetry API stub (`opentelemetry-api` in `requirements.txt`) | Not active in preview | SigNoz collector/export configuration not yet deployed. |

## Feature & Subsystem Runtime Audit

| Feature ID | Subsystem | Primary File(s) | Actual Runtime in Preview | Data Source | Status | Remaining Work |
|---|---|---|---|---|---|---|
| LS-01–LS-03 | Intake, multi-side upload, validation | `frontend/src/Intake.tsx`, `backend/main.py`, `server.ts`, `server/ocr.ts` | Node preview validates magic bytes, trailers (`IEND`/`\xff\xd9`), extension match, rotation (`0/90/180/270`), crop bounds | Local checkpoint blobs (`.local/node`) | `VERIFIED_REAL` | Full pixel re-encode/EXIF strip requires Python `PIL` (`backend/vision.py`). |
| LS-04–LS-06 | Quality, label detection, preprocessing | `backend/vision.py`, `backend/node_vision.py`, `server/ocr.ts` | Not runnable in preview (Python `PIL`/CV missing) | N/A in preview | `PARTIALLY_IMPLEMENTED` | Execute in Docker/Python env; TensorFlow detector not trained. |
| LS-07 | Async processing & retries | `backend/worker.py`, `server.ts`, `frontend/src/Workspace.tsx` | In-process async runner in Node preview; DB lease worker in Python | Local checkpoint / SQLAlchemy | `VERIFIED_REAL` | Verify multi-worker PostgreSQL fencing under load. |
| LS-08 | Multilingual OCR (Tesseract / PaddleOCR) | `backend/vision.py`, `backend/vision_models/{eng,hin}.traineddata`, `server/ocr.ts` | **Unavailable for real uploads in preview** (explicit error, no silent fixture fallback). Explicit `POST /api/sample` demo only uses byte-hashed fixtures when `LABELSURE_DEMO=1`. | None for real uploads; `samples/*.png` for explicit demo only | `IMPLEMENTED_UNTESTED` | Install Python deps + Tesseract or PaddleOCR + `PADDLE_MODEL_DIR` and verify real unseen photos. |
| LS-09–LS-14 | Extraction, multi-image merge, provenance | `backend/vision_fields.py`, `server/vision.ts`, `frontend/src/Report.tsx` | Real parser/merger logic over OCR lines; confidence/evidence display active | Demo sample OCR in preview; real OCR in Python | `VERIFIED_DEMO_ONLY` | Verify extraction accuracy on real unseen product labels outside preview. |
| LS-15, LS-18–LS-21 | Demo rule engine & draft/publish | `backend/engine.py`, `backend/review.py`, `server/engine.ts`, `server.ts` | Real deterministic rule engine (`DEMO-QTY`, `DEMO-MRP`, `DEMO-DATE`) with `expected_digest` `409` conflict guard | Local checkpoint / DB | `VERIFIED_DEMO_ONLY` | Only synthetic demo rules active; no approved legal rules. |
| LS-16, LS-22 | India regulatory mapping & citations | `backend/india.py`, `docs/LEGAL_REVIEW.csv`, `frontend/src/India.tsx` | Draft reference guidance + versioned annotation review | 45 pending draft provisions | `BLOCKED_LEGAL` | Qualified legal sign-off required before any executable legal pack. |
| LS-17 | Product taxonomy | `backend/catalog.py`, `backend/india.py` | Category/origin/import flags | Static draft list | `PARTIALLY_IMPLEMENTED` | Statutory taxonomy requires legal review. |
| LS-23–LS-29 | Confidence gating, status, human review | `backend/engine.py`, `backend/review.py`, `frontend/src/Review.tsx` | Real threshold gating (`PASS`/`FAIL`/`WARNING`/`UNVERIFIED`), linked revisions | Local checkpoint / DB | `VERIFIED_DEMO_ONLY` | Calibrate confidence thresholds (TBD-04) on real OCR corpus. |
| LS-30–LS-33 | Report, evidence gallery, 4-way filter, suggestions | `frontend/src/Report.tsx`, `backend/views.py` | Real UI over immutable snapshot (`All`/`Failed`/`Needs review`/`Unverified` + severity sort) | Saved snapshot | `VERIFIED_REAL` | Full end-to-end test with real unseen OCR photos pending. |
| LS-34 | PDF export | `backend/pdf.py`, `server/ocr.ts`, `frontend/src/Report.tsx` | Pure-Node ASCII PDF 1.4 fallback in preview; ReportLab in Python | Saved snapshot | `PARTIALLY_IMPLEMENTED` | Verify ReportLab PDF with embedded crops + Devanagari glyphs in Docker. |
| LS-35–LS-37 | History, audit logs, auth & access isolation | `backend/account.py`, `backend/identity.py`, `server/auth.ts`, `server.ts` | Real session cookies, CSRF (`X-LabelSure: 1` + `Origin`), owner/assignment checks, logout invalidation | Local checkpoint (demo users gated by `LABELSURE_DEMO=1`) | `VERIFIED_DEMO_ONLY` | Enterprise OIDC, HTTPS ingress, Postgres persistence check & security audit pending. |
| LS-38 | Live mobile capture | `frontend/src/Intake.tsx` | `getUserMedia` + upload fallback | Browser camera | `PARTIALLY_IMPLEMENTED` | Physical phone + HTTPS field verification pending. |
| LS-39 | Additional Indian scripts | `backend/vision.py` | Only `eng` + `hin` bundled; `tam`/`ben`/`tel` marked unavailable | Bundled traineddata | `BLOCKED_EXTERNAL` | Requires benchmarked datasets & trained models. |
| LS-40 | Barcode / digital label lookup | `backend/vision_codes.py`, `server/integrations.ts` | Format/checksum extraction only (`ENABLE_PRODUCT_LOOKUP` off) | Synthetic sandbox entry | `BLOCKED_EXTERNAL` | Authorized GTIN/product catalogue API required. |
| LS-41, LS-44, LS-53 | Bulk upload, JSON export, analytics | `backend/operations.py`, `frontend/src/Operations.tsx`, `server.ts` | Real CSV manifest/batch/JSON/analytics logic | Local checkpoint | `VERIFIED_REAL` | Re-verify on PostgreSQL + MinIO profile. |
| LS-42, LS-43 | Partner APIs & marketplace pre-listing | `backend/operations.py`, `server/integrations.ts` | Scoped sandbox keys & comparison (`ENABLE_MARKETPLACE` off) | Local sandbox | `BLOCKED_EXTERNAL` | Authorized marketplace credentials & webhooks required. |
| LS-45, LS-46, LS-48 | Nutrition extraction & normalisation | `backend/special.py`, `frontend/src/Special.tsx` | Real single-column arithmetic & half-up conversion | Fixture/OCR lines | `PARTIALLY_IMPLEMENTED` | Real table dataset pending. |
| LS-47 | Nutrition scoring | `backend/special.py`, `server/integrations.ts` | Disabled (`ENABLE_NUTRITION_SCORE` off) | None | `BLOCKED_LEGAL` | Requires approved scoring rubric. |
| LS-49 | Food-specific legal checks | `backend/india.py`, `docs/LEGAL_REVIEW.csv` | Draft prompts only (`ENABLE_LEGAL_PACKS` off) | Draft CSV | `BLOCKED_LEGAL` | Requires verified FSSAI rule pack. |
| LS-50, LS-51 | IoT weighing & MPE | `backend/special.py`, `server/integrations.ts` | Simulator only (`ENABLE_SCALE` off) | User simulator input | `BLOCKED_HARDWARE` | Calibrated device driver, hardware & tolerance rules required. |
| LS-52 | Physical font height / placement | `docs/LEGAL_REVIEW.csv` | Not computable from uncalibrated pixels | None | `BLOCKED_HARDWARE` | Requires reference scale or verified dimensions. |
| LS-54, LS-55, LS-57 | Geo heatmap, notifications, feedback | `backend/operations.py`, `backend/account.py`, `frontend/src/Account.tsx` | Schematic grid, in-app alerts, feedback capture | Local checkpoint | `PARTIALLY_IMPLEMENTED` | Email/SMS provider, map tiles & curated export pending. |
| LS-56 | Complaint system | `backend/special.py`, `frontend/src/Special.tsx`, `server.ts` | Real consent, receipt, duplicate & triage flow | Local checkpoint | `VERIFIED_DEMO_ONLY` | Live desk routing & NCH integration unverified. |
| R-01–R-13 | Candidate regulatory checks (`R-04` USP included) | `backend/engine_candidates.py`, `docs/LEGAL_REVIEW.csv` | Strictly inactive definitions & `R-04` unit-tested math helper | Synthetic fixtures | `BLOCKED_LEGAL` | Qualified legal sign-off required before activation. |
| LS-58–LS-63 | Optional P2 features | Partial stubs only | Not started in Phase 2 stabilization | None | `DEFERRED` | Out of scope until P0/P1 core accepted. |

## Remaining Mock / Fallback / Sample Paths

1. **`server/ocr.ts` (`sample-fixture-ocr`)**: Used **only** when `POST /api/sample` is explicitly triggered with `LABELSURE_DEMO=1` AND Python imaging/OCR deps are missing. Adds a visible report notice. **Normal uploads NEVER call it.**
2. **`server/ocr.ts` (`renderPureNodePdf`)**: Pure-Node ASCII PDF 1.4 writer used only when Python `reportlab` is unavailable.
3. **`backend/engine.py` (`demo_pack`)**: Only rule pack active (`DEMO-QTY`, `DEMO-MRP`, `DEMO-DATE`).
4. **`server/vision.ts` (`CATALOGUE`)**: Single synthetic barcode entry (`09506000134352`).
5. **`server.ts` (`ENABLE_*` gates)**: All five external integration gates default off and report unconfigured if toggled without provider implementations.
6. **AI Studio local persistence (`.local/node`)**: Binary atomic checkpoint used only in preview/dev; `NODE_ENV=production` rejects local fallback in `server.ts` and `backend/config.py`.
