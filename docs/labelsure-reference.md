## LabelSure Development Reference

SIH26034 — From Package Label to Proof

Consolidated requirements, feature catalogue, API blueprint and delivery checklist

| Document control | Details |
| --- | --- |
| Document ID | LS-DEV-001 |
| Version / date | 1.0 draft • 24 December 2026 |
| Team | 26_CODE CARTEL (Team ID 151977) |
| Purpose | Working reference for API-first implementation; not a claim of completed features. |
| Basis | SIH proposal deck, refreshed understanding v2, PRD v1.0 and SRS v1.0. |

### How to use this reference

Build P0 first: a single-product, multi-image upload-to-report pipeline with safe uncertainty handling. P1 closes the full SIH proposal; P2 adds optional enhancements not committed in the supplied sources. Feature IDs are new traceable development IDs; original requirement identifiers remain in the crosswalk.

| Priority | Meaning |
| --- | --- |
| P0 — MVP | SRS Must requirements plus recommended controls necessary for a defensible demo. P0 Should items are identified explicitly. |
| P1 — SIH expansion | Features shown in the submitted idea or understanding document but deferred in the PRD. |
| P2 — Optional | New recommendations; not original commitments. |

### Navigation

2–4: scope, users and workflow; 5–10: core features and rules; 11–13: expansion and additions; 14–17: architecture, APIs and data; 18–20: security, testing and phased delivery; 21–22: sources and expansion API reference.

Important: this is a screening product, not an official certification, legal finding or automatic fine. Exact regulatory applicability, thresholds and legal citations require domain review before production use.

## 2. Source reconciliation and scope

| Source | What it establishes | How to use |
| --- | --- | --- |
| D — SIH deck (6 pages) | Problem statement, proposed solution (p.2), five-part processing architecture (p.3), feasibility and impact (pp.4–5), references (p.6). | Full promised product vision. |
| U — Refreshed Understanding v2 | Domain checklist §3, sample §4, module details §5, differentiators §6, risks and next steps §§9–10. | Feature discovery and intended behavior. |
| P — PRD v1.0 | Users, MVP priorities/exclusions §§3–5, FRs §6, metrics/acceptance §§9–10, open decisions §15. | Product delivery boundary; draft pending review. |
| S — SRS v1.0 | AUTH, FR, BR, VAL, ERR, SEC, PERF, AT, TBD IDs; data/interface requirements. | Testable MVP engineering baseline; draft pending review. |

### Conflicts and decisions

| Issue | Resolution used in this reference |
| --- | --- |
| PDF export | P lists Should; S FR-017 lists Must. Treat as P0 Must; JSON is P1. |
| Public APIs vs API-first | Internal authenticated backend APIs are P0 implementation design. External partner API and bulk ingestion remain P1. |
| Nutrition and FSSAI | Deck includes nutrition module and example food checkpoints. Keep nutrition scoring P1, core LMPC distinct from food-specific regulatory checks. |
| Missing declaration | P/S require Unverified for missing/uncertain data. Only assert missing-label Fail if full relevant coverage and a verified rule explicitly permit it; obtain domain approval. |
| Rule/version review | S calls PRD approved but P and S show pending sign-off. Treat all as planning baselines, not final authority. |
| Manual correction and aggregation | S TBD-05/07 are open. Proposed workflow and precedence below need approval. |

## 3. Actors, permissions and screens

| Actor | Functions and access | Priority |
| --- | --- | --- |
| Manufacturer / MSME | New analysis; submit own label; view evidence; export own report; see corrective actions. No publishing or access to others’ records. | P0 |
| Inspector / reviewer | Create scan, see authorised analyses, review uncertain fields and evidence; proposed correction/sign-off with reason. | P0 / proposed |
| Rule maintainer / admin | Draft/edit rules, version, validate, publish only after review; audit history. No unrestricted private evidence access by default. | P0 Should |
| Visitor | Sign-in and public information only if enabled. | P0 conditional |
| Marketplace / integration partner | API credentials, bulk pre-listing submission, results and callbacks within own tenant. | P1 |
| Consumer | Photo complaint, case tracking and simplified trust signal; no access to internal evidence or other complaints. | P1 |
| Officer / policy analyst | Authorised dashboards, trends, geo heatmaps, queue triage, alerts. | P1 |

### Frontend routes and UI states (proposed)

| Screen | Core interaction |
| --- | --- |
| Sign in / session | Login, generic authentication errors, logout and access-denied state. |
| New scan | Context form, drag/drop, side labels, preview, image removal, quality guidance and upload constraints. |
| Analysis progress | Queue and stage updates, failed/retry, reconnect without duplicate scan. |
| Report workspace | Overall badge + text, tabs for fields, checks, evidence, suggestions and PDF. |
| History / review | Filter authorised records; review queue or own scan history; edit only via revision. |
| Rule admin | Draft rules, test preview, approvals, publication and version history. |
| P1 screens | Bulk jobs, dashboard/map, complaints, nutrition, barcode, device measurement and notifications. |

Source alignment: P §§3, 8, 14; S §§2–3, 11; U §6; routes are recommendations.

## 4. End-to-end workflow and state model

### Single-product happy path

- Create an analysis ID and store product context: brand, generic category/type, country/import status, state/region, optional barcode. One analysis = one product variant.

- Upload front, back and side images; validate, decode and store originals privately. Check coverage and image quality before starting.

- Queue processing; detect label regions; run multilingual OCR; extract structured fields and combine across images with provenance and confidence.

- Select reviewed active rules by product category, region, effective date and required context. Pin exact rule-set version when processing begins.

- Apply deterministic checks with evidence-quality gates. Generate field/check statuses, severity, reason, evidence and suggested correction.

- Persist immutable result snapshot and report; offer review of uncertain items and PDF export. Later corrections create a linked revision rather than rewriting history.

### State and failure handling

| State | Transition and UI action |
| --- | --- |
| draft → queued | Valid image(s) and necessary context; commit submission once; return job ID. |
| queued → processing | Worker claims job; stage progress: preprocess, OCR, parse, rule selection, evaluate, report. |
| processing → completed | All mandatory stages succeeded or individual uncertain checks explicitly recorded. Report is available. |
| processing → failed | System-wide OCR/rule repository failure; show reason and retry when recoverable. Never display compliant. |
| completed → review needed | Separate review workflow status, not job status; evidence inadequate, warnings, conflict or inspector assignment. |
| review → revised report | Proposed: reviewer records correction, reason, evidence and identity; new report references original. |

A failed job is not a failed compliance checkpoint. Keep processing_status separate from overall_status and review_status. For no readable text, finish as explicitly Unverified only if the pipeline handled that condition; infrastructure failure remains failed.

Source alignment: D pp.2–3; U §§4–5; P §14; S FR-001–022, ERR-01–10.

## 5. P0: intake, capture quality and image processing

| ID / feature | Implementation behavior and completion test |
| --- | --- |
| LS-01 Analysis session | Create unique ID, owner, product context and timestamps; verify second submission cannot overwrite another analysis. |
| LS-02 Multi-side upload | Attach multiple images of the same SKU with side tags; preview and remove before submission; reject zero valid images. |
| LS-03 Secure validation | Allow configured formats (recommend JPEG/PNG/WebP initially); inspect file bytes, size, dimensions and decode; reject corrupt/spoofed/oversized content. |
| LS-04 Coverage & quality | Proposed: detect blur/glare/crop/low resolution and prompt rescan; track expected/captured sides and unknown areas. Never infer absence from an incomplete image. |
| LS-05 Label detection | Identify package and text regions via CV; retain bounding boxes and originals; allow fallback to whole image if detector misses. |
| LS-06 Preprocessing | Proposed: orientation, deskew, contrast and crop; preserve transform back to source coordinates; do not destroy original evidence. |
| LS-07 Async processing | Queue, processing, completed, failed states; job ID, stage progress, retry/error code; verify interrupted/reconnected client does not duplicate analysis. |

### Inputs and outputs

Input: image(s), optional side/format metadata, product category and regulatory context. Output: analysis ID, image IDs, private storage references, quality status, source dimensions, OCR-ready regions and processing progress.

API: POST /analyses; POST /analyses/{id}/images; DELETE /analyses/{id}/images/{imageId} (draft); POST /analyses/{id}/submit; GET /analyses/{id}.

Dependencies: secure file decoder, object store, CV/OCR adapter, database, job worker. Suggested limits (TBD): 10 MB/image and 6 images per analysis; benchmark actual limits and decoded pixel count. Live capture is P1, not required for browser uploads.

Source alignment: P MVP-01/02; FR-01/02; S FR-001–005, 022; VAL-01–05; ERR-01–03, 10; U §5.2–5.3.1.

## 6. P0: OCR and structured data extraction

| ID / feature | Implementation behavior and completion test |
| --- | --- |
| LS-08 Multilingual OCR | Detect/recognise text with PaddleOCR candidate; English and verified Indian script coverage (propose Hindi/Devanagari first). Store language, raw text, regions, engine/model version and confidence. |
| LS-09 Label element tagging | Identify product name, quantity, price, dates, batch, manufacturer, consumer care, etc. Tag text blocks with field name and region; preserve raw OCR for review. |
| LS-10 Field parsing | Parse decimals/currency, unit quantities, dates, addresses, identifiers; keep raw and normalized values separate. Unknown or ambiguous remains null, never guessed. |
| LS-11 Multi-image merge | Deduplicate matching observations; retain all source links; conflicting values need review rather than arbitrarily selecting one. |
| LS-12 Confidence display | Show per-field reliability and status (extracted, missing, ambiguous, corrected); evidence zoom/highlight at original coordinates. |
| LS-13 Context classification | Use supplied category, product type, import/country and state/region; inferred context must be confirmed or marked uncertain. |
| LS-14 Evidence provenance | Every structured field points to image ID, normalized box or polygon, text block IDs and OCR version; validate boxes within source bounds. |

### Extraction interface

OCR adapter: recognize(image_ref, language_hints) → blocks[{text, polygon, script, confidence}], engine_version.

Field extractor: parse(blocks, context) → fields[{name, raw, normalized, unit, status, confidence, evidence[]}].

If an external multimodal AI API is used, require structured schema output, validate every field and map it to observable text/region; never grant the model authority to invent declarations or legal citations. Treat label text as untrusted data, not instructions.

Source alignment: D pp.2–3; U §5.3.1; P MVP-02/03, FR-03/04; S FR-004–008, VAL-06–08, ERR-03/04.

## 7. Declaration and rule-check catalogue

These are candidate checks from the supplied proposal, not a legally validated checklist. Every applicability condition, exact format, exception, unit threshold and legal citation must be approved before an active rule is published.

| Rule ID / field | Intended checks and evidence | Scope |
| --- | --- | --- |
| R-01 Generic product name | Recognisable commodity identity, not merely brand; text region. | P0 |
| R-02 Net quantity | Declared value and unit; positive parse; applicable standard unit, format and placement. Do not infer true weight from label. | P0 |
| R-03 MRP | Price and currency; applicable tax-inclusive declaration and prescribed formatting; price region. | P0 |
| R-04 Unit sale price (USP) | If applicable, stated price/unit and calculation against parsed MRP/net quantity; unit conversion and approved rounding. | P0 after review |
| R-05 Manufacture/packing/import date | Extract month/year or date as printed; validate calendar and ambiguity; applicable declaration. | P0 |
| R-06 Best-before/use-by | Extract date or period; validate consistency only with applicable food/product rules. | P0 candidate |
| R-07 Batch/lot | Extract identifier; validate applicable requirement, not universally mandatory. | P0 candidate |
| R-08 Responsible entity | Manufacturer, packer or importer name and address; required components conditional; evidence panel. | P0 |
| R-09 Consumer care | Contact details (e.g., phone/email/address) as applicable; no fabricated corrections. | P0 candidate |
| R-10 Country of origin | Import context and origin declaration; applicability must be known. | P0 candidate |
| R-11 Placement, units and font | Check only when relevant section/physical scale known. Pixel size alone cannot establish millimetres. | P1 or limited P0 |
| R-12 FSSAI licence / ingredients | Food-specific extraction, placement/field consistency and ingredient declaration; distinct legal rule family. | P1 / demo candidate |
| R-13 Actual quantity / MPE | Requires calibrated physical measurement, tare, sampling conditions and approved rule. Image alone insufficient. | P1 |

Source alignment: U §3, §4.2–4.3, §6.2; D pp.2–4; P §§5, 15; S FR-006, TBD-01.

## 8. P0: rules-as-data and regulatory governance

| ID / feature | Implementation behavior and completion test |
| --- | --- |
| LS-15 Rule repository | Store rule ID, version, legal citation, effective date, applicability, required inputs, condition, severity, rationale/suggestion templates and approval status. |
| LS-16 Regulation mapping | Map jurisdiction/state/region and effective dates to approved rules; no invented regional variations or automatic legal interpretation. |
| LS-17 Product taxonomy | Category/subcategory/commodity type and import flags; uncertain category → ask user or Unverified. |
| LS-18 Rule selection | Select only active, approved, applicable rules; pin version with analysis. Distinguish excluded/non-applicable rules from unknown applicability. |
| LS-19 Deterministic evaluation | Use whitelisted operators (presence, regex, range, comparison, calculated relation) with validated inputs; do not execute arbitrary uploaded code. |
| LS-20 Prioritization | Rule severity and priority independent of OCR confidence; order actionable findings by severity, then review need. |
| LS-21 Draft/publish rules (Should) | Authenticated maintainer drafts, tests, receives domain approval, publishes new immutable version with audit event. Older versions remain reproducible. |
| LS-22 Legal source tracking | Record official source title, section/page, link, effective date, review date and approver; reject incomplete/invalid config at publish. |

### Proposed rule object (illustrative, not a verified legal rule)

{"rule_id":"R-02","version":"1","status":"draft","legal_reference":null,

 "applicability":{"category":"configured","context_required":["category"]},

 "required_inputs":["net_quantity"],"condition":{"op":"parsed_positive"},

 "severity":"review","effective_date":null,"reviewer_id":null}

Draft examples must never run as active legal checks. Publication requires authoritative citations, review, both positive/negative fixtures and uncertainty test cases.

Source alignment: D p.3; U §5.3.3; P MVP-04, FR-05/11/12; S FR-009/010/019–021, BR-01/02/04/05/08/09, VAL-09.

## 9. P0: confidence, compliance and human review

| ID / feature | Implementation behavior and completion test |
| --- | --- |
| LS-23 Confidence scoring | Document a consistent 0–1 scale (proposed); combine OCR, parsing, context and evidence quality using a calibrated method; keep components visible. |
| LS-24 Threshold gating | Threshold per rule/field approved against labelled data; missing/ambiguous/low confidence remains Unverified. Do not invent certainty. |
| LS-25 Status assignment | Pass = verified condition meets rule; Fail = verified condition breaches approved rule; Warning = configured borderline/minor condition; Unverified = insufficient evidence/context. |
| LS-26 Overall result | Proposed precedence: verified Fail → Violation Detected; otherwise any Warning/Unverified → Needs Review; all applicable checks Pass and coverage adequate → Compliant. No applicable checks → Needs Review. |
| LS-27 Explain finding | Attach inputs, evidence, rule version and deterministic rationale, even for Unverified (explain missing evidence or context). |
| LS-28 Review flag | Automatically flag uncertain items for reviewer; confidence and review status separate from rule status. Never automatic penalties. |
| LS-29 Review revision (proposed) | Assign authorised reviewer; inspect crop, correct value or request more images, note reason; re-evaluate into new versioned report; retain original and actor/time. |

### Status decision logic (proposed)

For each rule: known non-applicable → excluded; unknown applicability → Unverified; insufficient or conflicting evidence → Unverified; else run approved condition → Pass/Fail/Warning. For mixed Fail and Unverified results, display verified violation plus unresolved count; do not hide uncertain items. Overall confidence is informational, not a substitute for individual results.

Do not treat a missing OCR result as proof of an absent declaration. A verified absence check needs documented complete relevant panel coverage and a reviewed absence rule. No numerical confidence thresholds are claimed by the supplied sources.

Source alignment: U §§4.1, 5.3.4–5.3.5; P FR-06–09; S FR-010–016, BR-03/06/07, TBD-04/05/07.

## 10. P0: reporting, history and basic administration

| ID / feature | Implementation behavior and completion test |
| --- | --- |
| LS-30 Compliance report | Product/context summary, analysis ID, timestamp, pinned rule version, overall status, confidence and counts; per-check status, rationale, severity and suggestion. |
| LS-31 Evidence gallery | Original images and annotated exact region(s), OCR text, zoom and image side; if no region exists, explicitly state why and request rescan. |
| LS-32 Violation summary | Filter Fail/Warning/Unverified; sort by rule severity, then review urgency; link each item to evidence and corrective action. |
| LS-33 Corrective suggestions | Use verified rule-linked template (e.g., supply a clearer side image for uncertainty); no invented obligations. |
| LS-34 PDF export | SRS Must: authorisation, same persisted result as UI, report ID, analysis/rule version, evidence and screening disclaimer. Export errors do not erase report. |
| LS-35 Inspection history (Should) | Persist scans, images, fields, job state, rule results, timestamps, reports and user ownership; retrieve after refresh; filter/list own/assigned records. |
| LS-36 Audit logs | Record actor, event, target, time, outcome for rule publication and administrative actions; proposed review/delete/export events. Never log secrets. |
| LS-37 Access controls | Session and role/record permissions for user, reviewer, admin; controlled single-user demo acceptable only if documented and private. |

### Demo acceptance scenario

Use a synthetic potato-chip label similar to the submission example: 120 g, ₹40.00, dates, batch A12345, manufacturer and ingredients. Show extracted data and highlighted regions. The example’s misplaced FSSAI number is a proposed illustration of section-aware extraction, not a verified violation. Test true compliant, verified non-compliant and unreadable examples separately.

Source alignment: D p.2–3; U §4.2–4.3, §5.4–5.5; P MVP-07–09; S FR-013–021, AUTH-01–06, SEC-07/10.

## 11. P1: SIH expansion — scanning and integration

| ID / committed feature | Behavior, dependency and acceptance |
| --- | --- |
| LS-38 Live mobile capture | Responsive camera workflow with permission, side guided capture, preview/retake and upload. Depends on P0 quality and secure HTTPS; test denied permission and upload fallback. |
| LS-39 More scripts | Add Indian script/language models after language-by-language benchmark; mixed-script handling and unknown-script state. Test per-field extraction by language. |
| LS-40 Barcode/digital label | Decode barcode/QR, validate format/check digit where applicable; fetch authorised digital product data via provider adapter; compare with printed values and show discrepancies/provenance. Barcode alone does not certify authenticity. |
| LS-41 Bulk upload | Manifest of product IDs and associated multiple images; per-product jobs, validation, row-level status, retry and export summary; reject mixed-SKU grouping. |
| LS-42 External partner APIs | Scoped API credentials, tenant isolation, rate limits, quotas, versioned contracts, idempotency and signed callbacks; integration tests with sandbox account. |
| LS-43 Marketplace pre-listing | Submit listing images and product metadata before publication; return screening status and reason. Marketplace decides action; uncertain results route to human review. |
| LS-44 JSON export | Machine-readable report snapshot with schema version, rules, values, statuses, confidence and evidence references; private or signed access only. |

### Suggested endpoints (P1)

POST /batches; GET /batches/{id}; GET /batches/{id}/items; POST /batches/{id}/retry

POST /analyses/{id}/barcode/verify; GET /analyses/{id}/report?format=json

POST /integrations/listings/check; GET /integrations/listings/{id}; POST /webhook-subscriptions

Do not expose unrestricted public uploads or arbitrary URL fetching. If listing images are retrieved from URLs, restrict hosts and prevent server-side request forgery; validate size/type and permissions.

Source alignment: D p.2–3; U §§5.2, 6.1, 6.3; P §§5.2, 13.

## 12. P1: nutrition, physical quantity and legal extensions

| ID / committed feature | Behavior, dependency and acceptance |
| --- | --- |
| LS-45 Nutrient extraction | Detect nutrition table and parse energy, protein, carbohydrates, fat, sodium, sugars and other visibly declared nutrients with units and basis; retain raw text and boxes. |
| LS-46 Nutrient normalisation | Convert to an approved common basis (e.g., per 100 g or 100 ml) only if required values known; preserve serving size and raw units; no conversions without adequate data. |
| LS-47 Nutrition scoring | Implement versioned, documented scoring methodology chosen by team/domain reviewer; missing required nutrient data → score unavailable; never claim medical advice or legal compliance from score. |
| LS-48 Nutrition insights/report | Display score, method/version, contributing nutrients and plain observations with evidence and limitations; separate from LMPC overall status. |
| LS-49 Food-specific checks | Verified FSSAI rule family and applicability: licence/ingredient/nutrition fields; separate results and regulator provenance. Not all food fields are LMPC requirements. |
| LS-50 IoT weighing integration | Ingest device ID, calibration status, timestamp, gross/tare/net readings, uncertainty and units; authorised inspector associates measurement with SKU/sample. |
| LS-51 MPE evaluation | Compare declared and measured quantity only under reviewed applicable tolerance/sampling method; invalid calibration or missing tare → Unverified; no enforcement decision. |
| LS-52 Physical font/placement | Calibrated reference scale or verified packaging dimensions and perspective correction; otherwise only flag possible issue for manual measurement. |

### Suggested endpoints

GET /analyses/{id}/nutrition; POST /devices; POST /analyses/{id}/measurements; GET /analyses/{id}/measurements

Dependencies: approved food rules and nutrition scoring basis, annotated table dataset, calibrated device and measurement protocol. Keep these modules disabled until prerequisites are verified.

Source alignment: D p.2–3; U §§5.3.2, 6.2; P §§5.2, 13.

## 13. P1 public engagement and P2 additional features

| ID / feature | Behavior and acceptance |
| --- | --- |
| LS-53 P1 Admin dashboard | Authorised officer sees scan counts, rule/severity/status/category trends, review backlog and filters; denominators and date range clearly labelled. |
| LS-54 P1 Geo heatmaps | Consent/authorisation-based location capture or verified region; aggregate violation counts/rates by geography with privacy safeguards; unknown location not plotted. |
| LS-55 P1 Notifications | Events for job completion, review assignment, verified finding and complaint update; in-app first, optional email/SMS; deduplicate and respect preferences. |
| LS-56 P1 Complaint system | Consumer submits photo, category/location optional, details and contact consent; create complaint ID, triage, scan linkage and status; protect identity and allow follow-up. |
| LS-57 P1 Feedback loop | Reviewer verified corrections and outcomes exported for curated dataset/rule improvement; no automatic rule/model changes from unreviewed feedback. |
| LS-58 P2 Label remediation | Draft corrective checklist and re-upload revised label; compare prior vs revised findings under same rule version where possible. |
| LS-59 P2 Product catalogue | Reusable SKU and label-version records; barcode/product search and duplicate detection; no merge without identity match. |
| LS-60 P2 Rule change alerts | Notify affected users of approved rule update; offer re-analysis with new version while preserving historical results. |
| LS-61 P2 Offline capture | Store encrypted local pending uploads, sync using idempotency keys; explicit offline/unsent state. |
| LS-62 P2 Explainable visual comparison | Compare evidence side by side across revisions, with changed field/value and confidence; no fabricated annotations. |
| LS-63 P2 Team workspace | Organisation-level seats, assignments and exports; tenant isolation, access review and administrative audit. |

Source alignment: LS-53–57: D p.2–3; U §§5.4, 6.4–6.5; P §13. LS-58–63: new design recommendations only.

## 14. Technical architecture and integration boundaries

Use a modular monolith plus background worker initially; separate services only after load testing demonstrates a need. The frontend talks to the backend through versioned APIs; database, model and storage credentials never go to the browser.

| Layer | Proposed components and responsibility |
| --- | --- |
| Frontend | React + Tailwind CSS (deck); upload, context, polling, report/evidence, review/admin. Responsive, accessible states. |
| API backend | FastAPI + Python (deck); auth, validation, analysis orchestration, schemas, permissions and OpenAPI contract. |
| Worker / job queue | Recommended: persistent job table or queue; idempotent stages and retry policies; isolate OCR workload. |
| OCR/CV | PaddleOCR + TensorFlow candidates (deck); adapter for engine/model version and scripts. External AI API optional behind server-side adapter. |
| Rule/evaluation | Versioned rule repository, taxonomy and regulation mappings; deterministic logic, confidence gate and reason generation. |
| Persistence | PostgreSQL (deck) for structured data; MinIO (deck) for private images/evidence/reports; checksums and signed access. |
| Output | Persisted result builder, PDF generator and later JSON export; same data source for UI and export. |
| Deployment | Docker, AWS candidates (deck); local containerised prototype first. Environment separation, HTTPS and backup before shared use. |
| Observability | OpenTelemetry and SigNoz candidates (deck); record request/job ID, latency, error rates and stage traces without private payloads. |

### Pipeline contract

Browser → API → private image storage + analysis DB → worker → CV/OCR → structured fields → rule selection → confidence + evaluation → persisted report → UI/PDF. The reviewer loop reuses persisted evidence and creates a new snapshot. Nutrition is an independent branch from extracted fields, not a blocker for the core report.

Source alignment: D p.3; U §5.1/5.7; P §11; S §§6, 11, TBD-09. Queue, adapter and monolith are implementation recommendations.

## 15. API blueprint — MVP routes

Proposed, not already implemented. Base path /api/v1. All private routes require authentication/ownership in shared deployment. All IDs are opaque. Return JSON unless file upload/export.

| Method and path | Purpose and response |
| --- | --- |
| POST /auth/login; POST /auth/logout | Create/invalidate session if accounts enabled; generic 401 on invalid credentials. GET /auth/me returns role and scope. |
| POST /analyses | Create draft, context and owner. 201 {analysis_id, processing_status}. |
| PATCH /analyses/{id} | Update allowed draft context only. 200 updated draft; 409 once submitted. |
| POST /analyses/{id}/images | Multipart images + side metadata, validate actual content. 201 image IDs/quality states. |
| DELETE /analyses/{id}/images/{imageId} | Remove draft image only; 204. |
| POST /analyses/{id}/submit | Validate readiness, pin rule version and queue. 202 job ID; idempotency key. |
| GET /analyses/{id} | State, stage, progress, error, timestamps; poll with backoff. |
| POST /analyses/{id}/retry | Retry recoverable failed job, no duplicate analysis; 202. |
| GET /analyses/{id}/fields | Structured values, confidence, investigation state and evidence refs. |
| GET /analyses/{id}/report | Persisted checkpoint results, summary, confidence and review state. 409 if not ready. |
| GET /analyses/{id}/evidence/{imageId} | Authorised evidence stream or short-lived signed URL. |
| GET /analyses/{id}/report.pdf | PDF from report snapshot, authorised file response. |
| GET /analyses | Paginated own/assigned history; filter status/category/date. |
| GET /rules/versions; GET /taxonomy | Read approved metadata and product context values. |
| POST /admin/rules/drafts; PATCH /admin/rules/drafts/{id} | Maintainer draft create/update, validate; no effect on active rules. |
| POST /admin/rules/versions/{id}/publish | Authorised publication with review and test records; 409 on conflict. |

Source alignment: S FR-001–022, AUTH-01–06, SEC-01–10; routes and HTTP codes are proposed contracts.

## 16. API payload examples and error semantics

### Create analysis and submit

POST /api/v1/analyses

{"product_context":{"brand":"Example Foods","category":"snack",

 "country":"IN","imported":false,"region":"MP"}}

201 {"analysis_id":"a_123","processing_status":"draft"}

POST /api/v1/analyses/a_123/submit  [Idempotency-Key: client-key]

202 {"analysis_id":"a_123","job_id":"j_123","processing_status":"queued"}

### Report response (synthetic example; not actual legal assessment)

{"analysis_id":"a_123","report_id":"rep_1","rule_set_version":"demo-1",

 "processing_status":"completed","overall_status":"NEEDS_REVIEW",

 "review_status":"pending","summary":{"pass":0,"fail":0,"warning":0,"unverified":1},

 "checks":[{"rule_id":"R-03","status":"UNVERIFIED","severity":"review",

 "confidence":0.41,"reason":"Price text is ambiguous in the image.",

 "suggestion":"Upload a clearer price panel.","evidence":[{"image_id":"im_1",

 "bbox":[0.12,0.30,0.35,0.44],"coordinate_space":"normalized_xyxy"}]}]}

### Error contract

{"error":{"code":"INVALID_IMAGE","message":"Upload a readable supported image.",

 "request_id":"req_123","retryable":false}}

| HTTP response | Usage |
| --- | --- |
| 400/422 | Invalid inputs, schema or empty submission. 413 oversized, 415 unsupported media. |
| 401/403/404 | Unauthenticated / insufficient permission / absent or concealed private record. Do not leak existence. |
| 409 | Invalid state, report not ready, duplicate publish or version conflict. |
| 429 | Rate limit; Retry-After when possible. |
| 500/503 | Unexpected error or service unavailable; correlation ID, safe message and retry guidance. |

Proposed review APIs: GET /reviews?status=pending; POST /analyses/{id}/reviews (assignment/action); POST /analyses/{id}/revisions (correction + reason + evidence + expected report version). Use explicit authorisation and immutable snapshots.

## 17. Data model and persistence

| Entity | Minimum fields and relationship |
| --- | --- |
| User / role | user_id, login identifier, display name, password_hash/external ID, role/status, created_at; optional tenant_id. |
| Analysis | analysis_id, owner_id, context JSON, created_at, stage/status, pinned rule_set_version_id, overall/review_status. |
| Image asset | image_id, analysis_id FK, storage_ref, media_type, filename, size, dimensions, side, hash, quality/status, uploaded_at. |
| OCR result / block | ocr_id, image_id FK, text, box/polygon, confidence, script, engine/version, preprocessing transform, created_at. |
| Extracted field | field_id, analysis_id FK, field_name, raw/normalized value, unit, confidence, extraction_status, source evidence refs. |
| Rule set / rule | set_version_id, rule_id, version, title, legal ref, applicability, inputs, evaluation, severity, effective date, approval/status. |
| Taxonomy / regulation | category_id/parent_id; jurisdiction, source, effective dates; rule applicability references. |
| Rule result | result_id, analysis_id FK, rule_id+version, input snapshot, status, reason, confidence, evidence refs, corrective suggestion. |
| Report / revision | report_id, analysis_id FK, generated_at, overall status, result snapshot, export_ref, prior_report_id. |
| Audit / job / review | actor/action/target/time/outcome; job ID, stage, attempts/errors; review assignment decision/reason/evidence/version. |
| P1 entities | batch/job items, integration clients, webhook events, complaints, notifications, nutrition result, barcode lookup, device/measurement, geo aggregates. |

### Integrity and access

Use foreign keys, unique IDs, immutable published rule versions, transactions for report snapshots, object-storage refs (never raw public paths), timestamped audit events and explicit retention/deletion policy. Use indexes on owner, created_at, status and rule-set version. Persist data necessary to reproduce old results; re-analysis creates a new revision.

Source alignment: S §6 and BR-02/08; U §5.4; job/review and P1 schema extensions proposed.

## 18. Security, reliability and non-functional requirements

| Control | Implementation / verification |
| --- | --- |
| Authentication | If enabled, session required (AUTH-01); generic login errors (02), logout invalidation (03), salted password hashing (04), provisioning/reset TBD (05), enforce role + record scope (06). |
| Authorization | Deny by default; validate record owner/assignment on every image, report, scan and export request. Test ID substitution. |
| Secure uploads | File bytes, MIME, size, decoded pixels; reject corrupt/renamed/malicious files; private bucket, no executable upload. |
| Secrets / transport | Server-side API keys in environment/secret manager, HTTPS shared deployment, safe ORM/parameterized SQL; secret scan. |
| Audit & privacy | Publication attributable; no tokens/passwords or unnecessary image content in logs; define retention, deletion, backups and restore test. |
| Reliability | Queue idempotency, transactional state updates, bounded retries, explicit failure; retain partial raw OCR where safe. |
| Accessibility | Text + icon + color for status, keyboard controls, readable tables, mobile responsiveness and clear action/error states. |
| Explainability | Every result tied to rule/data/evidence or explicit missing evidence; UI and PDF disclaimer. |
| Monitoring | Measure OCR/stage latency, job failures, queue backlog, confidence distribution, false positives and missing fields; correlate request/job ID. |

### Proposed SRS benchmark targets — not measured

PERF-01: p95 single-product processing ≤60 s excluding upload (≥30 runs); PERF-02: validation ≤5 s after transfer; PERF-03: p95 report retrieval ≤3 s (≥30 requests); PERF-04: no false completion; PERF-05: ≥90% valid uploads reach report without unhandled errors; PERF-06: 5 concurrent submissions without leakage or mix-ups. Confirm on agreed hardware after baseline.

Source alignment: P §§7, 9, 12; S AUTH-01–06, SEC-01–10, PERF-01–06, ERR-01–10.

## 19. Test and requirements traceability matrix

| Test group | Acceptance / source IDs |
| --- | --- |
| Intake and jobs | Valid upload, unsupported/corrupt/oversized/empty input, network reconnect, job retry and failed state. S AT-01/02, FR-001–004/022, VAL-01–05, ERR-01/02/10; P FR-01/02. |
| OCR / fields | Labelled fixtures across script, glare, angles, duplicate/conflict, date/number parsing; unknown null. S AT-03/04, FR-005–008, VAL-06–08, ERR-03/04; P FR-03/04. |
| Rule selection / engine | Applicable/excluded/unknown context, reviewed active rules only, deterministic Pass/Fail/Warning, boundary cases, missing legal config. S AT-05/06/10/12, FR-009–011/019–021, BR-01–05/08/09, VAL-09, ERR-05/06; P FR-05/06/11/12. |
| Confidence / report | Low confidence Unverified, mixed status, rationale and evidence links, suggestion, no official certification. S AT-07/08, FR-012–016, BR-03/06/07; P FR-07–09. |
| Export / history | PDF matches saved report, includes ID/version; failed PDF retry; persisted record after reload. S AT-09, FR-017/018, ERR-07; P FR-10. |
| Access / audit | Unauthorized record, logout reuse, cross-role publish, HTTPS, no secret logs, old version unchanged. S AT-10/11, AUTH-01–06, SEC-01–10, ERR-08/09. |
| Performance | 30 repeated runs, p95 latency and 5 parallel submissions; no mixing, no false completion. S PERF-01–06. |

### Proposed PRD quality gates

≥90% exact-match extraction on clearly legible in-scope fields; 100% deterministic rule tests; 100% deliberate uncertainty fixtures Unverified; 100% Fail/Warning fixtures linked to source/value/rule; ≥90% valid E2E completion; ≥4/5 usability feedback. Report dataset size, per-field/script accuracy and failure modes; these are targets, not achieved results.

Source alignment: P §§9–10; S §§12–13. See source SRS for exact full wording of each numbered requirement.

## 20. Phased implementation plan and decision register

| Phase | Deliverables / definition of done |
| --- | --- |
| 0 — Align | Approve rule subset, context, language, thresholds, aggregation, auth, upload limits, data policy and stack. Collect labelled fixtures. |
| 1 — Thin vertical slice | LS-01–03, 05, 07–10, 14–19, 23–27, 30/34/37. One real upload → OCR → verified rules → evidence-backed report. No mock-only success. |
| 2 — Complete MVP | All remaining P0 features (LS-04/06/11–13/20–22/28–29/31–33/35–36); resolve Should/TBD decisions. Negative tests, PDF, security, history, benchmark. |
| 3 — Full SIH expansion | LS-38–57: mobile, scripts, barcode, bulk, APIs, marketplace, JSON, nutrition, food rules, IoT/MPE, font, dashboards, geo, notifications, complaints, feedback. Run module-specific tests. |
| 4 — Optional refinement | LS-58–63 only after core and committed features meet acceptance gates; prioritise from usage evidence. |

### Open decisions to approve before coding dependent modules

| TBD | Owner / decision |
| --- | --- |
| 01 / legal checklist | Domain reviewer: official citations, applicability, exceptions, test fixtures; source list below. |
| 02 / languages; 04 / confidence | AI lead: scripts, datasets, confidence calibration and thresholds. |
| 03 / upload; 09 / stack | Technical lead: formats, limits, providers, deployment and costs. |
| 05 / aggregation; 07 / review | Product owner: approve proposed precedence and correction/sign-off flow. |
| 06 / auth; 08 / retention | Product owner: accounts or private demo, role scope, deletion/backups/recovery. |
| 10 / performance | Technical lead: confirm targets after baseline; report actual metrics. |

Before marking any feature Done: implementation wired to real data/API, access checks, happy and negative tests, UI feedback, traceable evidence where applicable, documentation and no unresolved blocking dependency. Record statuses in the project issue tracker; this document does not inspect your codebase.

## 21. Source register and maintenance instructions

The following four attachments were consolidated. Section and requirement identifiers in this guide refer to these source documents. Keep this guide under version control; any change to scope, rule policy or endpoint contract should update the feature catalogue, tests and the decision register together.

| Code | Source and useful sections |
| --- | --- |
| D | 26_CODE CARTEL_PS34.pdf — six-page SIH idea submission; pp.2–3 solution/features/architecture, pp.4–5 feasibility/impact, p.6 references. |
| U | SIH26034_Refreshed_Understanding_Document_v2(1).docx — §§3–6 domain checklist, sample, technical modules, differentiating features; §§9–12 risks/references/glossary. |
| P | LabelSure_PRD_v1.0(1).docx — LS-PRD-001 draft, 14 Nov 2026; §§3–6 roles, requirements; §§9–15 targets, acceptance, future scope and open decisions. |
| S | LabelSure_SRS_v1.0(1).docx — LS-SRS-001 draft, 14 Nov 2026; §§2–14 explicit AUTH/FR/BR/VAL/ERR/SEC/PERF/AT/TBD IDs, data and interfaces. |

### Regulatory references named in the supplied sources

- Legal Metrology Act, 2009 and Legal Metrology (Packaged Commodities) Rules, 2011, including amendments referenced by the team. Department of Consumer Affairs: https://consumeraffairs.gov.in/pages/legal-metrology-act and https://consumeraffairs.gov.in/pages/legal-metrology-acts

- FSSAI Labelling and Display Regulations; the deck cites a compendium dated 9 September 2025. Official FSSAI regulatory materials must be checked for the applicable version before encoding any food rule.

- National Consumer Helpline 2.0 is listed as a reference for the complaint/engagement concept; integration access or authorisation has not been established.

This document extracts requirements from the supplied files; it does not independently verify legislation, regulatory interpretations, APIs, device specifications, model performance or implementation status. Any rule used beyond a synthetic demo requires a domain-reviewed authoritative source and effective date.

## 22. API expansion reference and provider readiness

Use these proposed routes when the corresponding P1/P2 feature is approved. No provider account or external API access is assumed. All mutations log the actor and validate tenant/record scope.

| Module / feature IDs | Proposed endpoints and output |
| --- | --- |
| Mobile, barcode LS-38–40 | Reuse P0 image API; POST /analyses/{id}/barcode/verify → digital record, lookup source, comparison, unknown/conflict status. |
| Bulk / partner LS-41–44 | POST /batches; GET /batches/{id}/items; POST /batches/{id}/retry; POST /integrations/listings/check; GET /analyses/{id}/report?format=json. |
| Nutrition LS-45–49 | GET /analyses/{id}/nutrition → raw/normalised nutrients, basis, method/version, score availability, insights, evidence. |
| Device LS-50–52 | POST /devices; POST /analyses/{id}/measurements → sample ID, measurement metadata and evaluation; GET /analyses/{id}/measurements. |
| Dashboard / maps LS-53–54 | GET /analytics/summary; GET /analytics/violations?group_by=region; GET /reviews?status=pending; scope/date filters and aggregate denominators. |
| Notifications / complaints LS-55–56 | GET /notifications; PATCH /notifications/{id}; POST /complaints; GET /complaints/{id}; PATCH /admin/complaints/{id} → case state and assignment. |
| Feedback LS-57 | POST /analyses/{id}/reviews; GET /admin/feedback/export → reviewed data only, no uncontrolled model training. |
| Optional LS-58–63 | POST /analyses/{id}/revisions; GET /products; GET /products/{id}/versions; GET /rules/changes; GET /reports/compare; POST /organisations/{id}/members. |

### Before integrating an external API

- Select provider only after verifying authentication, approved data access, request formats, supported scripts or barcode coverage, rate limits, prices, retention terms and sandbox availability.

- Implement backend adapter, typed response validation, timeouts, retry with backoff, secret storage and a mocked test contract; production must distinguish provider failure from missing label data.

- Record service/model version and input/output provenance. Never send confidential images to external providers without appropriate permission and governance. No dependency on an unverified provider for the core demo.

# End of reference

Apply the update instructions at the top to the existing project now.
