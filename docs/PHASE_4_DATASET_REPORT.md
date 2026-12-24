# Phase 4 Dataset Integration Report — `LabelSure_Synthetic_v1`

> **Classification:** **`SYNTHETIC`** (typeset generated labels, NOT real commercial photographs).
> **Do not infer real-world camera accuracy, legal compliance, or production readiness from this report.**
> - Legal approval (`docs/LEGAL_REVIEW.csv`): **`0/45` approved** (`R-01`–`R-13` inactive).
> - Real commercial photo corpus: **`0` photos supplied** (`UNVERIFIED`).

## 1. Dataset Validation

Extracted cleanly (gitignored) into `datasets/synthetic/LabelSure_Synthetic_v1/`:
- `manifest.csv`: `150` rows, `0` missing files, `0` SHA-256 mismatches, `0` unreadable images, `0` dimension mismatches (`1200×900` JPEGs).
- `products.csv`: `50` distinct synthetic SKUs (`snacks`: 10, `grocery`: 10, `biscuits`: 5, `dairy`: 5, `beverages`: 5, `cosmetics`: 5, `household`: 5, `imported`: 5).
- `splits`: `development`: **30**, `calibration`: **10**, `test`: **10** (`0` cross-split `product_id` overlap).
- `panels`: `Front`: 50, `Back`: 50, `Side`: 50.
- `languages`: `eng`: 85 panels, `eng+hin`: 65 panels.
- `qualities`: `clean`: 45, `tilt`: 15, `low_light`: 15, `glare`: 15, `curve`: 15, `blur`: 15, `small_print`: 15, `jpeg`: 15.
- `scenarios`: `standard`: 36, `missing_mrp`: 2, `reversed_dates`: 2, `conflicting_mrp`: 2, `missing_dates`: 2, `zero_quantity`: 2, `missing_quantity`: 2, `conflicting_quantity`: 2.

## 2. Scientific & Leak-Free Integration Protocol

- Runner: [`tests/e2e_synthetic_dataset.py`](../tests/e2e_synthetic_dataset.py) (reusing the `tests/e2e_phase3.py` FastAPI contract).
- Scorer: [`benchmarks/score_synthetic_v1.py`](../benchmarks/score_synthetic_v1.py) (invoking unmodified `score.py` offline).
- **Zero leakage:** Neither FastAPI nor OCR received `ground_truth.json`, `scenario`, expected values, product names, or quality labels. Each product's 3 panels were uploaded into **one** analysis using opaque filenames (`panel_1.jpg`, `panel_2.jpg`, `panel_3.jpg`) and `name="Package <ID>"`. `/api/sample` was **never** called.
- **Freeze discipline:**
  1. Diagnosed failures on `development` only (`tesseract_improved` v1: `146/170` → v2: `151/170`; `hybrid` v1: `146/170`, 1 FP → v2: `151/170`, 0 FP).
  2. Evaluated `calibration` threshold sweep (`0.50`–`0.95`), confirming `DEFAULT_THRESHOLD = 0.85` as the zero-false-pass operating point.
  3. Committed & froze code at **`3bd490320cfcebff34c77f7cfe608eb2cf5b8b82`**.
  4. Executed held-out `test` split ONCE across all engines + full 50-product live FastAPI Docker pipeline.

## 3. Live FastAPI Multi-Panel Accuracy (50 Products / 150 Images)

Exact bit-for-bit parity with direct host `tesseract_improved`:

| Split | Exact Fields | Accuracy | Unverified | False Pass | Absent OK | Conflict OK | Evidence Mapped | Mean ms/SKU | P95 ms/SKU |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `development` (30 SKUs) | 151/170 | **88.82%** | 31 (18.24%) | **0** | 6/6 | 4/4 | 151/151 | 5603.8 | 6790.3 |
| `calibration` (10 SKUs) | 55/59 | **93.22%** | 7 (11.86%) | **0** | 1/1 | 0/0 | 56/56 | 5449.8 | 6613.3 |
| **`test` held-out (10 SKUs)** | **51/59** | **86.44%** | **10 (16.95%)** | **0** | **1/1** | **0/0** | **52/52** | **5485.7** | **6509.4** |
| **All 50 SKUs** | **257/288** | **89.24%** | **48 (16.67%)** | **0** | **8/8** | **4/4** | **259/259** | ~5549 | — |

### Per-Field Exact Accuracy (Live FastAPI)

| Field | `development` | `calibration` | `test` (held-out) | Combined |
|---|---:|---:|---:|---:|
| `batch` | 30/30 (100.0%) | 10/10 (100.0%) | 9/10 (90.0%) | **49/50 (98.0%)** |
| `manufacture_date` | 26/28 (92.9%) | 10/10 (100.0%) | 9/10 (90.0%) | **45/48 (93.8%)** |
| `net_quantity` | 25/27 (92.6%) | 10/10 (100.0%) | 8/9 (88.9%) | **43/46 (93.5%)** |
| `use_by` | 25/28 (89.3%) | 9/10 (90.0%) | 9/10 (90.0%) | **43/48 (89.6%)** |
| `product_name` | 26/30 (86.7%) | 9/10 (90.0%) | 9/10 (90.0%) | **44/50 (88.0%)** |
| `mrp` | 19/27 (70.4%) | 7/9 (77.8%) | 7/10 (70.0%) | **33/46 (71.7%)** |

### Per-Category Exact Accuracy (Live FastAPI)

| Category | `development` | `calibration` | `test` (held-out) | Combined |
|---|---:|---:|---:|---:|
| `dairy` | 16/16 (100.0%) | 5/6 (83.3%) | 6/6 (100.0%) | **27/28 (96.4%)** |
| `biscuits` | 16/17 (94.1%) | 5/6 (83.3%) | 6/6 (100.0%) | **27/29 (93.1%)** |
| `cosmetics` | 16/17 (94.1%) | 5/5 (100.0%) | 5/6 (83.3%) | **26/28 (92.9%)** |
| `imported` | 15/16 (93.8%) | 6/6 (100.0%) | 5/6 (83.3%) | **26/28 (92.9%)** |
| `grocery` | 31/34 (91.2%) | 11/12 (91.7%) | 10/12 (83.3%) | **52/58 (89.7%)** |
| `snacks` | 30/35 (85.7%) | 11/12 (91.7%) | 11/12 (91.7%) | **52/59 (88.1%)** |
| `household` | 15/17 (88.2%) | 6/6 (100.0%) | 4/6 (66.7%) | **25/29 (86.2%)** |
| `beverages` | 12/18 (66.7%) | 6/6 (100.0%) | 5/5 (100.0%) | **23/29 (79.3%)** |

## 4. Deliverables Generated

- [OCR_RESULTS.json](OCR_RESULTS.json) — complete split/engine metrics, missing/absent/conflict handling, evidence coverage, latency percentiles, RSS.
- [OCR_RESULTS.csv](OCR_RESULTS.csv) — row-level per-product, per-field predictions across all 18 runs (`5,184` rows).
- [OCR_ERROR_ANALYSIS.md](OCR_ERROR_ANALYSIS.md) — root-cause diagnostics, fixes applied on `development`, and all remaining failures.
- [OCR_ENGINE_COMPARISON.md](OCR_ENGINE_COMPARISON.md) — side-by-side comparison of FastAPI, Tesseract baseline/improved, PaddleOCR `en`/`devanagari`, Hybrid, and calibration threshold sweep.
- `PHASE_4_DATASET_REPORT.md` (this report).

## 5. Remaining Limitations & Next Step

- **Synthetic only:** Typeset text, repeating brands/templates, no true 3D pouch curvature, foil reflections, dot-matrix expiry dates, or smartphone optics.
- **Latency trade-off:** Supplemental `--psm 3` raised per-SKU (3 panels) mean processing from `~2.2 s` → `~4.7–5.5 s` (`~1.6–1.8 s`/panel) in exchange for `+4.52 pp` accuracy with `0` false passes and `50 MB` RAM. Future optimization can trigger `--psm 3` selectively on panels missing expected declarations.
- **MRP currency symbol (`₹`)** accounts for 13/31 remaining misses across all 50 products (degraded `¥`/`=`/`रे` reads intentionally left unverified).
- **Next step:** Collect authorized **real commercial package photographs** (50+ products / ~150+ photos) and complete legal sign-off on `docs/LEGAL_REVIEW.csv` (`0/45` approved).
