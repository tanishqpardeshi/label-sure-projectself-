# Evidence-Based MRP Extraction Pipeline (Phase 4.5)

**Modules:** [`backend/vision_currency.py`](../backend/vision_currency.py), [`backend/vision_fields.py`](../backend/vision_fields.py), [`backend/vision.py`](../backend/vision.py)

## 1. Root Causes of Phase 4 MRP Weakness (`33/46 = 71.74%`)

1. **Wrong language parameter on crop re-OCR**: `_recheck_with_tesseract` ran English-only `-l eng` when `_needs_recheck` returned `unparsed_mrp` or `low_conf_mrp`, stripping `₹` and Devanagari context.
2. **Tesseract `tessdata_fast 4.1.0` `₹` glyph confusion**: `₹` was misread as `¥`, `=`, `¢`, `रे`, or missing-symbol fragments.
3. **Dropped leading digits under `--psm 7`**: tight single-line crops occasionally clipped the leading `1` on 3-digit prices (e.g., `96.50` vs `156.50`, `4.50` vs `134.50`, `23.00` vs `123.00`).
4. **Minimum word-confidence drag**: garbled currency tokens pulled `min(word_confs)` below `0.58` even when pixel evidence and repeated amount reads matched cleanly.

## 2. Implemented Pipeline

1. **Language & trigger ordering fix**: `_needs_recheck` checks `suspected_rupee_glyph` before generic `unparsed_mrp`, and `_recheck_with_tesseract` always passes `-l eng+hin` on `mrp` crops with expanded horizontal padding (`pad=14`).
2. **Raw-line `--psm 13` recovery at `1.5x`**: `_run_mrp_psm13()` re-reads unparsed/low-confidence `mrp` lines in raw-line mode with autocontrast and quiet border. Longer prefix-expanded candidates are only accepted when the decimal tail matches the primary read and are capped at **`0.84`** (human review required).
3. **Pure-Pillow Pixel NCC Currency Verifier** ([`backend/vision_currency.py`](../backend/vision_currency.py)):
   - Zero extra dependencies (works in slim `labelsure:local` Docker).
   - Dual-gap column segmentation (`gap_ratio = 0.22, 0.14`) crops candidate currency tokens between `MRP:` and the numeric amount.
   - Normalized Cross-Correlation (NCC) compares ink bitmaps against system-font reference templates (`DejaVuSans`, `NotoSans`, `FreeSans`, `LiberationSans`).
   - Single-char `₹` (`32×32`) must beat all 14 competitors (`¥`, `$`, `€`, `£`, `¢`, `=`, `%`, `~`, `*`, `7`, `2`, `F`, `R`, `I`) with `rupee_ncc >= 0.58` (with corroborating Indian tax/origin context) or `>= 0.72` (standalone) and `margin >= 0.08`.
   - Multi-char `INR`/`Rs.`/`Rs` (`64×32`) must beat `USD`/`EUR`/`GBP`/`JPY`/`AUD`/`CAD`/`AED`/`SGD`/`CNY` with `inr_ncc >= 0.68` and `margin >= 0.10`.
   - Corroborated strong NCC (`ncc >= 0.85`, margin `>= 0.20`/`0.25`, identical amount across passes) overrides low word confidence caused by the garbled symbol itself, capped at **`0.84`**.
   - Preserves `raw_text`, `currency_evidence`, `amount_source`, `prefix_expanded`, and `normalization_reason` in `recovery`.
4. **Strict Non-Substitution & Guardrails** ([`backend/vision_fields.py`](../backend/vision_fields.py)):
   - Rejects zero or leading-zero truncated fragments (`00`, `05`) in NCC recovery (fixed `cal` `LSX019` `'MRP: @ 00'`).
   - Hindi tax-inclusive clause (`सभी करों? सहित`) supported in `_INCL_TAX_RE`.
   - Promotional/offer lines (`offer`, `sale`, `discount`, `special`, `now`, `save`, `you pay`) explicitly flagged; never selects discounted selling price as MRP.
   - Strips currency tokens *before* checking `O/0`, `I/1`, `S/5`, `B/8` confusion so `Rs. 50` never false-triggers on `S` before `5`.
   - Rejects bare `9+` digit integers without decimals/currency (e.g., phone numbers `9876543210`).
   - Conservative multi-line continuation for bare `MRP:` and `Product Name:` lines.
   - Never invents missing decimal points (`MRP: ₹10000` stays `10000`).

## 3. Verification Results

- **Negative symbol rejection** (`tests/test_phase4_5_ocr.py`): `¥`, `$`, `€`, `£`, `¢`, `=`, `%`, `7`, `2`, `F`, `R` → **11/11 rejected** (`margin <= -0.3606`).
- **Negative currency-code rejection**: `USD`, `EUR`, `GBP`, `JPY`, `AED`, `CAD` → **6/6 rejected** (`margin <= -0.5216`); `INR`/`Rs.`/`Rs` → **3/3 accepted** (`1.000`).
- **Missing-glyph tofu-box negative control (`LabelSure_Challenge_v2`)**: 11/11 `Liberation*` tofu boxes (`[1`, `||`, `|]`, `[]`, `(J`) were **100% rejected** with `0` false passes.
- **Dev `₹` crops**: 6/6 true `₹` (`LSX001/004/010/022/025/046`) confirmed at `rupee_ncc = 0.9524–0.9702` (`margin = +0.2758–0.3351`).
- **MRP Exact-Match Improvement (Live FastAPI, `0` false passes):**
  - `LabelSure_Synthetic_v1` (re-evaluation, prev. examined): `33/46 (71.74%)` → **`42/46 (91.30%)`** (`+19.56 pp`).
  - `LabelSure_Challenge_v2b` (independent valid-glyph held-out): `19/27 (70.37%)` baseline → **`25/27 (92.59%)`** (`+22.22 pp`).

## 4. Remaining MRP Limitations

- Unparsed `INR` crops where Tesseract drops the `N`/`R` completely (`LSX009`, `LSX039`, `LSX019`) remain safely unverified/empty rather than guessed.
- Two-line integer MRP without decimals (`CHV004`) and `-4°`-rotated glare (`CHV014`) on `Challenge v2b` remain unverified misses.
- Real-world curved/glossy commercial packaging photographs (`0` tested) remain unverified.
