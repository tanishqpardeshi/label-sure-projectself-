# OCR Latency & Resource Optimization (Phase 4.5)

**Date:** December 25, 2026  
**Frozen commit:** `61267ce40d06c5c8ff1f18e706443a57d7f73169`

## 1. Bottlenecks Identified in Phase 4

1. **Unconditional `--psm 3` fallback**: ran on 100% of panels (even clean uniform Front/Back panels where `--psm 6` already extracted every field), adding ~2.2 s per 3-image SKU.
2. **Full PP-OCRv4 DBNet detector + angle classifier on tiny crops**: `_recheck_with_paddle()` called `model.ocr(crop, cls=True)` on single-line 64px crops, causing `4.1–5.2 GiB` peak RSS.
3. **Unnecessary repeated OCR passes**: no telemetry existed to measure which secondary passes ran or helped.

## 2. Optimizations Implemented

1. **Selective `--psm 3` Gate** (`_needs_psm3()` in [`backend/vision.py`](../backend/vision.py)): runs supplemental `--psm 3` only when `--psm 6` returned `< 4` lines, mean confidence `< 0.78`, or saw a price/MRP/tax keyword without a cleanly parsed `mrp` value. Controlled via `OCR_ENABLE_PSM3_FALLBACK` (`1` = selective, `always` = unconditional, `0` = off).
2. **Rec-Only PaddleOCR Crop Fallback** (`_recheck_with_paddle()`): calls `model.ocr(arr, det=False, cls=False)` (skipping DBNet detection and angle classification on pre-cropped single lines), with graceful `TypeError` fallback for legacy mocks.
3. **Per-Panel Telemetry**: `recognize()` now returns `telemetry` (`psm3_ran`, `rechecks_run`, `rechecks_adopted`, `psm13_ran`, `currency_ncc_checks`, `currency_ncc_adopted`).

## 3. Measured Secondary Pass Reduction

| Dataset (Direct Run Telemetry) | Panels | `psm3_ran` | Panels Skipped | `rechecks_run` | `rechecks_adopted` | `psm13_ran` | `currency_ncc_checks` | `currency_ncc_adopted` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `LabelSure_Challenge_v2b` (`test`, 30 SKUs) | 90 | **15** | **83.3%** | 24 | 9 | 13 | 13 | **8** |
| `LabelSure_Synthetic_v1` (`dev`, 30 SKUs) | 90 | **32** | **64.4%** | 33 | 15 | 12 | 12 | **5** |
| `LabelSure_Synthetic_v1` (`cal`, 10 SKUs) | 30 | **8** | **73.3%** | 7 | 3 | 2 | 2 | 0 |
| `LabelSure_Synthetic_v1` (`test`, 10 SKUs) | 30 | **9** | **70.0%** | 13 | 6 | 3 | 3 | **2** |

## 4. Measured Latency & Peak RSS (Before vs After)

| Dataset / Split | Engine | Phase 4 Mean (ms) | Phase 4.5 Mean (ms) | Change | Peak RSS |
|---|---|---:|---:|---:|---:|
| `LabelSure_Synthetic_v1` `dev` | FastAPI (end-to-end 3 panels) | 5603.8 | **4194.4** | **-25.2%** | 47.0 MB |
| `LabelSure_Synthetic_v1` `cal` | FastAPI (end-to-end 3 panels) | 5449.8 | **3823.9** | **-29.8%** | 34.9 MB |
| `LabelSure_Synthetic_v1` `test` | FastAPI (end-to-end 3 panels) | 5485.7 | **4107.2** | **-25.1%** | 35.0 MB |
| `LabelSure_Synthetic_v1` `dev` | Direct `tesseract_improved` | ~4700 | **3361.0** | **~-28.5%** | 63.7 MB |
| `LabelSure_Synthetic_v1` `cal` | Direct `tesseract_improved` | ~4550 | **3159.7** | **~-30.6%** | 58.1 MB |
| `LabelSure_Synthetic_v1` `dev` | Direct `hybrid` (rec-only) | ~4900 | **3384.2** | **~-31.0%** | **751.6 MB** (was `4.1–5.2 GiB`) |
| `LabelSure_Challenge_v2b` `test` | FastAPI (end-to-end 3 panels) | n/a | **2877.4** (`p95=3727.7`) | — | 46.1 MB |
| `LabelSure_Challenge_v2b` `test` | Direct `hybrid` (rec-only) | n/a | **2392.1** | — | **928.0 MB** |

Direct 3-image latency is **`2.39–3.38 s`** (comfortably under the `4.0 s` engineering target). Live FastAPI end-to-end latency includes HTTP multipart uploads, PostgreSQL writes, MinIO object storage, and `0.25 s` polling (`2.88 s` on `Challenge v2b`, `3.82–4.19 s` on `Synthetic v1`). No accuracy was sacrificed and `false_pass` remained **`0`** everywhere.

## 5. Remaining Headroom

- Reducing worker poll interval / adding SSE notifications would shave `~0.25 s` off API turnaround.
- Tesseract `eng+hin` takes `~0.75 s` per pass on CPU; keeping `tesseract` default avoids `0.5–0.9 GiB` ML worker RAM overhead.
