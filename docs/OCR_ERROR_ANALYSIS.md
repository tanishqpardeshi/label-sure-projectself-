# LabelSure_Synthetic_v1 — OCR Error Analysis (`SYNTHETIC` Only)

> **Classification:** `SYNTHETIC` typeset label dataset (`50` products / `150` JPEGs, `1200×900`).
> Does **not** represent real-world commercial camera photos, legal approvals, or production readiness.
> **Frozen code commit:** `3bd490320cfcebff34c77f7cfe608eb2cf5b8b82`.

## Overall Miss Reduction (Before vs After Phase 4 Dev Fixes)

| Split | `tesseract_baseline` | `tesseract_improved` / Live FastAPI | Recovered Fields | Remaining Misses | False Pass (`t=0.85`) |
|---|---:|---:|---:|---:|---:|
| `development` (30 SKUs, 170 fields) | 145/170 (85.29%) | **151/170 (88.82%)** | +6 | 19 | **0** |
| `calibration` (10 SKUs, 59 fields) | 52/59 (88.14%) | **55/59 (93.22%)** | +3 | 4 | **0** |
| `test` — **held-out** (10 SKUs, 59 fields) | 47/59 (79.66%) | **51/59 (86.44%)** | +4 | 8 | **0** |
| **Combined (50 SKUs, 288 fields)** | **244/288 (84.72%)** | **257/288 (89.24%)** | **+13 (+4.52 pp)** | **31** | **0** |

## Root Causes Diagnosed on `development` (and Fixed Generally)

1. **Boxed callout omission under Tesseract `--psm 6`:**
   - Under `--psm 6` (uniform single text block), Tesseract completely skipped the boxed `MRP:` panel on 10 clean/tilted/blurry `side.jpg` images (`LSX001`, `LSX004`, `LSX010`, `LSX016`, `LSX022`, `LSX025`, `LSX029`, `LSX034`, `LSX037`, `LSX046`).
   - **Fix (`backend/vision.py::_merge_psm3_lines`):** Run a supplemental `--psm 3` layout pass and append non-overlapping boxes (`IoU < 0.25`, center not already contained) or supersede an unparsed/corrupted overlapping critical `--psm 6` line when `--psm 3` parses cleanly with matching numeric anchors.
   - **Result:** `mrp` on `development` rose from `13/27` (`48.1%`) → **`19/27` (`70.4%`)**, and held-out `test` rose **`+6.78 pp` (`47/59 → 51/59`)**.
2. **Rupee (`₹`) glyph confusion under English-only crop re-OCR:**
   - **Fix:** Expanded `_needs_recheck` to detect non-INR glyph confusions (`¥`, `¢`, `€`, `=`, `~`, `F`, `रे`, `I!`, `If`, `R`) on `mrp` lines without currency and route those crops to `--psm 7 -l eng+hin` (instead of `eng` or Paddle `en_dict`, which lacks `₹`). **Never** blindly maps `¥`/`=`/`रे` to `₹`.
3. **Hybrid date-digit false pass (`LSX012` `use_by: 2027-03-z → 2027-03-02`):**
   - Original `_reconcile_candidate` accepted `cand_nums[0] in orig_nums` (`"2027"`), allowing a secondary engine to guess a corrupted day digit at high confidence.
   - **Fix:** Require **all** numeric anchors present in `orig_nums` to appear in `cand_nums` for date fields, and cap adopted confidence at `min(candidate_conf, 0.84)` whenever `len(orig_nums) < 3`, routing guessed digits to `Unverified` human review. Eliminated the `hybrid` `development` false pass (`1 → 0`).
4. **Label boundary collision (`"Product: Imported Pasta"`):**
   - Tightened bare `imported`/`packed`/`manufactured` date triggers in `backend/vision_fields.py` to require `on`, `date`, or delimiter/digit lookahead.

## Remaining Failure Modes (31/288 Live FastAPI Misses)

### 1. Held-Out `test` Split — All 8 Misses (`api_test.json`)

| Product | Field | Expected | Predicted | Cause |
|---|---|---|---|---|
| `LSX003` | `batch` | `LX3127` | `""` | Corrupted/low-contrast token failed batch identifier validation |
| `LSX007` | `mrp` | `["122.00", "INR"]` | `["", ""]` | `₹` glyph misread on degraded side panel (safely left unverified, not guessed) |
| `LSX028` | `mrp` | `["117.00", "INR"]` | `["", ""]` | `₹` glyph misread on degraded side panel (safely left unverified) |
| `LSX032` | `manufacture_date` | `2026-05-25` | `""` | Glare / uneven lighting broke date digits (`0` false pass) |
| `LSX032` | `use_by` | `2027-05-25` | `""` | Glare / uneven lighting broke date digits (`0` false pass) |
| `LSX045` | `product_name` | `Dish Bar` | `null` | Curved-line baseline drift broke `Product:` prefix |
| `LSX049` | `net_quantity` | `["250", "g"]` | `["", ""]` | Degraded quantity glyph stayed unverified (`0` false pass) |
| `LSX049` | `mrp` | `["112.50", "INR"]` | `["", ""]` | `₹` glyph misread (`paddle_en` also emitted `["112.50", ""]` missing currency) |

### 2. Why `development` Still Missed 19 Fields (`api_development.json`)

- **`mrp` (8 misses):** `LSX001`, `LSX004`, `LSX009`, `LSX022`, `LSX025`, `LSX029`, `LSX039`, `LSX046` — glare, tilt, or small-print renders distorted `₹` into `¥`/`=`/`रे`/`R`/`I!`, or omitted digits. Deliberately left empty/unverified rather than guessing INR.
- **`product_name` (4 misses):** `LSX004`, `LSX005`, `LSX025`, `LSX035` — simulated `curve` drift mangled `Product:` (`[(700प्रटा:`, `Product 1 Sticks`, `Product ve Juice`, `Produc 1m Tea`).
- **`manufacture_date` / `use_by` (5 misses):** `LSX012` (`2027-03-z`), `LSX022` (`2 4-15` / `2027-04`), `LSX042` (`2 16-18` / `2027-06-`) — localized glare blowouts erased digits.
- **`net_quantity` (2 misses):** `LSX009` (`200 9` on glare), `LSX034` (`Net Quantity: 1` missing `L`).

### 3. Why `paddle_en` Scored 89.83% on `test` Yet Is NOT Default

On held-out `test`, `paddle_en` missed `6` fields (`LSX003 use_by`, `LSX007/028/049` missing `INR` currency symbol, `LSX045` truncated `"Dish Bar"` → `"Dish"` and dropped `mrp`). Across **all 50 products**, `paddle_en` produced **`9` false passes** (`6` dev, `2` cal, `1` test) and required **`4.0–5.2 GiB` RSS**, while `paddle_dev` produced **`80` false passes** (`42.71%` accuracy).

### 4. Absent & Conflicting Declaration Safety

- **Absent declarations (`missing_mrp`, `missing_dates`, `missing_quantity`):** **`8/8` correctly kept empty** (`0` invented values, `0` false passes) across **every** engine.
- **Conflicting declarations (`conflicting_mrp`, `conflicting_quantity`):** **`4/4` flagged/preserved** (`0` silent overwrites, `0` false passes) across **every** engine.
- **Evidence mapping:** **`259/259` (`100%`)** of extracted values on the live FastAPI run link to valid `region_ids` with normalized `[0..1]` bounding boxes.

### 5. Notable Unsolved Synthetic Artifact Limits

- `glare` blowouts that completely erase digits cannot be hallucinated back; they require retake prompts.
- `curve` simulation drops characters inside Tesseract line-segmentation; unwarping requires true geometric rectification or neural detectors.
- Remember: `LabelSure_Synthetic_v1` uses typeset text and repeating templates/brands across splits; real commercial photos will introduce foil reflections, folds, dot-matrix inkjet dates, and font diversity not captured here.
