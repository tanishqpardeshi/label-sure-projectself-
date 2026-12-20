# Development record

1. Established the initial Alembic migration and checked the 41 deterministic engine and PDF tests. The early handoff covered this milestone.
2. Connected private intake, the durable worker, Tesseract, the rule engine and saved exports. Fixed missing JSON disclaimer metadata. Added access, retry and concurrency coverage.
3. Integrated field capture, mixed-script OCR, local codes, assignments, correction revisions and controlled publication. Exercised a rule version change with a queued analysis.
4. Connected partial batches, scoped partner submissions, analytics and notification deduplication. Added complaint isolation and separate nutrition and simulated scale views.
5. Verified 143 automated tests, benchmarked 30 local synthetic runs, built and linted the client and inspected the report and exported PDF. Fixed the Playwright camera-denial stub and repeated all browser checks.
6. Recovered space from this build's unused cache and combined Docker application copies into one layer. Tested a fresh two-container install with Tesseract 5.3. The worker processed a sample and the JSON and three-page PDF agreed. Updated the internal worker health probe to contact the web service directly after an inherited proxy returned 403.
7. Both Compose services reported healthy after the probe fix. The subsequent parser fallback preserves raw regions with an Unverified outcome. Added parser outage and stale worker lease regression tests. Restarted the cloud app and checked its sample JSON and PDF again.

8. Preserved the stakeholder phase on feature/india-regulatory-guidance after confirming the original master specification matched the upload. Prior integrated pytest run recorded 153 passes. npm run build and npm run lint passed. Captured four walkthrough screens. git ls-remote returned no advertised refs on the supplied repository.

9. Connected origin and preserved the existing local history. Current checks: python -m pytest -q passed 153 tests (two dependency warnings), ruff check backend tests passed, npm run lint and npm run build passed. alembic check passed with SQLite and an isolated PostgreSQL 16.2 instance. BASE_URL=http://127.0.0.1:8334 python tests/smoke.py passed with PostgreSQL and private filesystem storage after the web server became ready. It verified two real panels and a five-page PDF. docker compose --profile services config --quiet passed. Pulling the pinned MinIO image was denied on Docker Hub and Quay. Added the combined service probe and instructions. It requires registry access or a supplied private test instance.
