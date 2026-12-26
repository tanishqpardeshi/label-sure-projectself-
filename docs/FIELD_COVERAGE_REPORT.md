# 17-Field Evidence Coverage Report — Open Food Facts / PackSense India Pilot

Recalculated **2026-12-26** with **8 explicit evidence states** and **4 explicit origin contexts** on `49` Indian GS1 `890*` products (`149` downloaded images, `132` usable, `132` Tesseract `eng+hin` OCR pre-annotations).

> **Strict Evidence & Origin Safeguards:**
> - A GS1 `890*` barcode prefix indicates **GS1 India membership only** (`is_country_of_origin_proof: "false"`) and is **NEVER** treated as proof of domestic manufacture.
> - `OCR_NOT_DETECTED` is **NOT** a confirmed missing declaration. `CONFIRMED_MISSING` (`0` across all fields) requires explicit human verification with complete relevant panel coverage.
> - Open Food Facts community metadata is stored separately and **NEVER** counted as visual OCR evidence.
> - Every OCR extraction remains `PENDING_HUMAN_VERIFICATION`.

## 1. Origin Context Summary (`49` Products)

| Origin Context | Count | Notes |
|---|---:|---|
| `UNKNOWN` | **49** | No human-verified origin determination (`barcode_registration.prefix = "890"` kept strictly separate) |
| `DOMESTIC_CONFIRMED` | `0` | Requires explicit human verification |
| `IMPORTED_CONFIRMED` | `0` | Requires explicit human verification |
| `CONFLICTING` | `0` | Triggered when both domestic and imported cues appear |

## 2. Visual OCR Evidence Matrix (`49` Products)

| Field | `DETECTED` | `CONFLICTING` | `OCR_NOT_DETECTED` | `NOT_PHOTOGRAPHED` | `UNREADABLE` | `CONFIRMED_MISSING` | `CONTEXT_REQUIRED` | `NOT_APPLICABLE` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **Nutrition information** | **34** | 0 | 11 | 4 | 0 | 0 | 0 | 0 |
| **Ingredients** | **25** | 1 | 17 | 6 | 0 | 0 | 0 | 0 |
| **Barcode** (`zxingcpp`) | **16** | 0 | 29 | 4 | 0 | 0 | 0 | 0 |
| **Batch / lot number** | **7** | **4** | 33 | 5 | 0 | 0 | 0 | 0 |
| **Net quantity** | **5** | 1 | 36 | 7 | 0 | 0 | 0 | 0 |
| **Manufacture / packing date** | **4** | 1 | 37 | 7 | 0 | 0 | 0 | 0 |
| **FSSAI licence number** | **4** | 1 | 37 | 7 | 0 | 0 | 0 | 0 |
| **MRP** | **3** | **2** | 37 | 7 | 0 | 0 | 0 | 0 |
| **Expiry / use-by date** | **3** | 1 | 38 | 7 | 0 | 0 | 0 | 0 |
| **Best before** | **1** | 0 | 41 | 7 | 0 | 0 | 0 | 0 |
| **Manufacturer** | **1** | 0 | 41 | 7 | 0 | 0 | 0 | 0 |
| **Packer** | **1** | 0 | 41 | 7 | 0 | 0 | 0 | 0 |
| **Consumer care** | `0` | **1** | 41 | 7 | 0 | 0 | 0 | 0 |
| **Product name** (explicit label regex) | `0` | 0 | 49 | 0 | 0 | 0 | 0 | 0 |
| **Country of origin** | `0` | 0 | 42 | 7 | 0 | 0 | 0 | 0 |
| **Unit sale price** | `0` | 0 | 42 | 7 | 0 | 0 | 0 | 0 |
| **Importer** | `0` | 0 | 0 | 0 | 0 | 0 | **49** | **0** |

## 3. OFF Community Metadata Presence (Non-Evidence Reference Only)

| Field | Present in PackSense CSV | Counted as Visible Evidence? |
|---|---:|---|
| `product_name` | `49 / 49` | **No** |
| `net_quantity` (`quantity_amount`) | `49 / 49` | **No** |
| `barcode` (`code`) | `49 / 49` | **No** |

## 4. Corrections from Initial Phase 6.2 Snapshot

1. **Importer applicability fixed**: Previously `not_applicable: 49` due to GS1 `890*` assumption; now **`CONTEXT_REQUIRED: 49`** because `origin_context` is `UNKNOWN` for all `49` products pending human verification.
2. **OCR misses separated from confirmed absence**: Previously labeled `missing`; now **`OCR_NOT_DETECTED`** (`CONFIRMED_MISSING: 0` across all 17 fields).
3. **Cross-panel conflicts surfaced explicitly**: `batch: 4`, `mrp: 2`, `net_quantity: 1`, `manufacture_date: 1`, `expiry_date: 1`, `fssai_license: 1`, `ingredients: 1`, `consumer_care: 1` flagged as **`CONFLICTING`** when multiple distinct OCR values appear across panels.

## 5. Key Takeaways

- Crowd-sourced OFF photos emphasize nutrition (`34/49`) and ingredients (`26/49` detected or conflicting), leaving Indian LMPC back-panel declarations (`MRP`, `net_quantity`, `manufacturer`, `packer`, `consumer_care`, `unit_sale_price`, `country_of_origin`) sparse.
- Phase 6.3 adds field-level root-cause analysis and targeted expansion prioritizing back-panel statutory declarations.
