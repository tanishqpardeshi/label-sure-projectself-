# Screening and evidence export

`backend/engine.py` defines the data model for a **synthetic** rule library. Version, reviewer, publication date and state belong to the parent version record. The selected pack is copied into the saved snapshot. A rule ID plus its parent version identifies the exact definition. No reviewed legal sources were supplied. The schema rejects any mode except `demo`. A separate reviewed schema, source verification, exception handling, approval policy and independent test suite require legal review before that mode can be enabled.

## Decision flow

1. Validate the pack with Pydantic. IDs, operators, required inputs, fixture names, severity and synthetic references must match the registry. Free text is displayed literally. The draft may change scope, thresholds, labels, rationale and suggestions. Every operator has expected outcomes for a match, contradiction, missing input, absent evidence and unknown confidence. These fixtures test operator behavior independently of the effective date.
2. Select rules using exact case-insensitive category, jurisdiction and origin matches, inclusive ISO calendar dates and an optional exact exception. A wildcard accepts any value. A known mismatch excludes a rule. Missing required context creates an unresolved check. An empty recorded exception means none declared.
3. Require one usable candidate per input with valid region references. The weakest required OCR field score determines check confidence. A missing score stays unavailable. A threshold is inclusive and compares the original unrounded score. Non-finite and out-of-range scores halt processing. An explicitly accepted reviewer input in a new revision retains its image link and has no OCR score. Any remaining OCR inputs still face the same threshold.
4. Test decimal values for positive quantity in a recognised unit and positive MRP in INR. Compare unambiguous full calendar dates for manufacture and use-by. An isolated operator error records a technical reference without OCR content. Unverified findings require review. Blocking contradictions take precedence over uncertainty, then advisory warnings and passes. The review flag remains independent. Zero selected rules cannot yield a pass.

## Reports

`backend/pdf.py` uses the saved snapshot and a server-provided private image reader. It groups linked regions by image, crops the displayed orientation with a small margin and assigns local evidence labels. The report contains a disclaimer and watermark on every page. PDF generation leaves the original data untouched on failure. Export JSON for exact machine-readable values, including Hindi text. Some PDF text extractors return shaped ligatures as private glyph codes.

Install Debian `fonts-noto-core` or point `NOTO_FONT_DIR` at the directory containing NotoSans-Regular.ttf, NotoSans-Bold.ttf and NotoSansDevanagari-Regular.ttf. ReportLab and HarfBuzz versions are pinned. Run `python -m pytest -q tests/test_engine.py` for deterministic fixture, uncertainty, selection, trace, PDF content, retry and pagination checks. Run the independent vision tests for OCR. No real-world accuracy estimate follows from operator fixtures.
