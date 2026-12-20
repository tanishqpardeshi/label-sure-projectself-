# Specialist workflows

The three workflows use the existing Alembic schema, session and private image store. See [the project brief](PROJECT_CONTEXT.md), section 9, items 11–13. Tests run from the project root with `python -m pytest -q tests/test_special.py`. The API tests use the real queue and Tesseract.

## Private complaints

1. Sign in as a consumer. Use **My complaints**, name one product, describe the suspected issue and attach 1–6 photos. Use fictional details and sample images in shared demo accounts. Contact and coarse area are independently opt-in.
2. Select the demonstration scan and submit. Save the receipt number and open the linked scan to review processing. The consumer can return to the receipt to see the history.
3. The prototype assigns the first active inspector ordered by email. If none is available it returns HTTP 503. This deterministic demo assignment needs an approved routing policy before operational use.
4. Sign in as the assigned inspector. Open **Complaints** and expand a receipt. Compare the suspected issue with the photos, add a note for the complainant and choose *In review* or *Closed*. Reusing the same set of photo bytes in a second complaint from the same consumer to the same officer offers *Duplicate*. The officer makes that decision explicitly. Closed and duplicate decisions are final in this prototype. No authority receives a message or enforcement referral.

The standard image worker processes a dedicated `Analysis(kind="complaint")`. Receipt data, consent, hashes for duplicate review and the status timeline live in a separate owner-scoped `Record(kind="complaint")`. Contact, area and the consumer's description are excluded from the analysis context, report and notification messages. An officer decision creates a `triage` record with actor, timestamp and receipt ID and adds an audit event. Access is limited to the owner and assigned inspector. Different users of a shared demo identity have the same permissions, so shared demos must never receive personal information.

| API | Input and response |
| --- | --- |
| POST /api/complaints | Multipart fields `images` (repeat), `product`, `issue`, `demo=true`, `request_id` (8–64 letters, digits, underscores or hyphens). Optional `contact` requires `contact_consent=true`. Optional `region` requires `location_consent=true`. The same request ID for this owner returns the original receipt on retry. Use a new ID for a new submission. |
| GET /api/complaints | `offset` defaults to 0 and `limit` defaults to 20, maximum 50. Returns `items` newest first and `more`. |
| GET /api/complaints/{receipt_id} | Private receipt, history and linked analysis ID. An inaccessible receipt returns HTTP 404 for eligible roles. |
| POST /api/complaints/{receipt_id}/triage | Inspector only. JSON fields `status`, `note` and `revision` (current history length). HTTP 409 for stale or closed receipts. |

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
