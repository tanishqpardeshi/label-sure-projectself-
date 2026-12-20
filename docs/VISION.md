# Evidence capture and local OCR

The default worker uses Tesseract 5 with the English and Hindi LSTM recognizers. It sends a PNG through standard input to the local binary and parses TSV output. No service key, per-scan download, camera metadata, uploaded filename or command from the label is involved. Install the Tesseract executable before running the local demo. The tested version was 5.5.0 on Linux.

## Models and licences

The two unmodified [tessdata_fast 4.1.0 files](https://github.com/tesseract-ocr/tessdata_fast/tree/4.1.0) are already in `backend/vision_models`. Their Apache 2.0 licence and provenance ship in [LICENSE](../backend/vision_models/LICENSE) and [NOTICE](../backend/vision_models/NOTICE). The same directory is copied into the worker image. This is the offline model cache. The explicit Tesseract data path avoids dependence on the system language packages.

If rebuilding the cache, fetch `eng.traineddata` and `hin.traineddata` from the linked release in a trusted build environment and verify the digests below before installing. The files can be checked offline with `sha256sum backend/vision_models/*.traineddata`.

| File | SHA-256 |
| --- | --- |
| eng.traineddata | `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2` |
| hin.traineddata | `4c73ffc59d497c186b19d1e90f5d721d678ea6b2e277b719bee4e2af12271825` |

The fixture artwork uses synthetic text and shapes. Generated images are included. To regenerate them, install Noto Sans, Noto Sans Devanagari, Liberation Sans and DejaVu Sans with a shaping-enabled Pillow build, then run `python samples/generate.py`. Different fonts or renderer versions may change OCR scores. Keep `samples/ground_truth.json` separately reviewed. The worker never reads this file.

## Recognizer contract

- `backend.vision.prepare` validates actual JPEG or PNG bytes, extension, single-frame structure, file size and decoded dimensions. Defaults are 10 MiB, 25 million pixels and at most 32,767 pixels per side. The application stores the original privately. The display copy follows EXIF orientation, then clockwise quarter turns. It strips metadata and flattens transparency against white.
- A crop applies to recognition and code decoding only. The full oriented image remains visible. A crop is expressed as fractions of that image in the order left, top, width, height. The worker records the crop and warns about limited coverage. Rescan the full panel if a label might be missing.
- `recognize` limits the longest OCR edge to 3,000 pixels, stretches contrast on low-range images and invokes Tesseract with page segmentation mode 6. Mixed English and Hindi use Tesseract's combined `eng+hin` word recognition. The model registry keeps unsupported Tamil, Telugu and Bengali recognizers disabled. A 30-second subprocess timeout or missing model causes a job error. A successful blank read yields zero lines.
- Each raw line retains an image ID, a unique region ID, the enclosing word rectangle on the full oriented image, and the minimum token confidence divided by 100. The region uses the same normalized coordinate convention as the crop. The OCR record stores the engine, model release, input dimensions and processing steps. The original image remains unchanged.
- `backend.vision_fields` parses label-specific candidates and validates quantities, currencies, dates and units. Devanagari digits are normalized while the original text stays in the linked line. Equivalent quantities, including 1 kg and 1,000 g, retain all evidence links and the lowest confidence. Conflicts keep distinct candidates and block a clean reading. An unrecognized currency, ambiguous date or damaged unit stays unresolved. A shelf-life interval cannot fill a calendar-date input. An absent field has no candidate and the rule engine reports the missing input when required.
- Confidence estimates OCR quality only. A score below the pinned rule threshold or an absent score requires review. The provisional default is 0.85 inclusive. An out-of-range score is a processing error. The threshold has no calibration on representative package photos.
- `backend.vision_codes` uses ZXing-C++ locally. It validates GTIN check digits for 8, 12, 13 and 14 digits and recognizes a narrow GS1 Digital Link form under `https://id.gs1.org/01/`. It never follows a URL. The single synthetic test entry associates GTIN 09506000134352 with Potato Chips, 150 g. Cross-checking requires a unique, reliable printed candidate at the prototype threshold. The result records the fixture source and lookup time. Reading a valid code or matching this sandbox entry cannot verify identity. No official catalogue is connected.

### Optional PaddleOCR worker

The independent adapter contract test uses a local stand-in for the dependency. **The Paddle runtime, models and output quality remain unverified.** Keep `OCR_ENGINE=tesseract` for the tested path. To evaluate the adapter, provision a separate CPU worker environment with the application dependencies, `paddleocr==2.10.0`, `paddlepaddle==2.6.2` and compatible NumPy 1.x. Resolve, pin and test the optional transitive dependencies in that environment before deployment. Use trusted upstream inference model bundles and review their licences and checksums. Provide local `det`, `rec` and `cls` directories under `PADDLE_MODEL_DIR` for PP-OCRv4 detection, English recognition and the mobile angle classifier. Each directory needs the extracted inference graph and parameters. Set `OCR_ENGINE=paddle` consistently in API and worker processes. This experimental path is English only. Missing dependencies or model files cause a processing error. No fallback changes engines during a job.

## Evidence checks

Run `python -m pytest -q tests/test_vision.py` for deterministic validation, decimal and date parsing, entity grouping, conflicts and unsupported engines. Run `python -m pytest -q tests/test_vision_ocr.py` for real OCR, localized readings, coordinate mapping after rotation and cropping, blank panels, timeout behavior, code decoding and the optional adapter contract. The two files produced 53 and 19 passing tests respectively on the local Linux worker.

| Fixture selection | Expected observation |
| --- | --- |
| front.png + back.png | 120 g, ₹40.00 and ₹0.33/g on linked panels. Three illustrative checks pass. |
| zero.png + back.png | Printed 0 g fails the positive-quantity check. |
| front.png + warning.png | The use-by date precedes manufacture. |
| front.png + back.png + conflict.png | ₹40.00 and ₹45.00 remain visible as conflicting readings. |
| mixed.png | Hindi १२० ग्राम and भारत plus English MRP. All three normalized values matched. |
| mixed_line.png | Hindi label with Latin digits and unit on the same line. Both normalized values matched. The quantity confidence of about 0.336 still triggers review. |
| front.png + mismatch.png or ean.png | Both the QR and EAN forms point to the 150 g fixture and disagree with the 120 g print. |
| unknown.png | The URL is text. No catalogue entry is found. |
| blank.png | No readable evidence. All affected checks need review. |
| crackers.jpg | In the measured run, the recognizer confused the unit g with 6. The quantity remained unresolved. |

## Synthetic benchmark

Run `python benchmark.py` from the project root. The command starts an isolated temporary SQLite database with private files, signs into the application with FastAPI TestClient, uploads real fixture bytes, submits each job and consumes the queue synchronously. Each report is read through the authenticated detail endpoint. Temporary data is removed on exit. The run uses six input groups, each repeated five times. It measures local API and worker time, excluding external network transfer, a production queue's waiting time, PDF generation and browser rendering.

The observed environment was an AMD EPYC 7763 64-Core Processor with a two-CPU cgroup quota, Python 3.12.14, Tesseract 5.5.0 and the bundled English and Hindi models. The nearest-rank p95 and maximum were measured with a monotonic clock.

| Measure | Observations | p95 | Maximum | Provisional target |
| --- | ---: | ---: | ---: | ---: |
| Multipart image request including validation and storage | 60 | 95.65 ms | 138.38 ms | 5 s |
| Submit through synchronous worker completion | 30 | 1,782.69 ms | 1,964.32 ms | 60 s |
| Saved analysis including report JSON | 30 | 38.21 ms | 62.89 ms | 3 s |

All 30 analyses reached a saved report. Outcomes were 5 Pass, 5 Fail, 5 Warning and 15 Unverified under the illustrative checks. Completion includes reports that require human review.

The exact-match test requires the normalized value, unit and source image link to match the separately keyed label. Every repeat must match for a unique image-field pair to count. Reusing an image does not increase its denominator. These figures cover only eight synthetic images from the development fixtures. The test set was not independently collected or blinded. Additional independent field photography and annotation are needed before estimating operational accuracy.

| Field | Exact / labelled | Errors |
| --- | ---: | --- |
| Product name | 3 / 3 | 0 |
| Net quantity | 4 / 5 | 1. The crackers image lost the unit in all five repetitions. |
| MRP | 6 / 6 | 0 |
| Unit price | 2 / 2 | 0 |
| Manufacture date | 3 / 3 | 0 |
| Use-by date | 3 / 3 | 0 |
| Batch | 3 / 3 | 0 |
| Origin | 3 / 3 | 0 |
| Manufacturer | 1 / 1 | 0 |
| Manufacturer address | 1 / 1 | 0 |
| Consumer contact | 1 / 1 | 0 |
| Ingredients | 1 / 1 | 0 |
| FSSAI text | 1 / 1 | 0 |
| **Total** | **32 / 33** | **1** |

The 28 English-only image fields yielded 27 matches. The two mixed-language images yielded 5 matches across 5 fields, including two English MRP readings. Three Devanagari or mixed-script declarations were present. This sample is too small to compare language performance. Secondary fields such as importer and packing declarations have deterministic parser tests only. Untested fonts, curved surfaces, multiple text columns, glare, multilingual line breaks and missing declaration labels can reduce coverage. Capture additional panels, rotate or focus the crop, and inspect the linked evidence before accepting a correction.
