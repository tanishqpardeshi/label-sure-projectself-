# LabelSure OCR Benchmark (Phase 3)

Actual measured results from live Tesseract execution in this workspace. **No benchmarks are fabricated; no real commercial photograph corpus was supplied.**

## Runtime Baseline

| Engine | Version / Profile | Environment | Languages | Status |
|---|---|---|---|---|
| **Tesseract (Docker)** | `tesseract 5.3.0 • tessdata_fast 4.1.0 • eng+hin • PSM 6` | `labelsure:local` / `python:3.12-slim-bookworm` | `eng`, `hin` (bundled `backend/vision_models/`) | `VERIFIED_REAL` (synthetic fixtures & unseen synthetic labels) |
| **Tesseract (Host)** | `tesseract 5.3.4 • tessdata_fast 4.1.0 • eng+hin • PSM 6` | Ubuntu 24.04 x86_64, 4 vCPU, 15 GiB RAM | `eng`, `hin` | `VERIFIED_REAL` |
| **PaddleOCR (Opt-in)** | `paddlepaddle==2.6.2`, `paddleocr==2.10.0`, `numpy>=1.26,<2` | Wheel resolution dry-run only | `en` / `devanagari` | `IMPLEMENTED_UNTESTED` (no pre-staged `PADDLE_MODEL_DIR` models) |

## 1. Existing Fixture Suite (`tests/node/screening.test.ts` via `backend/node_vision.py`)

Measured with host Tesseract 5.3.4 (`eng+hin`, PSM 6):
- **Overall exact match**: **32 / 33 (97.0%)**
- **Per-field scores**:
  - `product_name`: `3 / 3`
  - `net_quantity`: `4 / 5` *(known miss: `samples/crackers.jpg`)*
  - `mrp`: `6 / 6`
  - `unit_price`: `2 / 2`
  - `manufacture_date`: `3 / 3`
  - `use_by`: `3 / 3`
  - `batch`: `3 / 3`
  - `origin`: `3 / 3`
  - `manufacturer`: `1 / 1`
  - `manufacturer_address`: `1 / 1`
  - `consumer_contact`: `1 / 1`
  - `ingredients`: `1 / 1`
  - `fssai`: `1 / 1`
- **No-guess check**: `0 / 8` inferred values on missing, ambiguous date, misplaced licence, or unknown unit cases.

## 2. Five Newly Generated Unseen Synthetic Product Labels (Live FastAPI + PostgreSQL + MinIO + Worker)

> **Important disclosure**: These 5 products were freshly generated during Phase 3 testing using Pillow + Noto fonts (including mixed Devanagari/Latin runs and `₹`), NOT taken from `samples/` and NOT real photographs of commercial packaging. Real-world camera accuracy (glare, curved pouches, motion blur, lighting variation) remains **UNVERIFIED**.

| # | Synthetic Product | Format / Panels | Elapsed (end-to-end) | Exact Field Matches | Expected Outcome | Actual Outcome | Missed Field & Raw OCR Evidence |
|---|---|---|---|---|---|---|---|
| 1 | Masala Oats Pouch (हिंदी मिश्रित) | PNG, 2 panels (`Front` + `Back`) | `1.76 s` | **6 / 6** | `Pass` | `Pass` | None |
| 2 | Mango Juice Bottle | JPEG, 1 panel | `1.36 s` | **6 / 6** | `Pass` | `Pass` | None |
| 3 | Turmeric Spice Box | PNG, 1 panel (dates omitted) | `1.34 s` | **4 / 4** | `Unverified` | `Unverified` | None (missing dates kept `Unverified`) |
| 4 | Zero-Quantity Defect Pack | PNG, 1 panel | `0.90 s` | **1 / 2** | `Fail` | `Unverified` | `net_quantity`: raw `'Net Quantity: 0 ६'` (conf `0.818`, Latin `g` misread as Devanagari `६`). Conservatively `Unverified`. |
| 5 | Assam Tea Tin (Hindi+English) | PNG, 1 panel | `0.88 s` | **4 / 5** | `Warning` | `Unverified` | `net_quantity`: raw `'Net Quantity: 250 6'` (conf `0.848`, Latin `g` misread as `6`). Conservatively `Unverified`. |

- **Aggregate exact field accuracy (unseen synthetic set)**: **21 / 23 (91.3%)**
- **False Pass count**: **0** (every OCR error routed conservatively to `Unverified`, below the `0.85` confidence threshold).
- **Mean end-to-end job turnaround** (upload already completed → worker claim → MinIO read → Tesseract OCR → extraction → rule eval → PostgreSQL snapshot commit): **1.25 s** (`min 0.88 s`, `max 1.76 s`).

## 3. Known Tesseract Error Mode & Why PaddleOCR Remains Valuable

- Under combined `-l eng+hin`, Tesseract 5.3.x `tessdata_fast` occasionally misclassifies isolated lowercase Latin unit `g` after digits as Devanagari `६` or digit `6` (`samples/crackers.jpg`, `Zero-Quantity Defect Pack`, `Assam Tea Tin`).
- Because confidence drops below `0.85` (`0.818`, `0.848`) and parsing fails strict unit validation, LabelSure safely refuses to fabricate `g` and flags `Unverified` for human review.

## 4. PaddleOCR Dependency & Runtime Status

- `requirements-paddle.txt` updated from `numpy>=1.26,<3` to `numpy>=1.26,<2` because unpinned NumPy resolved `numpy==2.5.5` and `opencv-python==5.1.0.95`. With `numpy>=1.26,<2`, `pip install --dry-run --only-binary=:all:` resolves `numpy-1.26.4` and `opencv-python-4.11.0.86` alongside `paddlepaddle==2.6.2` and `paddleocr==2.10.0`.
- Note: `pip` dry-run resolved `protobuf-7.37.1`, whose runtime compatibility with `paddlepaddle==2.6.2` has **not** been tested.
- `tests/test_vision_ocr.py::test_paddle_offline_adapter_contract` was fixed (monkeypatch now accepts `lang="en"`) and passes in both host `.venv` and `labelsure:test`.
- **Not verified**: Actual PP-OCRv4 CPU inference and accuracy benchmark (requires pre-staged `det/`, `rec/`, `cls/` `inference.pdmodel` files in `PADDLE_MODEL_DIR`).
