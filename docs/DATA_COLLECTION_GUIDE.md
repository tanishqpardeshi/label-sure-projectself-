## 26 Dec 2026 · Phase 6.1 collection review

PR #6 at ac97a3d passed run 51941895288. Follow-up changes reject repeat uploads before writing bytes, conflicting product or barcode splits and empty or unresolved evaluation records. Dashboard targets now count authorized, annotated, locally present panels and distinct group keys. Use a single worker on non-POSIX hosts. New panel paths are relative to the datasets directory. Preserve existing exports and verify older paths manually.

Local validator smoke test passed. Check the latest [PR checks](https://github.com/tanishqpardeshi/label-sure-projectself-/pull/6/checks) for full results. No training, release or approvals. Still 0/50 independent products and 0/45 approvals. The 1,117 ambiguous similarity pairs and image permissions remain open.

**Next prompt** — verify PR #6 checks and run a private collection pilot with five authorized products, three panels each. Assign groups before collection. Annotate test panels before freezing through manifest import. Verify exported files against local images and test split isolation. Keep final test images out of tuning. Record actual consent, counts and errors privately. Publish only aggregate results and commit IDs. Keep all legal drafts inactive.

# Real-World Data Collection & Annotation Guide (Phase 6.1)

## Purpose & Target

LabelSure requires **independently authorized real commercial product photographs** before claiming real-world OCR accuracy, calibrating confidence thresholds (`MIN_CALIBRATION_SAMPLES = 30`), or evaluating YOLO-OBB assisted crops:

- **Target**: `50` distinct commercial products (`~150` package panel photographs)
- **Current status**: **`0 / 50` real products (`0 / 150` images)** — `meets_initial_target: false`
- **Required coverage**: Food & beverages (`snacks`, `biscuits`, `dairy`, `beverages`, `grocery`), `cosmetics`, `household`, `imported`; `eng`, `hin`, `eng+hin`; curved packaging, glare/reflections, low light, small print, dot-matrix mfg/expiry stamps, and rupee symbol variations (`₹`, `Rs.`, `Rs`, `INR`).

## Maintainer-Only Collection API (`backend/dataset_api.py`)

All endpoints require an authenticated **`maintainer`** session (`401` unauthenticated, `403` for `manufacturer`, `inspector`, and `consumer`) and the CSRF header `X-LabelSure: 1` on mutating requests.

**Storage**: Private photos and `state.json` are stored strictly under `LABELSURE_DATA/datasets/collection/` (defaults to `.local/datasets/collection/`, mode `0700`) — **never inside Git** and **never served via public static routes**.

| Method & Endpoint | Purpose |
|---|---|
| `GET /api/dataset/dashboard` | Progress vs `50` products / `150` panels, counts by category, language, side, split, blur/glare flags, verified/complete counts |
| `POST /api/dataset/products` | Register product with auto-generated `REAL-XXXX` ID, category, barcode/GTIN, authorization flag, and split lock (`dev` / `calibration` / `test`) |
| `POST /api/dataset/products/{product_id}/images` | Upload PNG/JPEG panel (`Front`, `Back`, `Left`, `Right`, `Top`, `Bottom`, `Side`, `Other`); computes SHA-256, dHash, blur/glare/low-light indicators; optional `pre_annotate=true` runs OCR pre-annotation (**always `verified_by_human: false`**) |
| `PUT /api/dataset/records/{record_id}/annotation` | Save manual OCR transcripts, normalized fields, detection boxes, quality conditions, authorization, and human verification; returns completeness score. **Blocks mutations on frozen `test` records (`409`).** |
| `GET /api/dataset/export` | Export validated four-layer JSON manifest (metadata & annotations only — no raw image bytes) |
| `POST /api/dataset/import` | Validate and import a four-layer manifest via `backend.dataset.validate_ground_truth_record`; **rejects malformed (`422`) and frozen `test` overwrites (`409`)** |

## Split Isolation & Freeze Rules

1. Assign `product_id` **and** `barcode` (EAN/GTIN) to every SKU so all panels of one product share one `group_key`.
2. Run `backend/dataset.py::assign_product_splits` to keep related products and `dHash ≤ 6` near-duplicates inside the same split (`dev`, `calibration`, or `test`).
3. Mark final `test` records `frozen: true`. Never run tuning, threshold selection, or prompt/heuristic edits on frozen `test` photos.
4. Keep `authorized: false` for any photo without documented capture/use permission; benchmark loaders reject unauthorized records automatically.

## Four Independent Annotation Layers (`datasets/annotations/ocr_ground_truth.schema.json`)

1. `detection_boxes`: Geometry only (`obb_norm_8` or `xywh_norm_4`).
2. `ocr_transcripts`: Human-verified verbatim text printed on the pack (never copied from box names or unverified pre-annotations).
3. `normalized_fields`: Canonical value + unit (`{"value": "40.00", "unit": "INR", "present": true}`).
4. `expected_compliance`: Separate rule expectations (`DRAFT_SANDBOX_ONLY`, `SYNTHETIC_DEMO`, or `APPROVED_ACTIVE` — never inferred from OCR text).
