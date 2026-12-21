# Node runtime: local pilot scope

The root `npm start` serves the updated React UI and the Node/Express API. `demo.sh` and Docker Compose still run the separate Python/FastAPI application. They do not share accounts, storage or jobs. Preserve both; do not infer Node readiness from Python results.

## Install and run

Use Node 24, Python 3.12, Tesseract 5 and Noto fonts. From the repository root:

```sh
python -m venv .venv
.venv/bin/pip install -r requirements.txt
npm ci
npm run build
LABELSURE_DEMO=1 NODE_ENV=production npm start
```

The last command enables disposable demo identities explicitly. Use only synthetic data in that mode. Without `LABELSURE_DEMO=1`, role buttons select an intended workflow but cannot grant a role or authenticate anyone. Password accounts must be provisioned by the operator. Perspectives, including MSME, inspector and administrator, never change server permissions.

For password mode, stop the Node server and pass an object containing `email`, `name`, `role` and a 12–256 character `password` as JSON on standard input to `node scripts/node-account.ts`. Use a private password-manager integration or an interactive stdin producer; do not put passwords in arguments, repository files or shell history. Allowed roles are manufacturer, consumer, inspector and maintainer (administrator). Rerunning for an existing email performs operator recovery and invalidates that account's sessions. Restart with `LABELSURE_DEMO=0 NODE_ENV=production npm start`. Set `COOKIE_SECURE=true` and `APP_ORIGIN` to the exact HTTPS origin for a secured deployment. No public deployment has been verified.

`LABELSURE_PYTHON` can select another provisioned Python executable. Default is `.venv/bin/python`, then `python3`. Uploaded originals are retained privately; Pillow validates and normalizes the displayed PNG, applies EXIF/rotation and validates the crop. Tesseract reads real pixels (including the sample action), with full-panel evidence coordinates and English/Hindi models. Deterministic sample readings remain only in isolated regression tests. An unavailable engine creates a failed, retryable inspection.

## Storage and recovery

`LABELSURE_NODE_DATA` defaults to `.local/node`. Atomic, fsynced, versioned binary checkpoints persist accounts, sessions, images, reports, complaints, notifications and audit records before API responses and at processing boundaries. Directory/file modes are 0700/0600. A process lock rejects a second writer; dead process locks are recovered on startup. Never share this directory between hosts or containers. Interrupted processing becomes an explicit retryable failure after restart.

This is a **single-process local pilot**, not PostgreSQL/MinIO integration. It keeps all data in memory and writes a whole checkpoint; large-dataset performance, automatic retention, transactional relational integrity and multi-host operation are pending. Stop the server and copy the entire private directory to back it up. Restore only trusted operator backups while stopped. Do not delete a live lock or overwrite a checkpoint to repair an error. Corrupt/unknown formats fail startup instead of resetting data. A write failure returns 503 and requires operator recovery/restart. Node data is separate from Python Alembic storage, so no Python schema migration was changed.

## Verified scope and remaining gaps

`npm test` runs real Node HTTP tests with isolated storage and locally provisioned accounts: upload/OCR, private images and exports, non-escalating preferences, complaint isolation/status history, login/logout and restart persistence. OCR integration additionally tests crop, rotation, blank/corrupt images and missing engines. `npm run check`, `npm run lint` and `npm run build` cover server and frontend.

Complaints support private receipts, idempotent submissions, same-consumer photo duplicate candidates, assigned-officer transitions, investigation notes and stale-revision rejection. Set COMPLAINT_ROUTES and COMPLAINT_ESCALATIONS to JSON objects mapping state names or "*" to active inspector emails. Without escalation configuration the case stays assigned. Nothing is forwarded to an authority.

All executable checks remain synthetic demo checks. India references are draft guidance; there is no approved legal pack. Qualified review of official clauses, amendments, dates, exceptions and state coverage is still required. MSME preference grants no exemption. External identity, marketplace, live scales and production infrastructure remain blocked by their existing prerequisites.



**Node PDF update** — The shared Python renderer replaces the ASCII writer. The HTTP test verified the saved analysis ID, 120 g reading, India checklist and embedded evidence images with pypdf. Revision exports use the original panels referenced by the saved snapshot. Dedicated revision and multilingual visual checks remain pending.

**Current Node complaint milestone** — Verified consent checks, duplicate review, configured escalation, former officer access denial and restart recovery through Express. A 360 px headless Chromium consumer submission reached the receipt with no horizontal overflow after fixing the form checkbox value. All 12 Node tests, lint, both TypeScript checks and production build passed. Live desk mapping remains unverified. Next implement per-provision review history and effective-date gates for the India catalogue. Qualified legal approval remains blocked. No reviewed executable pack is active.
