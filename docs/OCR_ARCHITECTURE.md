# LabelSure OCR Architecture (Phase 4)

## Pipeline Overview

```text
Upload (JPEG/PNG)
  └─ backend/vision.py::prepare()
       EXIF orientation transpose, RGB flatten, user rotation (0/90/180/270),
       strict byte/pixel/frame/trailer validation, metadata stripping
  └─ backend/vision_multi.py::image_fingerprint()
       SHA-256 exact digest + 64-bit dHash near-duplicate fingerprint
  └─ backend/vision.py::recognize()
       1. Barcode/QR decoding (backend/vision_codes.py via zxing-cpp)
       2. Quality assessment (backend/vision_preprocess.py::assess_quality)
            interior Laplacian sharpness, brightness, dynamic range, specular glare
            patch ratio (excluding clean white cards), border stroke clipping, blank check
       3. Conditional preprocessing (preprocess_for_ocr)
            limit_long_edge_3000, optional upscale_2x on tiny crops, optional OpenCV
            4-corner perspective rectification, projection-profile deskew (>= 2 deg),
            gamma_lift (low_light), autocontrast (low_contrast), unsharp_mask (soft/blurry),
            median_denoise (glare AND sharpness < 350 only — never blurs crisp glyphs)
       4. Primary OCR engine (OCR_ENGINE=tesseract | paddle | hybrid)
            - tesseract: Tesseract 5.3.4 tessdata_fast 4.1.0 eng+hin PSM 6
            - paddle: PP-OCRv4 CPU via offline PADDLE_MODEL_DIR (en / devanagari rec dirs)
            - hybrid: primary engine + selective crop secondary pass on uncertain lines
       5. Targeted line re-recognition (_needs_recheck / _reconcile_candidate)
            - Triggered only for unparsed/low-confidence (<0.85) critical declarations,
              suspected unit glyphs (e.g. "250 6", "250 ६", "500 m1", "1 k9"),
              or Paddle en_dict ₹→F glyph mapping.
            - Uses clean padded/upscaled single-line crops (Tesseract --psm 7 or Paddle crop).
            - Compares parsed structure & numeric anchors — NEVER blind max raw confidence,
              NEVER blind character replacement. Conflicts are preserved for human review.
       6. Coordinate mapping (_map_to_full_box)
            Inverse deskew rotation + crop/scale normalization back to [0..1] full-panel space.
       7. Structured line output
            Preserves legacy keys (id, image_id, text, box, confidence) plus additive
            raw_text, normalized_text, polygon, script, engine, engine_version, recovery.
  └─ backend/vision_fields.py::extract()
       Conservative declaration parsing, unit/currency/date/multipack normalization,
       explicit-label expansion, conflict grouping across panels.
  └─ backend/vision_multi.py::analyze_panel_set()
       Duplicates, near-duplicates, quality ranking, missing-panel prompts,
       variant mismatch alert, best-evidence mapping.
  └─ backend/engine.py::evaluate()
       Deterministic rule evaluation (default threshold 0.85 unchanged).
       OCR confidence is strictly separate from legal compliance status.
```

## Engine Selection Rationale

Measured on this environment (4 vCPU, 15 GiB RAM, CPU-only Linux VM):
- **Default (`tesseract`)**: 45.3 MB peak RSS, 33/33 (100.0%) on `samples/`, 47/56 (83.9%) on Phase 4 synthetic regression suite, mean ~512–591 ms/image. Fits cleanly inside slim Docker containers.
- **Opt-in (`paddle`)**: ~2.7–2.8 GiB peak RSS. PP-OCRv4 `en` misses `₹` (`F 40.00`) and Devanagari; PP-OCRv4 `devanagari` reads `मूलदेशःभारत` cleanly but confuses `0`/`O` (`4O.OO`) and Devanagari zero (`12० g`). Not suitable as a single-model replacement for bilingual Indian packaging.
- **Opt-in (`hybrid`)**: Highest synthetic accuracy (33/33 on `samples/`, 48/56 = 85.7% on Phase 4 regression suite), mean ~547–891 ms/image, but retains ~2.7 GiB peak RSS because PaddlePaddle initializes in-process. Keep opt-in until dedicated ML worker sizing is allocated.

## Module Boundaries

| File | Responsibility |
|---|---|
| `backend/vision_preprocess.py` | Quality scoring, conditional transforms, deskew inverse mapping, optional OpenCV perspective |
| `backend/vision_multi.py` | Panel enum, SHA-256/dHash fingerprinting, duplicate/missing-panel/conflict analysis |
| `backend/vision.py` | Image validation, engine routing (`tesseract`/`paddle`/`hybrid`), targeted crop re-OCR |
| `backend/vision_fields.py` | Conservative declaration parsing, explicit-label expansion, confusion flagging |
| `backend/calibration.py` | `DEFAULT_THRESHOLD = 0.85`, per-field policy, CER/WER, guarded ECE metrics |
| `backend/dataset.py` | Manifest validation, product-ID + near-duplicate grouped splits, leakage checks |
| `benchmarks/ocr_benchmark.py` | Reproducible multi-engine evaluation emitting JSON, CSV, and Markdown |
