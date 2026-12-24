# OCR Confidence & Calibration Policy (Phase 4)

## Principles

1. **Default threshold stays `0.85`.** `backend/calibration.py::DEFAULT_THRESHOLD = 0.85` matches `backend/engine.py`'s rule-pack threshold and was **not** lowered or tuned to inflate benchmark scores.
2. **OCR confidence ≠ legal compliance.** High OCR confidence only indicates character recognition certainty; regulatory applicability and legal review remain separate (`docs/LEGAL_REVIEW.csv`: `0/45` approved).
3. **No blind cross-engine max-confidence selection.** Different OCR engines produce uncalibrated confidence scales (e.g., PaddleOCR `en` reported `0.942` on `"MRP: F 40.00"` where `₹` was misread as `F`). Engine reconciliation compares parsed values and numeric anchors instead.
4. **Honest sample-size guard.** `evaluate_predictions()` enforces `MIN_CALIBRATION_SAMPLES = 30` and returns `calibrated: false, ece: null` when fewer labelled samples exist.

## Calibration Status

- **Current status:** `INFRASTRUCTURE_READY / UNCALIBRATED`
- **Reason:** No real commercial product ground-truth corpus has been supplied yet (`0` real product photographs). Synthetic label fixtures cannot establish real-world confidence calibration.

## Implemented API (`backend/calibration.py`)

- `FieldThresholdPolicy(default=0.85, overrides={...})` — per-field threshold configuration validated to `[0.0, 1.0]`.
- `score_field_reliability(extracted, policy=..., quality=..., cross_image_agree=..., cross_engine_agree=...)` — emits transparent `uncertainty_reasons` (`ocr_confidence_unavailable`, `ocr_confidence_below_<t>`, `parser_or_conflict_issue`, `low_image_quality`, `cross_image_disagreement`, `cross_engine_disagreement`).
- `character_error_rate(ref, hyp)` / `word_error_rate(ref, hyp)` — Levenshtein CER/WER.
- `evaluate_predictions(records, bins=10)` — exact match, precision, recall, F1, false-pass rate, false-fail rate, unverified rate, coverage, and ECE (gated by `n >= 30`).

## Recommended Next Calibration Workflow

1. Collect and double-verify at least 50 real commercial products (~150 package-side photos) per [DATASET_GUIDE.md](DATASET_GUIDE.md).
2. Run `assign_product_splits(..., dev=0.5, calibration=0.2, test=0.3)` grouped by `product_id` and near-duplicate dHash clusters.
3. Fit per-field thresholds on `calibration` only — never on held-out `test`.
4. Report reliability diagrams, ECE, false-pass rate, and unverified rate on held-out `test` split.
