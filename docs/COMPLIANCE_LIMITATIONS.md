# LabelSure Compliance Engine Limitations (Phase 5)

Explicit technical, evidentiary, hardware, and legal limitations of the Phase 5 compliance engine. These boundaries must remain visible to users and reviewers.

## 1. Regulatory & Legal Limitations

- **Zero approved or active statutory rules:** All `45/45` entries in [`docs/LEGAL_REVIEW.csv`](LEGAL_REVIEW.csv) remain `PENDING_HUMAN_REVIEW` (`0` `APPROVED`, `0` `ACTIVE`). Standard product screening reports continue to run **only** the illustrative `DEMO` rule pack (`v1`) with explicit disclosure.
- **Draft research is not legal approval:** `43/45` entries are `SOURCE_VERIFIED` via official government publications and `2/45` (`PC-04`, `KL-01`) are `SOURCE_IDENTIFIED` awaiting exact amendment/state PDFs. Qualified human legal counsel must verify every clause, amendment, effective date, and exemption before publication.
- **Pending effective dates & transitions:** Several researched provisions have future effective/transition dates (e.g., E-Commerce Amendment Rules 2026 `G.S.R. 789(E)` w.e.f. `2027-01-01`; FSSAI label-transition directive `2026-01-06` → `2027-07-01`). Applicability evaluation requires explicit `assessment_date` context and does not auto-project future policy changes.
- **No automated adjudication, penalties, or certification:** LabelSure is a screening and decision-support aid. It cannot issue statutory notices, levy penalties, or certify legal compliance.

## 2. Applicability & Context Limitations

- **Unknown context never becomes `Pass`:** Missing context such as domestic vs imported (`origin`), food vs non-food (`category`), or industrial/institutional vs retail routes checks to `CONTEXT_REQUIRED` rather than silently assuming applicability or exemption.
- **No zero-rule `Compliant` outcome:** When zero approved applicable rules apply, the decision engine explicitly reports `"No approved applicable rules"` — never `"Compliant"`.
- **Separate food framework:** Food-specific checks (`R-12`, `R-06`, `R-07`) belong to `FSSAI` regulations rather than `LMPC`, and advertising claim substantiation (`AC-01`–`AC-03`) requires scientific/lab records outside OCR.

## 3. Evidentiary & OCR Limitations

- **OCR confidence ≠ legal compliance:** High OCR confidence establishes legibility of text observed in an image, not authenticity, completeness, or legal conformance.
- **Missing declaration handling:** A missing OCR reading stays `Unverified` unless a verified absence rule and complete coverage of all relevant package panels are established.
- **Draft safety demotion:** Inside the Regulatory Sandbox, unapproved draft rules demote `Fail` to `Warning` and attach the `DRAFT REGULATORY SIMULATION — NOT AN OFFICIAL COMPLIANCE DETERMINATION` banner.
- **Synthetic validation only:** OCR accuracy (`93.40%` on `LabelSure_Synthetic_v1`, `96.00%` on `LabelSure_Challenge_v2b`) and rule fixtures (`35/35`) use synthetic data only; real commercial packaging accuracy remains unverified (`0/50` real products).

## 4. Hardware & Physical Measurement Limitations

- **`R-11` (Placement & physical font height):** LabelSure refuses to convert image pixels to millimetres without a verified calibrated reference scale or verified physical package dimensions. Without scale calibration, `R-11` returns `Unverified`.
- **`R-13` (Actual quantity & MPE):** LabelSure cannot determine actual net weight/volume from photographs. Gross, tare, net measurements, measurement uncertainty, calibration status, and sampling records from a verified weighing instrument are required; otherwise `R-13` returns `Unverified`.

## 5. Governance & Deployment Readiness

- Production deployment remains blocked on qualified legal approval (`0/45`), real commercial product photo validation, TLS ingress, PostgreSQL `sslmode=verify-full`, `MINIO_SECURE=true`, OIDC sign-in, OpenTelemetry/SigNoz exporter wiring, and backup/restore rehearsal.
- The Node.js preview runtime retains its existing demo rules/reference notes workflow for AI Studio compatibility; FastAPI remains the authoritative production backend for the Phase 5 compliance registry and sandbox APIs.
