# 17-Field Coverage Report — Open Food Facts / PackSense India Pilot

Generated **2026-12-26** from `49` Indian GS1 `890*` products (`149` downloaded images, `132` usable, `132` Tesseract `eng+hin` OCR pre-annotations).

> **Strict Evidence Separation Rule:** Open Food Facts community metadata (stored separately below) is **NEVER** counted as visible OCR evidence. Missing, unreadable, or unphotographed declarations are **NEVER** classified as statutory violations. Every OCR extraction remains `PENDING_HUMAN_VERIFICATION`.

## 1. Visual OCR Evidence Coverage (`49` Products)

| Field | `visible` | `missing` (panels present, no OCR hit) | `not_photographed` | `unreadable` | `not_applicable` |
|---|---:|---:|---:|---:|---:|
| **Nutrition information** | **34** (`69.4%`) | 11 | 4 | 0 | 0 |
| **Ingredients** | **26** (`53.1%`) | 17 | 6 | 0 | 0 |
| **Barcode** (`zxingcpp` decode) | **16** (`32.7%`) | 29 | 4 | 0 | 0 |
| **Batch / lot number** | **11** (`22.4%`) | 33 | 5 | 0 | 0 |
| **Net quantity** | **6** (`12.2%`) | 36 | 7 | 0 | 0 |
| **MRP** | **5** (`10.2%`) | 37 | 7 | 0 | 0 |
| **Manufacturing / packing date** | **5** (`10.2%`) | 37 | 7 | 0 | 0 |
| **FSSAI licence number** | **5** (`10.2%`) | 37 | 7 | 0 | 0 |
| **Expiry / use-by date** | **4** (`8.2%`) | 38 | 7 | 0 | 0 |
| **Best before** | **1** (`2.0%`) | 41 | 7 | 0 | 0 |
| **Manufacturer** | **1** (`2.0%`) | 41 | 7 | 0 | 0 |
| **Packer** | **1** (`2.0%`) | 41 | 7 | 0 | 0 |
| **Consumer care** (`consumer_contact`) | **1** (`2.0%`) | 41 | 7 | 0 | 0 |
| **Product name** (explicit label regex) | **0** (`0.0%`) | 49 | 0 | 0 | 0 |
| **Country of origin** | **0** (`0.0%`) | 42 | 7 | 0 | 0 |
| **Unit sale price** | **0** (`0.0%`) | 42 | 7 | 0 | 0 |
| **Importer** | **0** (`0.0%`) | 0 | 0 | 0 | 49 |

## 2. OFF Community Metadata Presence (Non-Evidence Reference Only)

| Field | Present in PackSense CSV | Counted as Visible Evidence? |
|---|---:|---|
| `product_name` | `49 / 49` | **No** |
| `net_quantity` (`quantity_amount`) | `49 / 49` | **No** |
| `barcode` (`code`) | `49 / 49` | **No** |

## 3. Image-Level OCR Hit Frequency (`132` Usable Images)

Raw extraction hits across all `132` pre-annotated images (before product-level aggregation):
- `ingredients`: `24`, `batch`: `15`, `allergens`: `9`, `net_quantity`: `7`, `mrp`: `7`, `packing_date`: `5`, `use_by`: `5`, `fssai`: `4`, `consumer_contact`: `3`, `nutrition_serving_size`: `1`, `best_before`: `1`, `manufacturer`: `1`, `manufacture_date`: `1`, `packer`: `1`.

## 4. Interpretation & Actionable Implications

1. **Crowd-sourced food databases favor nutrition & ingredients** (`69%` and `53%` visible), because Open Food Facts contributors specifically photograph those panels.
2. **Statutory Indian LMPC fields are sparse in OFF photos**: `MRP` (`10.2%`), `Net quantity` (`12.2%`), `Manufacturer` (`2.0%`), `Packer` (`2.0%`), `Consumer care` (`2.0%`), `Country of origin` (`0%`), `Unit sale price` (`0%`). Two factors combine here: (a) contributors frequently omit close-up price/stamp/address panels, and (b) noisy real-world backgrounds degrade Tesseract `eng+hin` recall relative to clean synthetic cards.
3. **Why `product_name` scored `0/49`**: `backend/vision_fields.py` looks for explicit `Product:`/`Name:` key-value labels (common in synthetic cards) rather than stylized display typography on real retail front panels.
4. **Why `importer` is `not_applicable` (`49/49`)**: Pilot candidates were filtered to GS1 `890*` (India-issued barcodes) without confirmed import provenance; domestic vs imported status still requires human verification for final evaluation.
5. **Next step for coverage**: Combine multi-panel verification on this public-web queue with targeted real-world back-panel / inkjet-stamp data (e.g. `ExpDate` CC-BY-4.0 for expiry dates, or selective Mendeley v2 OCR audit once archive budget permits) before running final OCR accuracy benchmarks.
