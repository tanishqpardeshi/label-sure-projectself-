# OCR Benchmark Results (Phase 4.5 & Phase 4)

> **Phase 4.5 Update (`61267ce`, Dec 25, 2026):** See [`PHASE_4_5_REPORT.md`](PHASE_4_5_REPORT.md), [`BENCHMARK_RECONCILIATION.md`](BENCHMARK_RECONCILIATION.md), [`OCR_ENGINE_COMPARISON.md`](OCR_ENGINE_COMPARISON.md), [`MRP_EXTRACTION.md`](MRP_EXTRACTION.md), and [`OCR_OPTIMIZATION.md`](OCR_OPTIMIZATION.md).
> - **Independent `LabelSure_Challenge_v2b` (`test`, 30 SKUs, valid-glyph fonts, `SYNTHETIC`):** Live FastAPI **`168/175 (96.00%)`**, **`mrp=25/27 (92.59%)`**, **`fp=0`**, **`mean=2.88 s`**, `rss=46.1 MB` (vs baseline `162/175 = 92.57%`, `mrp=19/27`).
> - **`LabelSure_Synthetic_v1` (`50` SKUs, previously examined, `SYNTHETIC`):** Live FastAPI **`269/288 (93.40%)`**, **`mrp=42/46 (91.30%)`**, **`fp=0`**, **`iu=0`**, `legacy=267/288` (up from canonical `260/288`, `mrp=33/46`, `legacy=257/288`).
> - **`hybrid` rec-only (`det=False, cls=False`):** `269/288` (`Synthetic v1`), `167/175` (`Challenge v2b`), `fp=0`, peak RSS **`521–928 MB`** (down ~82% from `4.1–5.2 GiB`).
> - **Real commercial photos:** `0` evaluated (**UNVERIFIED**).

---

Measured on Linux x86_64 (`4 vCPU`, `15 GiB RAM`, CPU-only) using
[`benchmarks/ocr_benchmark.py`](../benchmarks/ocr_benchmark.py).
**All evaluated datasets are synthetic (`real_world_count = 0`). Real commercial package
photo accuracy remains UNVERIFIED.**

## Environment & Versions

- Tesseract: `5.3.4` (`tessdata_fast 4.1.0`, `eng+hin`, `OMP_THREAD_LIMIT=1`)
- PaddleOCR: `2.10.0`, PaddlePaddle `2.6.2`, `numpy=1.26.4`, `cv2=4.11.0`, `protobuf=7.37.1`, `setuptools<82`
- PP-OCRv4 models: `ch_PP-OCRv4_det_infer`, `en_PP-OCRv4_rec_infer`, `devanagari_PP-OCRv4_rec_infer`, `ch_ppocr_mobile_v2.0_cls_infer` (`PADDLE_CPU_THREADS=2`)
- Confidence threshold: `0.85` (unchanged)

## Existing `samples/` Synthetic Corpus (8 non-blank images, 33 fields)

*(Phase 3 baseline ran 5 unseen generated synthetic labels at 21/23 = 91.3%, mean 1.25 s; this table preserves the exact `samples/ground_truth.json` baseline including `crackers.jpg`.)*

| Engine | Products Exact | Fields Exact | Accuracy | CER | WER | Precision | Recall | F1 | False Pass | Unverified | Mean ms | Median ms | P95 ms | Peak RSS MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `tesseract_baseline` (raw PSM 6) | 7/8 | 32/33 | 97.0% | 0.0303 | 0.0303 | 1.0000 | 0.9697 | 0.9846 | 0 | 2 (6.1%) | 502.6 | 491.6 | 810.5 | 33.5 |
| **`tesseract_improved` (Phase 4)** | **8/8** | **33/33** | **100.0%** | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **1.0000** | **0** | **1 (3.0%)** | **591.4** | **493.8** | **1066.8** | **45.3** |
| `paddle` (`en` PP-OCRv4) | 3/8 | 25/33 | 75.8% | 0.1863 | 0.2045 | 0.9259 | 0.8065 | 0.8621 | 2 | 6 (18.2%) | 4118.4 | 1191.4 | 18781.3 | 2801.9 |
| `paddle` (`devanagari` PP-OCRv4) | 2/8 | 14/33 | 42.4% | 0.3970 | 0.5758 | 0.6667 | 0.5385 | 0.5957 | 7 | 12 (36.4%) | 3778.2 | 1008.1 | 19403.5 | 2756.7 |
| **`hybrid` (`tesseract` + selective `paddle`)** | **8/8** | **33/33** | **100.0%** | **0.0000** | **0.0000** | **1.0000** | **1.0000** | **1.0000** | **0** | **1 (3.0%)** | **890.7** | **674.1** | **2628.7** | **2758.4** |

Key gain: `crackers.jpg` `net_quantity` recovered from `250 6` → **`250 g`** (`0.929` via `tesseract_crop_psm7_eng`), zero blind character replacement.

## Phase 4 Synthetic Regression Suite (18 images, 56 fields)

Generated in `.local/benchmarks/synthetic_phase4/` covering `250 g`, `500 mL`, `1 kg`, `₹50`, `Rs. 50`, `₹100.00`, `O0I1B8`, Devanagari numerals, multipack (`4 x 50 g`), promotional extras (`200 g + 50 g extra`), ambiguous dates (`03/05/2026`), multiple prices, decimal comma (`100,00`), explicit identity/nutrition labels, skew (`5°`), blur, low light, and localized glare.

| Engine | Products Exact | Fields Exact | Accuracy | CER | WER | Precision | Recall | F1 | False Pass | Unverified | Mean ms | Median ms | P95 ms | Peak RSS MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `tesseract_baseline` | 9/18 | 44/56 | 78.6% | 0.1875 | 0.2019 | 0.9302 | 0.8163 | 0.8696 | 2 | 15 (26.8%) | 299.0 | 301.5 | 358.8 | 45.3 |
| **`tesseract_improved`** | **12/18** | **47/56** | **83.9%** | **0.1234** | **0.1442** | **0.9348** | **0.8776** | **0.9053** | **1** | **15 (26.8%)** | **511.8** | **503.2** | **712.3** | **45.3** |
| `paddle` (`en` PP-OCRv4) | 11/18 | 46/56 | 82.1% | 0.1242 | 0.1635 | 0.9130 | 0.8750 | 0.8936 | 2 | 12 (21.4%) | 687.5 | 665.5 | 828.5 | 2811.5 |
| `paddle` (`devanagari` PP-OCRv4) | 4/18 | 31/56 | 55.4% | 0.4183 | 0.4615 | 0.8710 | 0.5625 | 0.6835 | 4 | 25 (44.6%) | 753.1 | 656.9 | 1099.2 | 2771.3 |
| **`hybrid` (`tesseract` + selective `paddle`)** | **13/18** | **48/56** | **85.7%** | **0.1042** | **0.1250** | **0.9362** | **0.8980** | **0.9167** | **1** | **13 (23.2%)** | **546.6** | **559.5** | **818.5** | **2779.0** |

### Breakdown by Language (`phase4_regression_synthetic`)

| Engine | `eng` (53 fields) | `eng+hin` (3 fields) |
|---|---|---|
| `tesseract_baseline` | 42/53 (79.2%) | 2/3 (66.7%) |
| `tesseract_improved` | 45/53 (84.9%) | 2/3 (66.7%) |
| `paddle` (`en`) | 46/53 (86.8%) | 0/3 (0.0%) |
| `paddle` (`devanagari`) | 31/53 (58.5%) | 0/3 (0.0%) |
| `hybrid` | 46/53 (86.8%) | 2/3 (66.7%) |

### Breakdown by Quality (`phase4_regression_synthetic`)

| Engine | `clean` (44) | `blurry` (3) | `low_light` (3) | `skewed` (3) | `glare` (3) |
|---|---:|---:|---:|---:|---:|
| `tesseract_baseline` | 36/44 (81.8%) | 3/3 (100%) | 3/3 (100%) | 2/3 (66.7%) | 0/3 (0%) |
| `tesseract_improved` | 39/44 (88.6%) | 3/3 (100%) | 3/3 (100%) | 2/3 (66.7%) | 0/3 (0%) |
| `paddle` (`en`) | 36/44 (81.8%) | 2/3 (66.7%) | 2/3 (66.7%) | 3/3 (100%) | 3/3 (100%) |
| `paddle` (`devanagari`) | 24/44 (54.5%) | 0/3 (0%) | 1/3 (33.3%) | 3/3 (100%) | 3/3 (100%) |
| `hybrid` | 39/44 (88.6%) | 3/3 (100%) | 3/3 (100%) | 3/3 (100%) | 0/3 (0%) |

### Real Commercial Product Photographs

- **Evaluated count:** `0` (`UNVERIFIED`).
- **Target:** `50` distinct products (`~150` package-side photos) per [DATASET_GUIDE.md](DATASET_GUIDE.md).

## Engine Recommendation

Keep **`OCR_ENGINE=tesseract` (`tesseract_improved`)** as the default slim runtime engine:
it delivers `33/33` on `samples/`, `+5.3 pp` over baseline on the Phase 4 synthetic regression suite,
`45.3 MB` peak RSS, and zero extra model downloads. Keep **`OCR_ENGINE=hybrid`** opt-in when
dedicated RAM (`>= 4 GiB` per worker) is available for PaddlePaddle (`2.7+ GiB` RSS).

## Reproduce

```bash
.venv/bin/python benchmarks/ocr_benchmark.py --engines tesseract_baseline,tesseract_improved --out .local/benchmarks/tess
PADDLE_MODEL_DIR=.local/models/paddle OCR_LANGUAGES=eng+hin PADDLE_CPU_THREADS=2 .venv-paddle/bin/python benchmarks/ocr_benchmark.py --engines paddle,hybrid --out .local/benchmarks/paddle
PADDLE_MODEL_DIR=.local/models/paddle OCR_LANGUAGES=eng OCR_PADDLE_LANG=en PADDLE_CPU_THREADS=2 .venv-paddle/bin/python benchmarks/ocr_benchmark.py --engines paddle --out .local/benchmarks/paddle_en
```
