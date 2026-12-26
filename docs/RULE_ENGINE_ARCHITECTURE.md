# Rule Engine & Governance Architecture (Phase 5)

## 1. Three Strictly Separated Rule Lanes

| Lane | Module | Status | Where Executed |
|---|---|---|---|
| **Demo Rules** (`DEMO-QTY`, `DEMO-MRP`, `DEMO-DATE`) | [`backend/engine.py`](../backend/engine.py) | Published synthetic demo pack (`v1`) | Standard screening reports (`/api/analyses/{id}`) |
| **Draft Regulatory Registry** (`R-01`–`R-13`) | [`backend/compliance.py`](../backend/compliance.py), [`backend/compliance_api.py`](../backend/compliance_api.py) | `DRAFT` / `PENDING_HUMAN_REVIEW` (`active=False`) | Isolated **Sandbox** only (`/api/compliance/sandbox/evaluate`) |
| **Approved Active Rules** | `compliance_rule_records` (`state='published'`, `approval_status='ACTIVE'`) | **`0 / 13` currently approved** | Excluded from normal demo reports until qualified approval |

## 2. Controlled Operator Library (No Arbitrary Code Execution)

All rules select from `CONTROLLED_OPERATORS` in [`backend/compliance.py`](../backend/compliance.py):
`product_identity`, `net_quantity`, `mrp_declaration`, `usp_decimal_check`, `date_declaration`, `shelf_life_order`, `batch_identifier`, `responsible_entity`, `consumer_care`, `country_of_origin`, `physical_placement`, `food_specific_fssai`, `hardware_mpe`, `presence`, `numeric_gt`, `pattern_match`.

Submitting any unlisted operator via `POST /api/compliance/rules` returns HTTP `422`.

## 3. Orthogonal Status Model

Every sandbox evaluation keeps six dimensions strictly independent:
1. `ocr_confidence` (raw/normalized recognition reliability, threshold `0.85`)
2. `evidence_sufficient` (linked bounding box + non-conflicting + no extraction issue)
3. `applicability_status` (`APPLICABLE` / `NOT_APPLICABLE` / `EXEMPT` / `CONTEXT_REQUIRED` / `SOURCE_PENDING`)
4. `outcome` (`Pass` / `Fail` / `Warning` / `Unverified`)
5. `approval_status` (`PENDING_HUMAN_REVIEW` / `APPROVED` / `ACTIVE` / `SUPERSEDED` / `REJECTED`)
6. `human_review_required` (boolean)

Confirmed **`Fail`** requires an approved active rule, sufficient reliable evidence, resolved context, and an explicit failed condition. Unapproved drafts automatically demote `Fail` → `Warning` with `demoted_from_fail_because_unapproved=true`. Zero approved applicable rules always returns **`"No approved applicable rules"`** (never `"Compliant"`).

## 4. Database Schema & Safe Migration (`a9f3e2c1b4d8`)

Added 5 additive tables via [`migrations/versions/a9f3e2c1b4d8_phase5_compliance_registry.py`](../migrations/versions/a9f3e2c1b4d8_phase5_compliance_registry.py) (`down_revision = 755cb25bbd57`):
- `regulatory_frameworks` (6 seeded frameworks)
- `regulatory_sources` (45 seeded entries from `docs/LEGAL_REVIEW.csv`)
- `compliance_rule_records` (13 seeded `R-01`–`R-13` draft records, unique `(rule_id, version)`)
- `rule_test_fixtures` (35 seeded synthetic fixtures linked to rule records)
- `compliance_approvals` (immutable governance audit trail)

### Rollback & Upgrade Commands
```bash
# Upgrade to latest schema
alembic upgrade head
# Roll back Phase 5 additive tables without touching analyses/reports
alembic downgrade 755cb25bbd57
```

## 5. Separation-of-Duties Lifecycle

`draft` → `submit` (`in_review`) → `decision` (`approved` / `rejected`, **blocked `409` if same actor as creator/submitter OR if source is not `SOURCE_VERIFIED`**) → `publish` (`published` / `ACTIVE`, automatically marks prior published version `superseded`). All historical analysis snapshots remain immutable and pinned to their original `version`.
