# Five-day delivery target

The deliverable is a runnable, tagged pilot candidate with evidence-linked package scans, five stakeholder entry points, private complaints, correction history and reproducible exports. The original full specification remains in PROJECT_CONTEXT.md. The following milestones are deadlines measured from sprint start. Work can finish earlier.

| By | Deliverable | Acceptance |
|---|---|---|
| Day 1 | Repeatable release checks | Run scripts/check-release.sh in a provisioned checkout. Capture a real OCR sample scan and compare JSON with its PDF. |
| Day 2 | Package and rule review | Exercise retail packaged food first. Record applicable clauses, commencement dates, amendments and exceptions with a qualified reviewer. Unapproved references retain their draft status. |
| Day 3 | Stakeholder and complaint rehearsal | Manufacturer and MSME upload, consumer files a private complaint, assigned inspector investigates and escalates, administrator reviews reference history. Verify access from a second account. |
| Day 4 | Deployment and recovery rehearsal | Run the documented PostgreSQL/MinIO probe when an endpoint is available, restore a test backup, and check evidence downloads. Record the precise storage configuration tested. |
| Day 5 | Pilot candidate | Build from the release commit, run browser and API smoke tests, review open defects, tag the verified build and deliver scope, setup and known limits. If live prerequisites are unavailable, ship the tested private demo configuration and list remaining external validation. |

The five-day window covers engineering delivery. Legal approval, real device validation and access to external partner systems depend on their respective owners.
The 45-row [legal review worksheet](LEGAL_REVIEW.csv) records candidate provisions and the evidence needed for review. Editing the worksheet has no effect on production rule publication.
