# Phase 6 — Hugging Face Dataset Audit & OCR Benchmark Preparation

**Date**: 26 December 2026  
**Branch**: `feature/phase-6-dataset-engineering` (branched from merged `main` @ `2a8d0bb4e4d05f8be4dc5d609eb584144ae41997`, PR #5)  
**Pinned Dataset**: `https://huggingface.co/datasets/arnavgrao/LegalMetrologyDataset`  
**Pinned Revision**: `93082956d77a52ef105e81711f904e7c535fac31`  
**Local Audit Location**: `.local/hf_legal_metrology/` (gitignored; **zero raw images committed**)  
**Reproducible Command**: `.venv/bin/python -m benchmarks.metrology --full .local/hf_legal_metrology`

## 1. Provenance, Licensing & Image Rights

- **Dataset Card**: `gated: false`, `private: false`, `license: mit`, `language: ["en"]`, `task_categories: ["object-detection"]`.
- **Observed File Sources (`794` images)**:
  - `608` (`76.6%`) `*_Flipkart_Input_*` e-commerce listing images (with Roboflow `.rf.<hash>` suffixes).
  - `186` (`23.4%`) camera / messaging captures (`WhatsApp-Image-*`: `85`, `20260830_*`: `53`, `IMG-202608*`: `28`, `Photo-from-Indira-Gandhi*`: `10`, `20260828_*`: `9`, plus `1` non-standard `Flipkart_Input_sku3_*` counted above).
- **Rights Status**: **`UNRESOLVED_IMAGE_RIGHTS`**. Although the Hugging Face card specifies `license: mit`, underlying third-party brand, marketplace, and personal-capture image permissions are not documented in the repository metadata. Raw images remain strictly outside Git and are used for **offline audit only** — they do **not** satisfy the `50` independently authorized real commercial product photo target.

## 2. File & Annotation Integrity

| Check | Result |
|---|---|
| Total downloaded files (`images/`, `labels/`, `metadata.jsonl`) | `1,590 / 1,590` (`295.2 MiB`, `0` failed) |
| Total images (`train` / `val`) | **`794`** (`635` / `159`) — matches card |
| Total YOLO-OBB annotations (`train` / `val`) | **`4,760`** (`3,799` / `961`) — matches card |
| `metadata.jsonl` counts (`train` / `val`) | `635` / `159` (`0` annotation-count mismatches) |
| Format / color mode | `JPEG`: `794` / `RGB`: `794` |
| Corrupted files | **`0`** |
| Missing / extra / empty label files | **`0` / `0` / `0`** |
| Degenerate, crossed, or out-of-bounds OBB polygons | **`0`** |
| Unknown class IDs | **`0`** |
| Microscopic boxes (`rel_area < 0.0001`) | **`6`** (including `2` `net_quantity` boxes at `rel_area = 0.0000057` on `512×512`, i.e., ~1.5 px²) |

## 3. Class Distribution (Exact Card Match)

| ID | Class Name | LabelSure Field | Train | Val | Total | Share | Median Rel. Area |
|---:|---|---|---:|---:|---:|---:|---:|
| 0 | `CONSUMER_CARE` | `consumer_contact` | 515 | 123 | 638 | 13.4% | 0.0104 |
| 1 | `COUNTRY_OF_ORIGIN` | `origin` | 119 | 40 | 159 | 3.3% | 0.0017 |
| 2 | `EXPIRY_DATE` | `use_by` *(confirm semantics)* | 481 | 120 | 601 | 12.6% | 0.0028 |
| 3 | `GENERIC_NAME` | `product_name` | 413 | 114 | 527 | 11.1% | 0.0017 |
| 4 | `MANUFACTURER_DETAILS` | `manufacturer` | 494 | 118 | 612 | 12.9% | 0.0138 |
| 5 | `MANUFACTURING_DATE` | `manufacture_date` | 527 | 134 | 661 | 13.9% | 0.0020 |
| 6 | `MRP_BLOCK` | `mrp` | 586 | 142 | 728 | 15.3% | 0.0024 |
| 7 | `NET_QUANTITY` | `net_quantity` | 574 | 140 | 714 | 15.0% | 0.0029 |
| 8 | `UNIT_SALE_PRICE` | `unit_price` | 90 | 30 | 120 | 2.5% | 0.0045 |

- **Class imbalance**: `UNIT_SALE_PRICE` (`2.5%`) and `COUNTRY_OF_ORIGIN` (`3.3%`) are ~5×–6× smaller than `MRP_BLOCK` (`15.3%`).
- **Missing field taxonomy**: No separate packer, importer, batch/lot, FSSAI, language, or OCR transcript annotations exist in this dataset.

## 4. Resolution & Oriented Bounding Box (OBB) Geometry

- **Image dimensions**:
  - Width: `min=512`, `median=2400`, `max=6000`
  - Height: `min=512`, `median=3200`, `max=8000`
  - Megapixels: `min=0.26 MP`, `median=7.68 MP`, `max=48.0 MP`
  - Top resolutions: `2448×3264` (`221`), `512×512` (`186`), `2400×3200` (`117`), `1728×2304` (`67`), `864×1152` (`36`), `3000×4000` (`34`), `3456×4608` (`20`), `867×1156` (`17`), `6000×8000` (`16`), `960×1280` (`14`).
- **OBB rotation angles** (acute angle of leading edge):
  - `> 2°`: **`691`** boxes (`14.5%`)
  - `> 5°`: **`472`** boxes (`9.9%`)
  - `> 15°`: **`100`** boxes (`2.1%`)
  - `median=0.0°`, `p95=10.0°`, `max=44.3°`
- **Implication**: Naive full-image downscaling destroys tiny declarations (`0.17%–0.29%` median area); rectified crop-and-rotate (`benchmarks/metrology.py::crop`) is essential when paired detection is evaluated.

## 5. Duplicate & Data Leakage Analysis (**CRITICAL FINDING**)

The published `80/20` split (`seed=42`) is an **image-level random split**, **not** a product-grouped split:

| Leakage Dimension | Observed Count |
|---|---|
| Unique filename-derived product groups (`fk:<id>:<hash>` / `other:*`) | `695` (`200` unmatched `Flipkart_Input` EAN pattern) |
| Unique embedded EAN/GTIN barcodes | `485` |
| **Product groups overlapping `train` and `val`** | **`38`** |
| **EAN/GTIN barcodes overlapping `train` and `val`** | **`22`** |
| **Exact SHA-256 duplicate groups (cross-split)** | **`1` (`1` cross-split)** |
| **Near-duplicate pairs (`dHash ≤ 6`)** | **`134` (`50` cross-split)** |
| Near-duplicate pairs (`7 ≤ dHash ≤ 10`) | `1,117` (`372` cross-split) |

- Exact SHA-256 cross-split duplicate (`4367bbb8f4ac`):
  - `train/25928_Flipkart_Input_8904054106645_840024fd_Ecom_2_jpg.rf.d488e47b17d3921b3705498084a7dd73.jpg`
  - `val/1184_Flipkart_Input_8904054106645_840024fd_Ecom_2_jpg.rf.fa557376aac12884aba31710d7202d6d.jpg`
- **Rule**: Do **NOT** treat the published `val` split as an independent evaluation set. Rebuild splits grouped by product identity and `dHash ≤ 6` clusters via `backend/dataset.py::assign_product_splits` (completed in Phase 6.1 — see [PHASE_6_1_DATASET_CLEANING.md](PHASE_6_1_DATASET_CLEANING.md): `618` clusters, `637`/`157`, **`0`** product/EAN/SHA-256/`dHash ≤ 6` cross-split overlaps).

## 6. OCR Ground Truth & Benchmark Readiness

- **Four-layer schema added**: [`datasets/annotations/ocr_ground_truth.schema.json`](../datasets/annotations/ocr_ground_truth.schema.json) strictly separates:
  1. `detection_boxes` (geometry only)
  2. `ocr_transcripts` (human-verified verbatim text)
  3. `normalized_fields` (machine-comparable canonical values)
  4. `expected_compliance` (separate rule expectations; legal approvals tracked in `LEGAL_REVIEW.csv`)
- **Real-world collection template & maintainer API**: [`datasets/manifests/real_collection_template.json`](../datasets/manifests/real_collection_template.json) and `/api/dataset/*` ([`DATA_COLLECTION_GUIDE.md`](DATA_COLLECTION_GUIDE.md)); `0/50` real products collected (`meets_initial_target: false`; zero fabricated data).
- **Separated benchmark methodology & isolated runner**: [`benchmarks/metrology_metrics.py`](../benchmarks/metrology_metrics.py) and [`BENCHMARK_METHODOLOGY.md`](BENCHMARK_METHODOLOGY.md) separate detection, raw OCR, field extraction, compliance (`NOT_EVALUATED` without reviewed outcomes), and isolated subprocess performance metrics.
- **Literal `₹` unit sale price investigation**: Confirmed in Phase 5.6 that Tesseract misreads `₹` as `=`/`रे` on `Unit price: ₹ 0.50/g` (`value=''`, safely `Unverified`) because pixel NCC rupee verification in `backend/vision.py` is currently scoped to `mrp` only. Production OCR default (`tesseract` `eng+hin`) remains unchanged pending real-photo paired comparison.

## 7. Non-Goals & Remaining Blockers

- **YOLO training NOT performed** (per Phase 6 / 6.1 scope).
- **Legal rules remain inactive** (`0/45` approved in `docs/LEGAL_REVIEW.csv`).
- **Real commercial photo target remains `0/50` products** (`~150` panels); confidence calibration remains unverified on real photos.
- **Image rights** on `arnavgrao/LegalMetrologyDataset` remain `UNRESOLVED_IMAGE_RIGHTS`.
