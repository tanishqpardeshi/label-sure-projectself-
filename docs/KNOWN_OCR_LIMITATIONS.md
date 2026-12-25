# Known OCR & Validation Limitations (Phase 4.5)

1. **Zero real commercial product photographs evaluated (`real_world_count=0`).** All measured benchmarks (`samples/`, `synthetic_phase4/`, `LabelSure_Synthetic_v1`, `LabelSure_Challenge_v2`/`v2b`) are synthetic renders. Real-world accuracy on glossy foils, curved pouches, creases, hand-held shadows, and dot-matrix inkjet dates remains **UNVERIFIED**.
2. **PaddleOCR dictionaries lack `₹` and `devanagari_dict.txt` conflates digits.** Verified directly: `en_dict.txt` (63), `devanagari_dict.txt` (167), and `hi_dict.txt` (162) all have `has_rupee=False`. `devanagari_dict.txt` contains `0`, `O`, and `०` together, causing `42.71%` accuracy / `80` FP standalone.
3. **PaddlePaddle memory footprint (mitigated for `hybrid`).** Full PP-OCRv4 detection+classification uses `4.1–5.2 GiB` RSS; Phase 4.5 rec-only crop fallback (`det=False, cls=False`) reduced `hybrid` peak RSS to **`521–928 MB`** (~82% reduction). Slim default `tesseract` uses **`35–47 MB`**.
4. **Missing-glyph fonts render tofu boxes (`LabelSure_Challenge_v2`).** Fonts without `₹` (`Liberation*`) or Latin `m`/`L` (`NotoSansDevanagari`) produce `[1`/`||`/`[]`/`O0` boxes; the NCC verifier correctly rejects them (`0` false passes) rather than guessing `₹`.
5. **Horizontal column bleed on boxed top-right MRP layouts (`CHV003`, `CHV015`).** When a boxed MRP sits on the same y-row as `Use By:`, Tesseract merges `(Inclusive of all taxes)` onto the date line, preventing clean ISO date parsing (`Unverified`).
6. **CamelCase double-letter artifact (`CHV006`, `CHV015`).** Minor `MeadowpPure` / `AlpenkKraft` artifacts on serif/sans fonts stay **Unverified** (`incorrect_unverified`, `0` false passes).
7. **Unrecovered `INR` crops (`LSX009`, `LSX039`, `LSX019`) & rotated/2-line integer MRP (`CHV004`, `CHV014`).** Crops where Tesseract drops `N`/`R` or truncates digits remain safely unverified rather than guessed.
8. **High-contrast glare blowout (`p4_glare.png`).** Tesseract returned `0` lines on the synthetic dark-gray glare card (`0/3`), whereas PaddleOCR `en` read `3/3`.
9. **`"Product: Imported Pasta"` label boundary collision & `nutrition_serving_size` outside `_CRITICAL_KEYS`.** Still open for future delimiter-aware refinement.
10. **Indic scripts beyond Hindi/Devanagari.** Tamil (`tam`), Bengali (`ben`), and Telugu (`tel`) remain marked `available: False` in `backend/vision.py::SCRIPTS`.
11. **Confidence remains uncalibrated on real photos.** `MIN_CALIBRATION_SAMPLES = 30` real labelled samples per split have not yet been collected (`t=0.85` validated on synthetic `calibration` split where `t=0.80` had `fp=1` and `t=0.85` had `fp=0`).
12. **Legal review still `0/45` approved.** `R-01` through `R-13` remain inactive; demo checks remain illustrative only.
