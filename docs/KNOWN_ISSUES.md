# Remaining risks and reproduction

No unresolved false-certification or cross-account access failure was observed in the local suite. This does not constitute an independent security assessment.

- **P1 before shared use** · Anyone who can reach the role demo can use its four identities. Reproduce by switching roles on the login page. Keep all demo data synthetic. Follow DEPLOYMENT.md and test secure deployment separately.
- **P1 before operational decisions** · Reviewed screening has no approved sources or authorisation workflow for live packs. The API accepts demo only. No validated product identity, reviewed nutrition rubric or hardware calibration is available. No pass is official.
- **P2 extraction** · Upload samples/crackers.jpg. Tesseract 5.5 reads the unit in 250 g as 6, leaving quantity unresolved. Review the image or supply a clearer panel. No real commercial photo corpus was provided.
- **P2 recovery** · On a parser exception, raw OCR is retained and all affected checks stay unresolved. This conservatively avoids overlooking a conflicting panel. A crash after object upload and before SQL commit can leave unreferenced private files. Reconcile storage during maintenance.
- **P2 verification** · The automated camera uses Chromium's synthetic stream. Real handset, PWA installation, prolonged offline behavior, accessibility with assistive technology, large datasets and a 4/5 usability score remain unverified. Only an offline notice is cached.
- **P2 infrastructure** · PostgreSQL and MinIO service profile, OIDC issuer, Paddle models, approved map geometry, email, telemetry sinks and public disclosure controls have no live verification. The grid is schematic. Keep public disclosure disabled.
- **P3 dependencies** · TestClient and Authlib emit HTTPX migration warnings. Plan an HTTPX2 compatibility run before upgrading the locked dependencies.

## Current Node runtime limits
- **P1 release**: Node checkpoint storage is single-process, whole-state and memory-resident. Multi-host, relational integrity, automatic retention and scale remain pending. It is separate from the Python SQL/MinIO adapters.
- **P2 workflow**: Live desk configuration remains unverified. Escalation is internal; no external forwarding.
- **Blocked legal approval**: Draft India references do not establish reviewed executable LMPC/state rules. Original referenced Word/PDF attachments are absent; only the stored master prompt is available.

**Node PDF update** — The shared Python renderer replaces the ASCII writer. The HTTP test verified the saved analysis ID, 120 g reading, India checklist and embedded evidence images with pypdf. Revision exports use the original panels referenced by the saved snapshot. Dedicated revision and multilingual visual checks remain pending.

**Current Node complaint milestone** — Verified consent checks, duplicate review, configured escalation, former officer access denial and restart recovery through Express. A 360 px headless Chromium consumer submission reached the receipt with no horizontal overflow after fixing the form checkbox value. All 12 Node tests, lint, both TypeScript checks and production build passed. Live desk mapping remains unverified. Next implement per-provision review history and effective-date gates for the India catalogue. Qualified legal approval remains blocked. No reviewed executable pack is active.
