# LabelSure GitHub Branch & PR Consolidation Plan

- **Repository:** `https://github.com/tanishqpardeshi/label-sure-projectself-`
- **Current default branch:** `feature/india-regulatory-guidance` (`862f00c6d98056390dabab418053e215f191e966`)
- **Date:** 2026-12-25
- **Merges performed:** **None** (per repository stabilization policy; awaiting explicit owner approval).

## 1. Active Branches

| Branch | Role | Notes |
|---|---|---|
| `feature/india-regulatory-guidance` | Current default branch | Base of PR #2 (`862f00c6d98056390dabab418053e215f191e966`). |
| `feature/phase-3-integration` | Historical checkpoint | Ancestor of Phase 4 / 4.5 / 5 (`adda29330a2880874a181c463d027c8dfeccacce`). |
| `feature/phase-4-ocr-enhancement` | Historical checkpoint | Ancestor of Phase 4.5 / 5 (`1381bd540a63252244779d36af7e223b3eb7db99`). |
| `feature/phase-4-5-ocr-optimization` | PR #2 head | `eacd27b21b463c0c321df15d481cd9e402f41c6b` — GitHub Actions **PASS**. |
| `feature/phase-5-compliance-engine` | PR #3 head | Merges `eacd27b` + restores `Draft Sandbox` tab + CI stabilization docs. |
| `fix/ocr-fixture-content-match` | Historical branch | Kept untouched (`af5d7714ef398e735231814cc47487fcb29f092e`). |

## 2. Pull Requests

| PR | Base ← Head | State | Checks |
|---|---|---|---|
| **PR #2** | `feature/india-regulatory-guidance` ← `feature/phase-4-5-ocr-optimization` | OPEN (Draft, unmerged, `MERGEABLE`) | `verify` **PASS** (push `51791127601`, PR `51791131934`) |
| **PR #3** | `feature/phase-4-5-ocr-optimization` ← `feature/phase-5-compliance-engine` | OPEN (Draft, unmerged, `MERGEABLE`) | Updated after push; verify green before merging |

## 3. Safe Merge Sequence (For Owner Execution)

1. Mark **PR #2** ready for review, verify review approval, and merge into `feature/india-regulatory-guidance` (prefer regular merge commit — do **not** squash if preserving incremental phase history, and do **not** force push).
2. Retarget **PR #3** base from `feature/phase-4-5-ocr-optimization` to `feature/india-regulatory-guidance`.
3. Confirm PR #3's diff contains **only** Phase 5 changes plus the `Report.tsx` tab restoration and stabilization docs, and confirm GitHub Actions `verify` passes on PR #3.
4. Mark **PR #3** ready for review, approve, and merge into `feature/india-regulatory-guidance`.
5. Keep all historical phase branches until the owner decides to archive them.

## 4. Recommended Stable Branch Structure (Before Phase 6)

- Create a conventional protected **`main`** branch from the consolidated post-PR #3 commit and switch GitHub's default branch from `feature/india-regulatory-guidance` to `main` (only with owner approval).
- Enable branch protection on `main`: require PR review, require the `verify` status check to pass, disallow force pushes and branch deletions.
- Branch **Phase 6** work as short-lived feature branches from `main` (e.g., `feature/phase-6-pilot-validation`, `feature/phase-6-fastapi-admin-parity`).

## 5. Regulatory Safeguards Preserved

- `docs/LEGAL_REVIEW.csv`: `43/45` `SOURCE_VERIFIED`, `2/45` `SOURCE_IDENTIFIED` (`PC-04`, `KL-01`), `45/45` `PENDING_HUMAN_REVIEW`, `0` `APPROVED`, `0` `ACTIVE`.
- All 13 Phase 5 draft rule families (`R-01`–`R-13`) remain `active=False` and isolated inside the Draft Regulatory Sandbox.
- Demo mode remains disabled (`LABELSURE_DEMO=0`) in production checks.
