# OCR Performance Profile — Phase 6.3

Measured **2026-12-26** strictly on **`8` non-frozen `dev`-split real Indian packaging photographs** from `.local/open_datasets/_eval_manifest_v1.json` (`test` split untouched).

## 1. Root Cause of Slow Real-Photo Latency

Initial baseline profiling (`OCR_ENGINE=tesseract`, `OCR_LANGUAGES=eng,hin`, `OCR_ENABLE_PSM3_FALLBACK=1`, `max_side=1600`):
- `prep` mean: `0.50s`
- `recognize` mean: `6.54s` (**total `7.04s`**, and `8.75s` mean / `21.6s` p95 across all `132` usable pilot images)
- **`rechecks_run`: `0.0`** (line rechecks were **NOT** the bottleneck!)
- **`psm3_ran`: `8 / 8` (`100%`)** — dense real packaging layouts trigger the supplemental `--psm 3` pass on **every single image**, effectively running Tesseract `eng+hin` **twice per photo**!

## 2. Controlled 5-Way Ablation (`8` `dev`-Split Real Photos)

| Configuration | Mean | P95 | Max | Lines | Extracted Fields | Devanagari Noise Flag |
|---|---:|---:|---:|---:|---:|---:|
| `baseline_1600_psm3_enghi` | `7.56s` | `13.91s` | `13.91s` | `174` | `2` | **`8 / 8`** (`100%`) |
| `exp_1600_nopsm3_enghi` | `5.01s` | `9.31s` | `9.31s` | `168` | `2` | `8 / 8` |
| `exp_1200_nopsm3_enghi` | `4.10s` | `8.46s` | `8.46s` | `166` | `2` | `8 / 8` |
| `exp_1600_nopsm3_eng_only` | **`2.77s`** | **`4.25s`** | `4.25s` | `172` | `2` | **`0 / 8`** |
| `exp_1200_nopsm3_eng_only` | **`2.12s`** | **`3.46s`** | `3.46s` | `155` | `2` | **`0 / 8`** |

### Comparison Against Engineering Targets (`<4s` mean, `<8s` P95)
- `OCR_ENABLE_PSM3_FALLBACK=0` alone reduced mean latency by **34%** (`7.56s → 5.01s`) with zero extracted-field loss on this `dev` sample.
- Adding adaptive `1200px` sizing reduced `eng+hin` mean latency by **46%** (`7.56s → 4.10s`).
- Skipping the Devanagari LSTM (`eng`-only) met **both** targets at `1600px` (`2.77s` mean / `4.25s` P95) and `1200px` (`2.12s` mean / `3.46s` P95) — a **72% latency reduction** — while clearing `8/8 → 0/8` stray Devanagari noise flags.

## 3. Experimental Flags Added (`backend/vision.py`) — Defaults Unchanged

| Environment Variable | Default (Production Unchanged) | Purpose |
|---|---|---|
| `OCR_MAX_WORK_SIDE` | `3000` | Adaptive maximum side before decoding/preprocessing/OCR |
| `OCR_MAX_RECHECKS` | `0` (unlimited) | Caps per-image line-level subprocess rechecks (`telemetry.rechecks_skipped_cap`) |
| `OCR_ENABLE_RESULT_CACHE` | `0` (off) | Bounded (`64`-entry) SHA-256 keyed in-process OCR result cache |
| `OCR_ENABLE_PSM3_FALLBACK` | `1` (on) | Existing flag; setting `0` skips supplemental `--psm 3` |
| `OCR_ENABLE_DESKEW` | `1` (on) | Existing flag; setting `0` skips skew estimation |

## 4. Why Production Defaults Were NOT Changed

No independently human-verified bilingual Hindi+English real-photo accuracy benchmark exists yet (`0/132` public-web images verified). Disabling `hin` or `--psm 3` by default could silently regress real bilingual packaging or boxed MRP callouts. Enable these flags only experimentally until human-verified regression testing confirms accuracy parity.
