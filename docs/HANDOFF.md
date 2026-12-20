# Handoff

The feature/india-regulatory-guidance branch preserves the original main checkpoint 84860d4 and adds stakeholder preferences, 45 draft legal references and complaint routing. Review docs/CATALOG.md and docs/SPECIAL.md for boundaries. Permission tests and immutable report tests are in tests/test_india.py. The last integrated suite passed 153 tests. The local demo uses SQLite and Tesseract. Reviewed legal screening requires an approved, effective-dated legal pack. State coverage is partial. External services, hardware and production readiness are unverified.

Next verify the PostgreSQL and MinIO profile using docs/DEPLOYMENT.md and python tests/smoke.py. Check database migrations and object retrieval on that profile. Preserve the original master specification in PROJECT_CONTEXT.md. Use git status -sb and git ls-remote origin to reconcile branch state.

PostgreSQL 16.2 with private filesystem storage has now passed the migration and sample export. Next, obtain the pinned MinIO image or an authorised private test endpoint and run the combined acceptance check documented in DEPLOYMENT.md. The cloud preview and local branch contain the stakeholder phase. GitHub access was restored and remote checkpoint e934e9f was verified.
MinIO adapter now tolerates concurrent bucket creation by another process of the same owner. Four adapter tests and seven scan tests passed. Live combined profile still requires an accessible MinIO image or endpoint.
Five-day release checkpoint: scripts/check-release.sh passed against a fresh SQLite database. The running preview processed a two-panel sample with three demo passes and a matching five-page export. See FIVE_DAY_RELEASE.md for remaining acceptance milestones and LEGAL_REVIEW.csv for the 45 pending provisions.
