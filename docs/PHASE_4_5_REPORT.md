# LabelSure Phase 4.5 Report — OCR Optimization, Reconciliation & MRP Extraction

**Date:** December 25, 2026  
**Repository:** `tanishqpardeshi/label-sure-projectself-`  
**Branch:** `feature/phase-4-5-ocr-optimization` (branched from `feature/phase-4-ocr-enhancement` at `1381bd540a63252244779d36af7e223b3eb7db99`)  
**Frozen implementation commit:** `61267ce40d06c5c8ff1f18e706443a57d7f73169`  
**Dataset classification:** **SYNTHETIC ONLY** — `0` real commercial packaging photographs tested.  
**Legal review status:** `0/45` approved in [`LEGAL_REVIEW.csv`](LEGAL_REVIEW.csv) — demo rule pack remains illustrative only.

---

## 1. Benchmark Discrepancy Root Cause & Canonical Reconciliation

See full details in [`BENCHMARK_RECONCILIATION.md`](BENCHMARK_RECONCILIATION.md).

- `score.py` uses `{f['key']: f for f in fields}` (last-write-wins, `cands[-1]`), while the old CSV wrapper wrote `cands[0]`.
- Five conflicting/unverified multi-candidate fields (`LSX009`, `LSX025`, `LSX003` batch, `LSX045`, `LSX049`) explained the `257/288` vs `258/288` (`51/59` vs `52/59`, `49/50` vs `50/50`) mismatch; **none** were auto-accepted (`0` false passes).
- Rebuilt [`benchmarks/score_synthetic_v1.py`](../benchmarks/score_synthetic_v1.py) as a single canonical scorer with deterministic `select_primary_candidate()`, mutually exclusive outcome buckets, and `_assert_consistency()` checks. Verified **`16` runs / `1,852` CSV rows** against [`OCR_RESULTS.json`](OCR_RESULTS.json) and [`OCR_RESULTS.csv`](OCR_RESULTS.csv) with **`0` discrepancies**.

## 2. Target Scorecard (Honest Results, Zero Threshold Weakening)

| Engineering Objective | Target | `Synthetic v1` FastAPI (prev. examined) | `Challenge v2b` FastAPI (independent held-out) | Status |
|---|---|---|---|---|
| MRP exact-match accuracy | ≥ 90% | **42/46 (`91.30%`)** *(was 33/46 = 71.74%)* | **25/27 (`92.59%`)** *(base 19/27 = 70.37%)* | **MET (both)** |
| Overall exact-match accuracy | ≥ 93% | **269/288 (`93.40%`)** *(was 260/288 canon / 257/288 leg)* | **168/175 (`96.00%`)** *(base 162/175 = 92.57%)* | **MET (both)** |
| Incorrect accepted (`false_pass`) | 0 | **0 / 288** | **0 / 175** | **MET (both)** |
| Evidence traceability | Maintain/improve | **269 / 269 (`100%`)** | **170 / 170 (`100%`)** | **MET (both)** |
| Secondary `--psm 3` reduction | Reduce unnecessary | **67.3% skipped** (`49/150` panels) | **83.3% skipped** (`15/90` panels) | **MET (both)** |
| Mean 3-image latency | < 4.0 s | Direct: **3.16–3.36 s**; FastAPI E2E: **3.82–4.19 s** | FastAPI E2E: **2.88 s** (`p95=3.73 s`) | **MET** (direct + `v2b`; `v1` API `4.10 s` incl. DB/MinIO/poll) |

## 3. Summary of Key Code Changes (Frozen at `61267ce`)

- **[`backend/vision_currency.py`](../backend/vision_currency.py)** (new, pure Pillow + stdlib): dual-gap NCC verifier for `₹` (`32×32`) and `INR`/`Rs.`/`Rs` (`64×32`) rejecting `¥`, `$`, `€`, `£`, `¢`, `=`, `7`, `2`, `F`, `R`, `USD`, `EUR`, `GBP`, `JPY`, `AED`, `CAD`, and missing-glyph tofu boxes.
- **[`backend/vision.py`](../backend/vision.py)**: selective `_needs_psm3()`, `eng+hin` MRP crop bug fix, `--psm 13` 1.5x raw-line prefix recovery (decimal-tail match + `0.84` cap), corroborated NCC currency recovery + zero/truncated fragment rejection (`00`, `05`), conservative space-split `batch` recovery (`0.84` cap), rec-only PaddleOCR (`det=False, cls=False`), and per-panel `telemetry`.
- **[`backend/vision_fields.py`](../backend/vision_fields.py)**: Hindi tax-inclusive (`सभी करों? सहित`), `_OFFER_PRICE_RE` promotional-price guard, currency-stripped `O/0`/`I/1`/`S/5`/`B/8` check (no false trigger on `Rs. 50`), bare `9+` digit phone/code rejection, multi-line `MRP:`/`Product Name:` continuation, and truncated date colon guard (`2027-02-1:`).
- **[`benchmarks/score_synthetic_v1.py`](../benchmarks/score_synthetic_v1.py)**: canonical single-source scorer with outcome buckets & consistency assertions.
- **[`benchmarks/generate_challenge_v2.py`](../benchmarks/generate_challenge_v2.py)** (new, zero backend imports): independent 30-SKU / 90-image synthetic challenge dataset generator (`LabelSure_Challenge_v2b`).
- **[`tests/test_phase4_5_ocr.py`](../tests/test_phase4_5_ocr.py)** (new): 19 targeted regression tests.

## 4. Independent Challenge Evaluation (`LabelSure_Challenge_v2` & `v2b`)

- **`LabelSure_Challenge_v2` (missing-glyph tofu-box negative control)**: `Liberation*` fonts lacked `₹`, rendering tofu boxes (`[1`, `||`, `|]`, `[]`, `(J`). Our NCC verifier **correctly rejected 11/11 tofu boxes** (`0` false passes; `160/175 = 91.43%`, `CHV030` real `₹` recovered cleanly).
- **`LabelSure_Challenge_v2b` (valid-glyph fonts: `DejaVuSerif`, `FreeSans`, `FreeSerif`, `NotoSans`)**:
  - `tesseract_baseline`: `162/175 (92.57%)`, `mrp=19/27 (70.37%)`, `fp=0`, `mean=1530.1ms`
  - **`fastapi` (`tesseract_improved` default)**: **`168/175 (96.00%)`**, **`mrp=25/27 (92.59%)`**, **`fp=0`**, `cov=86.86%`, **`mean=2877.4ms`**, **`rss=46.1MB`**
  - `hybrid` (`paddle_en` rec-only): `167/175 (95.43%)`, `mrp=25/27 (92.59%)`, **`cv=156`** (`cov=89.14%`), `fp=0`, `mean=2392.1ms`, `rss=928.0MB`

## 5. Engine Strategy Recommendation

- **Keep `tesseract_improved` as the default engine**: highest/tied accuracy, `0` false passes, `0` incorrect-unverified on `Synthetic v1`, **16–20× lower RAM (`46–47 MB` vs `752–928 MB`)**, and zero ML dependency bloat in slim Docker.
- **Keep `hybrid` (`paddle_en` rec-only) as opt-in**: peak RSS dropped **~82%** from Phase 4's `4.1–5.2 GiB` to **`521–928 MB`**, raising automated acceptance coverage by `+2.3–2.4 pp` with `0` false passes.
- **Do NOT use `paddle_dev` standalone** for mixed Latin/numeric labels (`42.71%`, `80 FP`, `devanagari_dict.txt` mixes `0`/`O`/`०` and lacks `₹`).

## 6. Remaining Blockers & Next Checkpoint

- **Real commercial packaging photos (`0/50` target SKUs)**: synthetic benchmarks do NOT prove real-world photo accuracy.
- **Qualified legal review (`0/45` approved)**: demo rule pack stays illustrative; no non-demo rules active.
- **Indic script packs (`tam`, `ben`, `tel`)**, TLS/OIDC/SigNoz/backup rehearsal, and `~1.5 GiB` RAM sizing if deploying `hybrid`.
- **Exact next checkpoint**: Collect authorized real commercial packaging photographs (`50` products / `~150` images per `docs/DATASET_GUIDE.md`), evaluate on frozen `61267ce`, and advance qualified legal review in `docs/LEGAL_REVIEW.csv`.
