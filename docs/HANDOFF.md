## Latest GitHub reconciliation — Node runtime changes

User commit `a7188f77404fd166f0e0cf0817aabeac71b32b55` adds the root Node/Express server and frontend changes after the previous checkpoint `7470346`. The repository is now `tanishqpardeshi/label-sure-projectself-`; default branch remains `feature/india-regulatory-guidance`. Preserve these changes and the existing Python backend.

Branch `fix/ocr-fixture-content-match` starts from that user commit. Fix `1dc228fee568d3234ace3cc53cce4352153a2dc4` removes the client-filename fallback in `server/vision.ts`: only content matching a registered sample may receive predefined OCR results. Arbitrary uploads named `front.png`, for example, must no longer receive sample declarations.

Verification: source and GitHub commit inspected through the GitHub connector. Tests, dependency installation, lint, build and live application checks NOT RUN: selected Cloud executor failed startup with `environment_startup_failed`. Local checkout status and uncommitted files could not be inspected or synchronized. Earlier test results below apply to earlier checkpoints, not the newly added Node runtime.

Status:
- Filename fallback fix: implemented; runtime verification pending.
- Node OCR: still demonstration fixtures / unavailable-engine response, not live OCR.
- Current root check/build scripts: frontend TypeScript only; server typechecking and dependency compatibility still need verification.
- Approved, effective-dated legal pack and complete India/state coverage: not established by this checkpoint. Draft references must remain draft.
- Live storage, complaint workflows and role permissions in the new Node runtime: need verification before production claims.

Exact next task: restore a working executor, fetch both branches, inspect local changes without resetting, and run the repository checks against the user's current code. Add/run a regression check that unrelated image bytes named `front.png` return no fixture readings, while actual sample bytes still work under a renamed filename. Then reconcile the Node runtime with existing Python OCR/persistence services, preserve the new UI, verify manufacturer/MSME/consumer/inspector/admin permissions, and implement the outstanding legal review and live-service integration against the original specification. Commit and push small checkpoints before session limits; no automatic work or push after execution stops is guaranteed.

---

# Handoff

The feature/india-regulatory-guidance branch preserves the original main checkpoint 84860d4 and adds stakeholder preferences, 45 draft legal references and complaint routing. Review docs/CATALOG.md and docs/SPECIAL.md for boundaries. Permission tests and immutable report tests are in tests/test_india.py. The last integrated suite passed 153 tests. The local demo uses SQLite and Tesseract. Reviewed legal screening requires an approved, effective-dated legal pack. State coverage is partial. External services, hardware and production readiness are unverified.

Next verify the PostgreSQL and MinIO profile using docs/DEPLOYMENT.md and python tests/smoke.py. Check database migrations and object retrieval on that profile. Preserve the original master specification in PROJECT_CONTEXT.md. Use git status -sb and git ls-remote origin to reconcile branch state.

PostgreSQL 16.2 with private filesystem storage has now passed the migration and sample export. Next, obtain the pinned MinIO image or an authorised private test endpoint and run the combined acceptance check documented in DEPLOYMENT.md. The cloud preview and local branch contain the stakeholder phase. GitHub access was restored and remote checkpoint e934e9f was verified.
MinIO adapter now tolerates concurrent bucket creation by another process of the same owner. Four adapter tests and seven scan tests passed. Live combined profile still requires an accessible MinIO image or endpoint.
Five-day release checkpoint: scripts/check-release.sh passed against a fresh SQLite database. The running preview processed a two-panel sample with three demo passes and a matching five-page export. See FIVE_DAY_RELEASE.md for remaining acceptance milestones and LEGAL_REVIEW.csv for the 45 pending provisions.

## Resumed executor checkpoint
Cloud executor and HTTPS Git access work. Clean checkout switched to fix/ocr-fixture-content-match at ad85824; default branch a7188f7 is its ancestor. No remote work needed merging. Three Node OCR fixture regressions pass; root npm lockfile and server TypeScript check added. Continue with real OCR integration and Node persistence/authentication verification. Use npm ci at root (Node 24); Python dependencies use requirements.txt in .venv. Original attachment files are absent; master prompt is docs/PROJECT_CONTEXT.md.

## Node end-to-end milestone (supersedes earlier Node limitations)
Real Node uploads now call shared Python/Tesseract through backend/node_vision.py; runtime sample matching is no longer used. Local private atomic checkpoints persist data across restarts. Password authentication and offline provisioning work; demo identities require LABELSURE_DEMO=1. Preferences never grant privileged roles. Complaints have validated transitions, investigation history, idempotent receipts and revision checks. See NODE_RUNTIME.md before starting either backend.

Verified: 12 Node tests, real HTTP upload/export/access isolation and restart, 157 Python tests, frontend/server TypeScript and lint. Remaining: full Node browser acceptance, concurrent job stress and interruption testing, duplicate/supervisor complaint routing, Node multilingual/evidence PDF fidelity, production persistence/retention and reviewed legal publication. Exact next task: replace the Node ASCII-only PDF renderer using the existing Python snapshot renderer, then compare PDF evidence and text to JSON. No approved legal pack or external services were introduced.


**Node PDF update** — The shared Python renderer replaces the ASCII writer. The HTTP test verified the saved analysis ID, 120 g reading, India checklist and embedded evidence images with pypdf. Revision exports use the original panels referenced by the saved snapshot. Dedicated revision and multilingual visual checks remain pending.

**Current Node complaint milestone** — Verified consent checks, duplicate review, configured escalation, former officer access denial and restart recovery through Express. A 360 px headless Chromium consumer submission reached the receipt with no horizontal overflow after fixing the form checkbox value. All 12 Node tests, lint, both TypeScript checks and production build passed. Live desk mapping remains unverified. Next implement per-provision review history and effective-date gates for the India catalogue. Qualified legal approval remains blocked. No reviewed executable pack is active.

## Node India reference review

Verified through npm test (12 passing), lint and production build including both TypeScript checks. Express and India.tsx now support per-provision versioned annotations, separate administrator review with a reason, and audit records. Only accepted guidance within inclusive dates and territory enters new reports for non-excluded definitions. Older reports remain frozen. Legacy unreviewed notes remain in administrator history. Accepted notes coexist when their periods overlap. The shared demo has one administrator, so use two provisioned accounts for review. The Python API retains its separate note workflow.

Verified — independently reviewed replacements and withdrawals retire the selected note from the effective date. Audit history and saved reports remain intact. Guidance cannot change demo verdicts. Node HTTP and two-account Chromium review tests passed, along with TypeScript, lint and production build. Production PostgreSQL/MinIO integration remains pending. Qualified legal approval is blocked on external review.

## Node production phase 1

Implemented and contract-tested locally. Six targeted Node tests, both TypeScript checks, lint and build passed. Live storage acceptance pending. Use Node 24 and npm run build. Set these variables for both the offline account command and server.

- NODE_ENV=production, LABELSURE_STORAGE=postgres-s3, DATABASE_URL (postgresql:// URL with sslmode=verify-full), S3_ENDPOINT (HTTPS origin), S3_BUCKET (existing private bucket), S3_ACCESS_KEY, S3_SECRET_KEY. Optional S3_REGION defaults to us-east-1.
- LABELSURE_DEMO=0, APP_ORIGIN (exact HTTPS origin without trailing slash), COOKIE_SECURE=true, SESSION_SECRET (random, at least 32 characters), SESSION_TTL_SECONDS (1–86400). Terminate HTTPS at a trusted ingress. API limit is 180 requests/minute per socket IP, shared behind a proxy. Failed login limit is 10 per 15 minutes.

Only schema setup takes a transaction-scoped advisory lock. Startup creates labelsure_node_state if absent. Metadata is one binary checkpoint. Private evidence uses immutable labelsure/ keys and loads into memory on restart. Provision bucket access for existence checks and object reads/writes. No automatic local import or orphan cleanup. Rehearse restore and verify live TLS and bucket privacy before rollout. For local pilot use NODE_ENV=development, LABELSURE_STORAGE=local (default), optional LABELSURE_NODE_DATA and explicit LABELSURE_DEMO=1 for synthetic accounts only. Production rejects local fallback.

## Concurrent checkpoints and workflow guards

Implemented and tested locally (18 Node tests, both TypeScript checks, lint and build). PostgreSQL uses a revision column and conditional insert/update. Stop legacy writers before upgrade. Each process serializes remote requests and reloads the full checkpoint and images. Mutations commit at response time, with no intermediate remote OCR checkpoints. A stale write returns 409. Reload before retrying. Local storage retains its exclusive writer. Live multi-process PostgreSQL/S3 recovery, throughput and orphan cleanup remain unverified.

Verified OCR attempt limits, batch membership, analytics filters and suppression, barcode checks and simulator validation. Provider interfaces only in server/integrations.ts. ENABLE_LEGAL_PACKS, ENABLE_PRODUCT_LOOKUP, ENABLE_MARKETPLACE, ENABLE_NUTRITION_SCORE and ENABLE_SCALE default off. Setting 1 without an implementation reports unconfigured. Live use still requires approved legal packs and nutrition rubric, provider access and calibrated hardware.

## Governance and recovery checkpoint

Run npm test, npm run lint, npm run build, then python tests/node/pilot_browser.py and python tests/node/review_browser.py. The inspector proposes a correction and accepts it with a reason in Review. The linked report reuses the original demo pack. Guidance links remain drafts.

Administrators set a window of 1–3650 days in #privacy. No expiry is configured by default. Expiry identifies records for manual confirmation. Deletion includes linked revisions, complaints, flags and unshared evidence. Audit events stay. Confirm retention obligations and backup policy before use.

Remote readers and writers now take a session advisory lock during checkpoint I/O. Upgrade all writers together. Use a private unversioned bucket with GetBucketVersioning, DeleteObject and HEAD access (including permission to distinguish absent keys). A failed removal after SQL commit leaves pending keys in #privacy for retry. Test with real PostgreSQL and MinIO before rollout, including failed deletes, concurrent uploads of identical evidence and restore. This does not purge backups or historical object versions.

## Verification suite

Run `bash scripts/verify.sh` from a provisioned checkout with Node 24, root npm dependencies, Python dependencies in .venv, Tesseract and Noto fonts. The invoking Python needs Playwright and Chromium (optional CHROMIUM_PATH). The workflow uses disposable data and scans tracked files, built assets and generated reports. Run `.venv/bin/python tests/node/benchmark.py` separately for six waves of five concurrent single-product uploads with real OCR. Timings include local HTTP transfer and are specific to synthetic panels. Live service validation requires separate disposable credentials.
