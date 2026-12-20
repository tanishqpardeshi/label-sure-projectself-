# Specialist workflows

The three workflows use the existing Alembic schema, session and private image store. See [the project brief](PROJECT_CONTEXT.md), section 9, items 11–13. Tests run from the project root with `python -m pytest -q tests/test_special.py`. The API tests use the real queue and Tesseract.

## Private complaints

1. Sign in as a consumer. Use **My complaints**, name one product, describe the suspected issue and attach 1–6 photos. Use fictional details and sample images in shared demo accounts. Contact and coarse area are independently opt-in.
2. Select the demonstration scan and submit. Save the receipt number and open the linked scan to review processing. The consumer can return to the receipt to see the history.
3. Opt in to state or union territory routing, or use general review without sharing a location. The assigned inspector sees a private queue. Photos matching an earlier complaint by the same consumer to the same inspector are flagged for comparison. The inspector decides whether the complaint is a duplicate.
4. Choose *In review* or *Investigating*. Document observations in the internal investigation notes, then add a separate update for the consumer. Use *Escalated* to request internal follow-up. After investigation or escalation, *Resolved* records the resolution and closes the receipt. *Duplicate* and *Closed* also end the workflow. No decision certifies a product, establishes a violation or sends a message to an authority.

### Internal routing

The server reads operator-managed JSON maps of exact Indian state and union territory names to active inspector account emails. An asterisk is the optional general desk. Example configuration for fictional provisioned accounts follows.

```sh
export COMPLAINT_ROUTES='{"Delhi":"delhi@example.invalid","*":"general@example.invalid"}'
export COMPLAINT_ESCALATIONS='{"*":"supervisor@example.invalid"}'
```

With a configured map, a missing destination, inactive account or non-inspector returns HTTP 503. Without a routing map the local prototype assigns the first active inspector by email. Without an escalation map the receipt stays with its assigned inspector, marked for internal review. A configured transfer immediately revokes the former inspector's access to the receipt, scan and notes. New assignments trigger the existing in-app preference and deduplication checks. Approval of operational jurisdiction boundaries and recipients is still required. These desks are local workflow labels.

Consumers can expand **Consumer rights and help in India** for practical evidence guidance, [the Consumer Protection Act, 2019](https://consumeraffairs.gov.in/pages/consumer-protection-acts), [National Consumer Helpline](https://consumerhelpline.gov.in/public/) and [e-Jagriti](https://e-jagriti.gov.in/). Links are opened manually. No receipt or case data travels with them.

The standard image worker processes a dedicated `Analysis(kind="complaint")`. Receipt data, consent, hashes for duplicate review and the status timeline live in a separate owner-scoped `Record(kind="complaint")`. Contact, area and the consumer's description are excluded from the analysis context, report and notification messages. An officer decision creates a `triage` record with actor, timestamp and receipt ID and adds an audit event. Access is limited to the owner and assigned inspector. Different users of a shared demo identity have the same permissions, so shared demos must never receive personal information.

| API | Input and response |
| --- | --- |
| POST /api/complaints | Multipart fields `images` (repeat), `product`, `issue`, `demo=true`, `request_id` (8–64 letters, digits, underscores or hyphens). Optional `contact` requires `contact_consent=true`. Optional `region` must be a state or union territory from `GET /api/regions` and requires `location_consent=true`. The same request ID for this owner returns the original receipt on retry. Use a new ID for a new submission. |
| GET /api/complaints | `offset` defaults to 0 and `limit` defaults to 20, maximum 50. Returns `items` newest first and `more`. |
| GET /api/complaints/{receipt_id} | Private receipt, history and linked analysis ID. An inaccessible receipt returns HTTP 404 for eligible roles. |
| POST /api/complaints/{receipt_id}/triage | Inspector only. JSON fields `status` (choose from the receipt’s `next_steps`), `note` for the complainant and `revision` (current history length). Private `investigation` text is mandatory for investigation, escalation and resolution. Transfers return the receipt ID and `transferred=true`. HTTP 409 for stale or closed receipts. |

## Nutrition report

Upload `samples/nutrition.png` as a new analysis and open **Nutrition report** from the completed report. Expand a nutrient to see the exact OCR line, confidence and highlighted panel. **Download JSON** exports the same data. The owner or assigned inspector can retrieve `GET /api/nutrition/{analysis_id}`.

The report is a separate projection of saved OCR regions, identified by `parser_version`, using the threshold pinned in the inspection pack. It never updates screening findings. Version 1 handles single-column English labels with explicit energy in kcal or kJ and nutrients in g or mg. It retains missing, ambiguous and conflicting values. Unsupported layouts, missing units and low confidence require review. Original region text preserves printed precision.

A clear labelled basis must appear on the nutrient panel. A per-serving basis also needs a readable positive serving size. Decimal arithmetic computes the printed amount × 100 ÷ basis amount, then rounds half up to two decimal places. The output follows the printed unit family, either 100 g or 100 mL. No density or serving size is assumed. No scoring or dietary advice is available without a reviewed, named, versioned rubric and complete inputs.

## Weighing simulator

Open **Scale simulator** from a completed analysis. Enter the simulated instrument ID, calibration date, unit, gross and tare masses, optional declared mass and sampling context. Only the owner or assigned inspector can read the history. Each successful reading creates a separate `simulation` record with the actor, time and linked analysis. Disconnecting returns HTTP 409 without saving a reading.

`POST /api/scale/{analysis_id}` accepts a JSON object such as the following.

```json
{
  "instrument": "SIM-01",
  "unit": "g",
  "gross": "125",
  "tare": "6",
  "declared": "120",
  "sampling": "Fictional lot 7, sample 1",
  "calibrated_until": "2020-01-01",
  "connected": true
}
```

`GET /api/scale/{analysis_id}` returns the history and report identifiers. Calibration uses UTC dates and remains current through the printed date. The example gives 119 g and an expired calibration. The simulator uses only entered values. A photograph never supplies a physical measurement. Readings are explicitly labelled as simulations.

The `Scale` protocol defines a timestamped read. Only `SimulatedScale` is enabled. No live instrument or reviewed Maximum Permissible Error rule is configured. The comparison function rejects missing calibration, stale calibration, absent declared mass, absent review metadata and incompatible tolerance units. The test-only synthetic absolute-error fixture includes the exact boundary. The HTTP client cannot supply tolerances. Operational activation requires validation of hardware, calibration provenance and an authoritative sampling and tolerance policy.

## Accounts and notifications

Provision accounts using the operator commands in the project README. The demo endpoint only enters the predefined passwordless accounts when demo mode is enabled. Password login uses Argon2 and a generic rejection. The prototype limits repeated sign-in attempts per connecting address in one process. Deploy a shared gateway limit before using replicas.

A successful sign-in rotates the browser session. The server stores a token digest with a 12-hour expiry. Sign-out invalidates that session. A profile update accepts only the display name and notification preferences. In-app alerts belong to one account, support idempotent read marking and use per-user deduplication keys. A feedback score from 1–5 plus optional comment is saved as a private record. External messaging stays disabled.
