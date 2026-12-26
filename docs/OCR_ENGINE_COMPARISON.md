# OCR Engine Comparison — Phase 4.5 (`61267ce`) & Phase 4 Archive (`3bd4903`)

> **All metrics below are `SYNTHETIC` ONLY (`0` real commercial packaging photographs).**
> Canonical single-source outputs: [`OCR_RESULTS.json`](OCR_RESULTS.json) and [`OCR_RESULTS.csv`](OCR_RESULTS.csv) (`16` runs, `1,852` rows, verified `0` discrepancies).
> See [`BENCHMARK_RECONCILIATION.md`](BENCHMARK_RECONCILIATION.md) for the Phase 4 `257/288` vs `258/288` root cause.

## Phase 4.5 — Independent Frozen Validation: `LabelSure_Challenge_v2b` (`test`, 30 SKUs / 175 fields)

*Valid-glyph fonts (`DejaVuSerif`, `FreeSans`, `FreeSerif`, `NotoSans`), disjoint brands/layouts/prices, glare/rotation/low-contrast/Hindi/multipack/offers/missing/conflicts.*

| Engine / Pipeline | Raw OCR | Normalized Exact | MRP Exact | Correct & Verified | Correct & Unverified | False Pass | Incorrect Unv. | Missing | Auto Accept Cov. | Mean ms | Peak RSS MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `tesseract_baseline` | 162/175 | 162/175 (92.57%) | 19/27 (70.37%) | 153 | 9 | **0** | 2 | 11 | 87.43% | 1530.1 | 44.1 |
| **`fastapi` (`tesseract_improved` default)** | 160/175 | **168/175 (96.00%)** | **25/27 (92.59%)** | 152 | 16 | **0** | 2 | 5 | 86.86% | **2877.4** | **46.1** |
| `hybrid` (`paddle_en` rec-only) | 160/175 | 167/175 (95.43%) | **25/27 (92.59%)** | **156** | 11 | **0** | 2 | 6 | **89.14%** | **2392.1** | 928.0 |

*(Negative control `LabelSure_Challenge_v2` with `Liberation*` fonts lacking `₹`: `fastapi` scored `160/175 = 91.43%`, `mrp=16/27`, **11/11 missing-glyph tofu boxes rejected with `0` false passes**.)*

## Phase 4.5 — `LabelSure_Synthetic_v1` Re-Evaluation (Previously Examined, 50 SKUs / 288 fields)

| Run | Split | Raw OCR | Normalized Exact | MRP Exact | Correct & Verified | Correct & Unverified | False Pass | Incorrect Unv. | Missing | Auto Accept Cov. | Legacy `score.py` | Mean ms | Peak RSS MB |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `p4_fastapi_baseline` (`3bd4903`) | `dev` | 150/170 | 152/170 (89.41%) | 19/27 (70.37%) | 139 | 13 | 0 | 0 | 18 | 81.76% | 151/170 | 5603.8 | 46.8 |
| `p45_fastapi` (`61267ce`) | `dev` | 150/170 | **158/170 (92.94%)** | **25/27 (92.59%)** | 139 | 19 | **0** | **0** | 12 | 81.76% | 157/170 | **4194.4** | 47.0 |
| `p45_hybrid_rec_only` (`61267ce`) | `dev` | 150/170 | **158/170 (92.94%)** | **25/27 (92.59%)** | **144** | 14 | **0** | 1 | 11 | **84.71%** | 158/170 | **3384.2** | 751.6 |
| `p4_fastapi_baseline` (`3bd4903`) | `cal` | 54/59 | 55/59 (93.22%) | 7/9 (77.78%) | 52 | 3 | 0 | 1 | 3 | 88.14% | 55/59 | 5449.8 | 35.0 |
| `p45_fastapi` (`61267ce`) | `cal` | 54/59 | **56/59 (94.92%)** | **8/9 (88.89%)** | 52 | 4 | **0** | **0** | 3 | 88.14% | 56/59 | **3823.9** | 34.9 |
| `p45_hybrid_rec_only` (`61267ce`) | `cal` | 54/59 | **56/59 (94.92%)** | **8/9 (88.89%)** | **53** | 3 | **0** | **0** | 3 | **89.83%** | 56/59 | **3249.5** | 521.2 |
| `p4_fastapi_baseline` (`3bd4903`) | `test` | 51/59 | 53/59 (89.83%) | 7/10 (70.00%) | 49 | 4 | 0 | 0 | 6 | 83.05% | 51/59 | 5485.7 | 34.8 |
| `p45_fastapi` (`61267ce`) | `test` | 51/59 | **55/59 (93.22%)** | **9/10 (90.00%)** | 50 | 5 | **0** | **0** | 4 | 84.75% | 54/59 | **4107.2** | 35.0 |
| `p45_hybrid_rec_only` (`61267ce`) | `test` | 51/59 | **55/59 (93.22%)** | **9/10 (90.00%)** | **51** | 4 | **0** | **0** | 4 | **86.44%** | 54/59 | **3609.0** | 713.1 |

**Combined `LabelSure_Synthetic_v1` (`50` SKUs, `288` fields):** `p45_fastapi` **`269/288 (93.40%)`**, **`mrp=42/46 (91.30%)`**, **`fp=0`**, **`iu=0`**, `legacy=267/288`; `p45_hybrid_rec_only` **`269/288 (93.40%)`**, `cv=248` (`86.11%` auto-accept coverage), `fp=0`, `peak_rss=521–752 MB` (down **~82%** from Phase 4's `4.1–5.2 GiB`).

### Phase 4.5 Engine Decision

- **Keep `OCR_ENGINE=tesseract` (`tesseract_improved`) default**: best/tied accuracy, `0` FP, `0` `iu` on `Synthetic v1`, **16–20× lower RAM (`46–47 MB` vs `752–928 MB`)**, zero ML image bloat.
- **Keep `OCR_ENGINE=hybrid` (`paddle_en` rec-only) opt-in**: `+2.3–2.4 pp` acceptance coverage with `0` FP and `~0.5–0.9 GiB` peak RSS.
- **Reject standalone `paddle_dev`** for mixed-script Indian labels (`42.71%`, `80` FP; `devanagari_dict.txt` lacks `₹` and mixes `0`/`O`/`०`).

---

## Phase 4 Archive — `LabelSure_Synthetic_v1` (`3bd4903`, legacy `score.py` totals)

> Legacy archive preserved for historical audit (see reconciliation above).

### `development` Split (30 products, 170 expected fields, 6 absent, 4 conflict)

| Engine / Pipeline | Exact Fields | Accuracy | Unverified | False Pass | Absent OK | Conflict OK | Evidence Mapped | Mean ms/SKU | P95 ms/SKU | Peak RSS MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `fastapi` (live Docker) | **151/170** | **88.82%** | 31 (18.24%) | **0** | 6/6 | 4/4 | 151/151 | 5603.8 | 6790.3 | 46.8 (client) |
| `tesseract_baseline` | 145/170 | 85.29% | 33 (19.41%) | 0 | 6/6 | 4/4 | 143/143 | 2212.0 | 2671.7 | 34.9 |
| **`tesseract_improved`** | **151/170** | **88.82%** | 31 (18.24%) | **0** | 6/6 | 4/4 | 151/151 | 4681.3 | 5773.8 | **54.1** |
| `paddle_en` (PP-OCRv4 `en`) | 149/170 | 87.65% | 16 (9.41%) | 6 | 6/6 | 4/4 | 163/163 | 5889.6 | 14689.1 | 5151.8 |
| `paddle_dev` (PP-OCRv4 `dev`) | 73/170 | 42.94% | 53 (31.18%) | 46 | 6/6 | 4/4 | 125/125 | 5538.7 | 11100.7 | 5004.6 |
| **`hybrid`** | **151/170** | **88.82%** | **27 (15.88%)** | **0** | 6/6 | 4/4 | 151/151 | 5021.8 | 6922.1 | 1530.7 |

### `calibration` Split (10 products, 59 expected fields, 1 absent, 0 conflict)

| Engine / Pipeline | Exact Fields | Accuracy | Unverified | False Pass | Absent OK | Evidence Mapped | Mean ms/SKU | P95 ms/SKU | Peak RSS MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `fastapi` (live Docker) | **55/59** | **93.22%** | 7 (11.86%) | **0** | 1/1 | 56/56 | 5449.8 | 6613.3 | 35.0 (client) |
| `tesseract_baseline` | 52/59 | 88.14% | 10 (16.95%) | 0 | 1/1 | 52/52 | 2222.5 | 2713.5 | 34.6 |
| **`tesseract_improved`** | **55/59** | **93.22%** | 7 (11.86%) | **0** | 1/1 | 56/56 | 4571.1 | 5294.1 | **53.2** |
| `paddle_en` (PP-OCRv4 `en`) | 52/59 | 88.14% | 6 (10.17%) | 2 | 1/1 | 56/56 | 7229.5 | 14852.9 | 4082.5 |
| `paddle_dev` (PP-OCRv4 `dev`) | 24/59 | 40.68% | 18 (30.51%) | 18 | 1/1 | 43/43 | 6958.3 | 11675.7 | 4032.5 |
| **`hybrid`** | **55/59** | **93.22%** | **6 (10.17%)** | **0** | 1/1 | 56/56 | 4936.3 | 9006.4 | 756.6 |

### Held-Out `test` Split — Frozen One-Shot Evaluation (10 products, 59 expected fields, 1 absent, 0 conflict)

| Engine / Pipeline | Exact Fields | Accuracy | Unverified | False Pass | Absent OK | Evidence Mapped | Mean ms/SKU | P95 ms/SKU | Peak RSS MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `fastapi` (live Docker) | **51/59** | **86.44%** | 10 (16.95%) | **0** | 1/1 | 52/52 | 5485.7 | 6509.4 | 34.8 (client) |
| `tesseract_baseline` | 47/59 | 79.66% | 14 (23.73%) | 0 | 1/1 | 47/47 | 2088.5 | 2577.3 | 35.9 |
| **`tesseract_improved`** | **51/59** | **86.44%** | 10 (16.95%) | **0** | 1/1 | 52/52 | 4914.8 | 5832.7 | **49.7** |
| `paddle_en` (PP-OCRv4 `en`) | 53/59 | 89.83% | 5 (8.47%) | 1 | 1/1 | 57/57 | 7271.2 | 12836.7 | 4400.7 |
| `paddle_dev` (PP-OCRv4 `dev`) | 26/59 | 44.07% | 18 (30.51%) | 16 | 1/1 | 44/44 | 6602.9 | 12397.5 | 4314.8 |
| `hybrid` | 50/59 | 84.75% | 10 (16.95%) | **0** | 1/1 | 51/51 | 5439.0 | 9893.3 | 1348.9 |

## Combined Summary Across All 50 Products (288 expected fields)

| Engine | Exact Fields | Accuracy | Total False Passes | Total Unverified | Peak RSS Range |
|---|---:|---:|---:|---:|---|
| **`tesseract_improved` / Live FastAPI** | **257/288** | **89.24%** | **0** | 48 (16.67%) | **49.7–54.1 MB** |
| `hybrid` (opt-in crop fallback) | 256/288 | 88.89% | **0** | **43 (14.93%)** | 756.6–1530.7 MB |
| `paddle_en` (standalone) | 254/288 | 88.19% | 9 | 27 (9.38%) | 4082.5–5151.8 MB |
| `tesseract_baseline` (Phase 3 legacy) | 244/288 | 84.72% | **0** | 57 (19.79%) | 34.6–35.9 MB |
| `paddle_dev` (standalone) | 123/288 | 42.71% | 80 | 89 (30.90%) | 4032.5–5004.6 MB |

## Calibration Threshold Sweep (`calibration` split, 10 products / 59 fields)

| Threshold | `tesseract_improved` FP / Unverified | `hybrid` FP / Unverified | `paddle_en` FP / Unverified | `paddle_dev` FP / Unverified |
|---:|---:|---:|---:|---:|
| `0.50` | 1 / 4 (6.78%) | 1 / 4 (6.78%) | 2 / 6 (10.17%) | 18 / 18 (30.51%) |
| `0.70` | 1 / 5 (8.47%) | 1 / 5 (8.47%) | 2 / 6 (10.17%) | 18 / 18 (30.51%) |
| `0.80` | 1 / 5 (8.47%) | 1 / 5 (8.47%) | 2 / 6 (10.17%) | 18 / 18 (30.51%) |
| **`0.85` (kept)** | **0 / 7 (11.86%)** | **0 / 6 (10.17%)** | 2 / 6 (10.17%) | 18 / 18 (30.51%) |
| `0.90` | 0 / 15 (25.42%) | 0 / 13 (22.03%) | 2 / 6 (10.17%) | 18 / 18 (30.51%) |
| `0.95` | 0 / 28 (47.46%) | 0 / 27 (45.76%) | 2 / 8 (13.56%) | 12 / 25 (42.37%) |

## Engineering Recommendation

1. **Keep `OCR_ENGINE=tesseract` (`tesseract_improved`) as default:** highest combined accuracy (`257/288 = 89.24%`), **0 false passes**, exact parity between Docker Tesseract 5.3.0 and host 5.3.4, and **49.7–54.1 MB** peak RSS (~80× smaller than standalone PaddleOCR `en`).
2. **Keep `OCR_ENGINE=hybrid` opt-in:** slightly lower unverified rate (`14.93%` vs `16.67%`), **0 false passes**, crop-only RSS `0.76–1.53 GiB`, ~`+0.35–0.52 s` per 3-panel SKU over `tesseract_improved` — useful for dedicated ML workers after real-world validation.
3. **Do NOT use standalone `paddle_en` or `paddle_dev` for Indian bilingual packaging:** `paddle_en` misses `₹` and Devanagari (`9` false passes, `4.1–5.2 GiB` RSS); `paddle_dev` misreads Latin digits/letters (`80` false passes, `42.71%` accuracy).
