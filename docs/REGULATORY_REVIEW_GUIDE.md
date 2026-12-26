# LabelSure Regulatory Review Guide (Phase 5)

This guide defines the human-in-the-loop legal review workflow for moving entries in [`docs/LEGAL_REVIEW.csv`](LEGAL_REVIEW.csv) and draft rules in [`backend/compliance.py`](../backend/compliance.py) from `PENDING_HUMAN_REVIEW` to `APPROVED` and `ACTIVE`.

> **Important:** AI-assisted primary-source research and passing software tests do **not** constitute qualified legal advice, statutory interpretation, or approval. Zero (`0/45`) entries are approved or active at the end of Phase 5.

## 1. Status Lifecycle (Strictly Separated Axes)

| Axis | Allowed Values | Purpose |
|---|---|---|
| **Source status** | `SOURCE_PENDING`, `SOURCE_IDENTIFIED`, `SOURCE_VERIFIED` | Tracks whether an authoritative primary gazette/notification PDF has been located and cross-checked. |
| **Implementation status** | `IMPLEMENTED_DRAFT`, `TESTED_DRAFT` | Tracks engineering progress only — never implies legal approval. |
| **Approval status** | `PENDING_HUMAN_REVIEW`, `APPROVED`, `ACTIVE`, `SUPERSEDED`, `REJECTED` | Legal governance state controlled by human reviewers. |

## 2. Hard Gates Enforced by Code

In [`backend/compliance_api.py`](../backend/compliance_api.py):

1. **Role-based access control:** Only `maintainer` accounts can create/edit drafts, submit for review, record approval/rejection decisions, publish, or retire rules. Manufacturers, MSMEs, consumers, and unauthorized callers receive `403`.
2. **Separation of duties:** The actor who created or submitted a rule draft **cannot** approve the same version (`POST /api/compliance/rules/{id}/decision` rejects self-approval).
3. **Primary-source gate:** A rule referencing a `SOURCE_IDENTIFIED` or `SOURCE_PENDING` entry (such as `PC-04` / `R-10` or `KL-01`) **cannot** be approved until its source record is updated to `SOURCE_VERIFIED` with exact official citation and effective date.
4. **Publication gate:** Only `APPROVED` versions can be published (`POST /api/compliance/rules/{id}/publish`). Publishing marks any prior active version of the same `rule_id` as `SUPERSEDED` while leaving historical analysis snapshots pinned to the exact version evaluated at run time.
5. **No silent demo mixing:** Unapproved drafts run strictly inside the isolated Regulatory Sandbox (`POST /api/compliance/sandbox/evaluate`) and never appear as approved findings in standard reports.

## 3. Two Outstanding Source Clarifications (`SOURCE_IDENTIFIED`)

Before those entries can enter approval review, a qualified reviewer must pull and confirm:

1. **`PC-04` (`R-10` — Country of origin, Rule 6(1)(aa) of LMPC Rules 2011):** Confirm the exact G.S.R. notification PDF inserting Rule 6(1)(aa), its effective date, and domestic vs imported applicability scope.
2. **`KL-01` (Kerala Legal Metrology (Enforcement) Rules, 2012):** Pull the exact Kerala Gazette `G.O.(P)` notification PDF and latest Schedule X verification fee schedule from `lmd.kerala.gov.in`.

## 4. Review Checklist for Each Provision (`docs/LEGAL_REVIEW.csv`)

For each of the 45 entries, a qualified legal/regulatory reviewer must verify and record:

1. **Authoritative text & latest amendment:** Confirm no post-research amendment has superseded the cited G.S.R. / F. No. notification (note pending effective dates such as `G.S.R. 789(E)` w.e.f. `2027-01-01` and FSSAI Direction dated `2026-01-06` → `2027-07-01`).
2. **Jurisdiction & framework separation:** Confirm LMPC vs FSSAI vs BIS vs Consumer Protection vs State enforcement boundaries (e.g., `R-12` stays under `FSSAI`).
3. **Applicability & exemptions:** Verify Rule 3 / Rule 26 exemptions, small-package thresholds, industrial/institutional exclusions, and medical device provisos (`G.S.R. 778(E)`).
4. **Evidence sufficiency & hardware limits:** Confirm whether the declaration can actually be evaluated from package images alone (`R-11` requires calibrated physical scale; `R-13` requires calibrated weighing device & sampling plan).
5. **Reviewer identity & date:** Record real reviewer name/bar/role and ISO review date inside the database approval audit log (`compliance_approvals`) and `LEGAL_REVIEW.csv` — never fabricate placeholders.

## 5. Step-by-Step Admin Workflow

1. Sign in as a `maintainer` and open **Rules → Draft registry (R-01–R-13)**.
2. Run fixtures (`POST /api/compliance/rules/{id}/fixtures/run`) and inspect expected vs actual outcomes.
3. Submit the draft for review (`POST /api/compliance/rules/{id}/submit`).
4. Sign in as a **second** `maintainer` reviewer, verify the primary source citation, and submit `APPROVED` or `REJECTED` with a written rationale (`POST /api/compliance/rules/{id}/decision`).
5. Publish the approved version (`POST /api/compliance/rules/{id}/publish`) and verify historical snapshots remain unchanged via `GET /api/compliance/rules/{id}/history`.
6. To revert a published rule, retire it (`POST /api/compliance/rules/{id}/retire`); do not mutate historical snapshots.

## 6. Database Migration Rollback Reference

```bash
# Inspect current head (Phase 5 adds revision a9f3e2c1b4d8 on top of 755cb25bbd57)
alembic current

# Roll back Phase 5 additive tables only (preserves analyses & snapshots)
alembic downgrade 755cb25bbd57

# Re-apply Phase 5 tables
alembic upgrade head
```
