# Phase 6.3 — Evidence Quality, Visual Annotation, Dataset Expansion & OCR Performance Report

Executed **2026-12-26** on branch `feature/phase-6-3-evidence-quality-ocr` (branched from merged `main` @ `c69ef28` after PR #7 merge).

No YOLO training, statutory rule activation (`0/45` approved; `13/13` drafts inactive), raw image commits, or production OCR default changes were performed.

## 1. PR #7 Defects Corrected & Merged (`c69ef28`)

- **Fixed in `57c4d09` on PR #7** (CI `51979288834` & `51979282636` pass; merged into `main` at **`c69ef28`**):
  - **Explicit 4-state origin context** (`DOMESTIC_CONFIRMED`, `IMPORTED_CONFIRMED`, `UNKNOWN`, `CONFLICTING`) in [`benchmarks/open_acquisition.py`](../benchmarks/open_acquisition.py).
  - **Removed `890*` → domestic assumption**: `barcode_registration_info` records `gs1_member_org="GS1_INDIA"` and `is_country_of_origin_proof="false"`. All `49` pilot products moved to `origin_context="UNKNOWN"` and `importer="CONTEXT_REQUIRED"` (previously `not_applicable`).
  - **8 explicit evidence states**: `DETECTED`, `OCR_NOT_DETECTED`, `UNREADABLE`, `NOT_PHOTOGRAPHED`, `CONFIRMED_MISSING` (strictly requires human review + complete panel coverage), `NOT_APPLICABLE`, `CONTEXT_REQUIRED`, `CONFLICTING`.
  - **Recalculated coverage ([`FIELD_COVERAGE_REPORT.md`](FIELD_COVERAGE_REPORT.md))**: `CONFIRMED_MISSING=0` across all 17 fields; cross-panel conflicts surfaced explicitly (`batch: 4`, `mrp: 2`, `net_quantity: 1`, `manufacture_date: 1`, `expiry_date: 1`, `fssai_license: 1`, `ingredients: 1`, `consumer_care: 1`).

## 2. Field-Level Root-Cause Analysis (`132` Pilot Pre-Annotations)

| Field | Raw OCR Keyword Hits | Structured Hits | Primary Root Cause |
|---|---:|---:|---|
| `product_name` | `0` (`Product:`/`Name:`) | `0` | Display typography on retail front panels lacks explicit key-value prefixes |
| `unit_sale_price` | `8` (all false hits: `"Approx value per 100g"`, `"3 usp"`) | `0` | Absent in crowd-sourced OFF photos (no real USP declaration lines visible) |
| `country_of_origin` | `0` | `0` | Missing panel / unreadable small print |
| `mrp` | `7` (`4` rupee/Rs hits) | `7` | Crowd-sourced OFF photos rarely include close-up MRP/price stamps |
| `net_quantity` | `34` (mostly nutrition table grams) | `7` | Nutrition values (`Total Fat 0g`, `Sugars 5.10g`) inflate raw hits; true net-qty panel sparse |
| `fssai_license` | `9` (`5` 14-digit numbers) | `3` | Logo misread (`fssat`) split from `LIC. No. 100...` on next line |
| `manufacturer` | `8` | `1` | Labels use `Regd. Office:`, `Marketed By:`, or split columns |
| `consumer_care` | `11` | `2` | Curved/stylized fonts + spurious `@` OCR artifacts |
| Stray Devanagari | `122/132` | — | `eng+hin` Tesseract emits spurious Devanagari tokens on English-only real packs |

## 3. Maintainer-Only Visual Annotation Dashboard

- **Backend ([`backend/dataset_api.py`](../backend/dataset_api.py))**: Added `GET /api/dataset/records`, `GET /api/dataset/records/{record_id}/image` (strict directory containment, `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`), `PUT /api/dataset/review/{image_id}` (enforces `422` for `CONFIRMED_MISSING` without `complete_panel_coverage=true` + `VERIFIED_BY_HUMAN`, and **`409` for frozen `test` split**), and `GET /api/dataset/review/export` (metadata only). Persists privately to `storage.ROOT/datasets/collection/open_review.json` (`0600`).
- **Frontend ([`frontend/src/DatasetReview.tsx`](../frontend/src/DatasetReview.tsx), mounted as `#dataset` for `maintainer` only in [`main.tsx`](../frontend/src/main.tsx))**: Gallery/queue, progress bar, filters (search, split, status, field), zoom/rotate/bbox overlays, editable transcript, explicit origin context selector, 8-state per-field evidence selectors, `complete_panel_coverage` gate, frozen-test read-only lock, keyboard shortcuts (`←/→`/`j/k`, `r`, `+/-`), save & resume, and JSON export. See [ANNOTATION_REVIEW_GUIDE.md](ANNOTATION_REVIEW_GUIDE.md).

## 4. Targeted Dataset Expansion (`Wave 1`, Stopped Cleanly)

| Metric | Pilot (Phase 6.2) | Expansion Wave 1 (50→150) | Cumulative |
|---|---:|---:|---:|
| Candidate `890*` products checked | `50` | `100` | **`150`** |
| Products with images | `49` | `99` | **`148`** |
| Images downloaded | `149` (`~231 MiB`) | `319` (`426.89 MB`) | **`468` (`~658 MB`)** |
| Usable images (`assess_quality`) | `132` (`88.6%`) | `286` (`89.7%`) | **`418` (`89.3%`)** |
| Panel breakdown (`Back`/`Front`/`Side`/`Unknown`) | `60`/`46`/`5`/`38` | `123`/`90`/`26`/`80` | `183`/`136`/`31`/`118` |
| Download failures / storage cap hit | `0` / No | `0` / No | `0` / No |

Stopped cleanly at `150` products (`<1 GiB` budget) because OFF images under-sample statutory Indian LMPC back panels (MRP/USP/origin/manufacturer), limiting marginal statutory return without targeted back-panel filtering or human verification. **ExpDate** (`CC-BY-4.0`, Google Drive, `1,767` real date images) and **Mendeley Food Packaging OCR v2** (`CC-BY-4.0` w/ third-party caveat, `2.39 GiB` zip) remain audited and deferred (no blind multi-GB downloads).

## 5. OCR Performance Analysis ([`OCR_PERFORMANCE_PROFILE.md`](OCR_PERFORMANCE_PROFILE.md))

- Root cause on `8` non-frozen `dev`-split real photos: **`psm3_ran=8/8` (`100%`)**, **`rechecks_run=0`**.
- **5-way ablation (`dev` split)**:
  - `baseline_1600_psm3_enghi`: `7.56s` mean / `13.91s` p95 (`dev_flag=8/8`, `fields=2`)
  - `exp_1600_nopsm3_enghi`: `5.01s` mean / `9.31s` p95 (`-34%`, `dev_flag=8/8`, `fields=2`)
  - `exp_1200_nopsm3_enghi`: `4.10s` mean / `8.46s` p95 (`-46%`, `dev_flag=8/8`, `fields=2`)
  - `exp_1600_nopsm3_eng_only`: **`2.77s` mean / `4.25s` p95** (`-63%`, `dev_flag=0/8`, `fields=2`)
  - `exp_1200_nopsm3_eng_only`: **`2.12s` mean / `3.46s` p95** (`-72%`, `dev_flag=0/8`, `fields=2`)
- Added opt-in flags in [`backend/vision.py`](../backend/vision.py): `OCR_MAX_WORK_SIDE` (default `3000`), `OCR_MAX_RECHECKS` (default `0`=unlimited), `OCR_ENABLE_RESULT_CACHE` (default `0`=off). Production defaults **unchanged**.

## 6. Engine Disagreement Comparison (`dev` Split Only)

[`benchmarks/engine_disagreement.py`](../benchmarks/engine_disagreement.py) ran **Tesseract `eng+hin`** vs **PaddleOCR `2.10.0` PP-OCRv4 `en`** in isolated subprocesses on `8` non-frozen `dev`-split images (`paddle_error: null`):
- Mean latency (`max_side=1200`): Tesseract **`5,554.1 ms`** vs PaddleOCR **`10,382.4 ms`**.
- Review reasons: `engine_disagreement: 4/8`, `low_confidence: 8/8`, `missing_evidence: 4/8`.
- **Accuracy reported: `false`** (no human-verified ground truth; agreement is NOT truth).
- Qualitative finding: PaddleOCR reads stylized English cleaner than Tesseract `eng+hin`, **but collapses word spaces** (`NETWEIGHT`, `ServingSize-700`, `NGREDIENTS:NOODLES(88%)`), breaking space-delimited regex extractors.

## 7. Extended Synthetic Declaration Generator

- Added [`benchmarks/generate_declarations_v3.py`](../benchmarks/generate_declarations_v3.py) (zero backend imports, fictional brands, synthetic `10000000000XXX` FSSAI placeholders, `dataset_type="SYNTHETIC"`, `separate_from_real_evaluation=True`).
- Generated `20` SKUs / `40` panel images in gitignored `datasets/synthetic/LabelSure_Declarations_v3/` covering `₹`/`Rs.`/`Rs`/`INR`, decimal & two-line MRP, USP (incl. discrepancy), multipack quantities, MFG/EXP dates, batch, consumer care, bilingual Hindi/English, rotation, blur, glare, curved warp, missing, and conflicting cross-panel/origin declarations.

## 8. Verification Results (2026-12-26)

| Check | Result |
|---|---|
| `npm run check` / `npm run lint` / `npm run build` | **PASS** (`5.64s`, `DatasetReview` lazy chunk `12.72 kB`) |
| `ruff check backend tests benchmarks` | **PASS** |
| `python -m pytest -q` | **`270/270` PASS** (`2` existing `httpx2` warnings; `+4` in `test_phase6_3.py`) |
| `npm test` | **`24/24` PASS** (`33/33` real OCR samples, `0/8` guessed values, `15/15` fixtures) |
| `browser_suite.py` / `pilot_browser.py` / `review_browser.py` | **PASS** |
| `benchmark.py` | **`30/30` (`6×5`), `120/120` denials** (`upload p95=1.408s`, `processing p95=2.028s`, `report p95=0.244s`) |
| `confidentiality.py` | **`0` matches** (`264` tracked, `40` build, `1` PDF, `23` raster images) |
