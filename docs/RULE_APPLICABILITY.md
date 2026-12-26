# Rule Applicability Model (Phase 5)

Implemented in [`backend/compliance.py::evaluate_applicability`](../backend/compliance.py).

## Applicability States (Never Conflated with `Pass`)

| State | Meaning | Included in Verified Pass/Fail? |
|---|---|---|
| `APPLICABLE` | Category, origin, package type, pre-packaged flag, jurisdiction, and effective date match with no exemption | Yes (in sandbox or once approved) |
| `NOT_APPLICABLE` | Definitely outside scope (e.g., `R-12` FSSAI on non-food, `R-10` on domestic, `R-04` before `2022-10-01`) | No — listed under `exempt_or_non_applicable` |
| `EXEMPT` | Recorded exemption, industrial/institutional consumer pack (LMPC Rule 3), or bulk quantity `> 25 kg`/`> 25 L` (non-cement/fertiliser) | No — listed under `exempt_or_non_applicable` |
| `CONTEXT_REQUIRED` | Required metadata (`category`, `origin`, `package`, `jurisdiction`, `date`) is missing or `unknown` | No — listed under `missing_context` |
| `SOURCE_PENDING` | Underlying regulatory source is not yet verified | No — stays `Unverified` |

## Effective-Date Boundary Handling

- Assessment date MUST come explicitly from `context.date` (`YYYY-MM-DD`); the engine never silently uses the system clock.
- Example (`R-04`, LMPC Rule 6(11), inserted via `G.S.R. 779(E)`, deferred by `G.S.R. 226(E)`):
  - `2022-09-30` → **`NOT_APPLICABLE`**
  - `2022-10-01` → **`APPLICABLE`**
- Framework separation: `R-06`, `R-07`, and `R-12` live under **`FSSAI`** (category `Food` only); `R-01`–`R-05`, `R-08`–`R-11` live under **`LMPC`**; `R-13` lives under **`LM_ACT`**.
