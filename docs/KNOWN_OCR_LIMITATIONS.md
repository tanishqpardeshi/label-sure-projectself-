# Known OCR & Validation Limitations (Phase 4)

1. **Zero real commercial product photographs evaluated (`real_world_count=0`).** All measured benchmarks to date come from synthetic renders (`samples/` and `.local/benchmarks/synthetic_phase4/`). Real-world accuracy on glossy foils, curved pouches, creases, hand-held shadows, and dot-matrix inkjet dates remains **UNVERIFIED**.
2. **PaddleOCR `en` misses Indian Rupee (`₹`) glyph.** PP-OCRv4 `en_dict` emits `F 40.00` (`back.png`, `warning.png`) or `3100.00` (`p4_price_100.png`) and drops Devanagari text entirely.
3. **PaddleOCR `devanagari` confuses Latin digits with letters/Devanagari digits.** Reads `MRP: Rs. 4O.OO` (letter `O`) and `12० g` (Devanagari zero) with high raw confidence (`>0.82–0.91`), causing `7` false passes on `samples/` when used standalone.
4. **PaddlePaddle memory footprint.** Initializing PP-OCRv4 in Python consumes ~`2.7–2.8 GiB` RSS (vs `45.3 MB` for Tesseract). Keep `OCR_ENGINE=tesseract` as the slim default; allocate dedicated RAM before enabling `OCR_ENGINE=hybrid` or `OCR_ENGINE=paddle`.
5. **High-contrast glare blowout (`p4_glare.png`).** Tesseract returned `0` lines on the synthetic dark-gray glare card (`0/3`), whereas PaddleOCR `en` read `3/3`.
6. **Tight `₹100.00` rendering without space (`p4_price_100.png`).** Tesseract read `₹100.00` at low confidence (`0.2054`) missing currency; `O0I1B8` batch remained `Unverified` at `0.5919` (safer than baseline's `001188` false pass at `0.8961`).
7. **Devanagari font fallback in synthetic `p4_hindi_dev.png`.** `NotoSansDevanagari-Regular.ttf` lacks Latin glyphs, preventing `MRP: Rs. 40.00` rendering in that single synthetic test card.
8. **`"Product: Imported Pasta"` label boundary collision.** The substring `Imported` inside the product name triggers the `import_date` label regex in `backend/vision_fields.py`. Scheduled for delimiter-aware label matching in the next pass.
9. **`nutrition_serving_size` outside `_CRITICAL_KEYS`.** `p4_explicit_meta.png` read `Serving size: 30 g` as `30 6` without triggering targeted crop re-OCR.
10. **Indic scripts beyond Hindi/Devanagari.** Tamil (`tam`), Bengali (`ben`), and Telugu (`tel`) remain marked `available: False` in `backend/vision.py::SCRIPTS`.
11. **Confidence remains uncalibrated.** `MIN_CALIBRATION_SAMPLES = 30` real labelled samples per evaluation split have not yet been collected.
12. **Legal review still `0/45` approved.** `R-01` through `R-13` remain inactive; demo checks remain illustrative only.
