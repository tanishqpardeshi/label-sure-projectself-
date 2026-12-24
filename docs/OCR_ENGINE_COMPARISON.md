# OCR Engine Comparison — `LabelSure_Synthetic_v1` (`SYNTHETIC`)

> **All metrics below are from the `SYNTHETIC` 50-product / 150-image dataset (`LabelSure_Synthetic_v1`).**
> Frozen commit: `3bd490320cfcebff34c77f7cfe608eb2cf5b8b82`. Confidence threshold: `0.85`.
> Machine-readable outputs: [OCR_RESULTS.json](OCR_RESULTS.json) and [OCR_RESULTS.csv](OCR_RESULTS.csv).

## Split-by-Split Comparison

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
