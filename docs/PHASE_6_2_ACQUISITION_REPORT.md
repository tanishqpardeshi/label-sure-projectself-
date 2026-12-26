# Phase 6.2 — Open Dataset Acquisition & Pre-Annotation Report

Executed **2026-12-26** on branch `feature/phase-6-2-open-dataset-acquisition` (branched from merged `main` @ `9f4decfc185739dd048b23e01dd96ea30e940d76` after PR #6 merge).

All raw images, downloaded catalogues, and generated JSON manifests live strictly outside Git inside `.local/open_datasets/`. No YOLO training, statutory rule activation, or production OCR default changes were made.

## 1. Pipeline Implemented

- **[`benchmarks/open_acquisition.py`](../benchmarks/open_acquisition.py)**:
  - **Licence gate (`check_license_allowed`)**: allowlists `ODbL-1.0`, `DbCL-1.0`, `CC-BY-SA-3.0`, `CC-BY-4.0`, `CC0-1.0`; rejects `UNRESOLVED_IMAGE_RIGHTS` (`hf_legal_metrology`) unless `audit_only=True`.
  - **Resumable HTTP client (`ResumableFetcher`)**: polite rate pacing, `Range: bytes=<offset>-` `.part` resume, HTTP `416` recovery, `429`/`5xx` exponential backoff honoring `Retry-After`, SHA-256 verification, per-file and total byte caps, failure log, and local caching.
  - **`PackSenseAdapter`**: pinned Hugging Face download of `india_products.csv` (`dd615fb15e86007f99c73b70d9ed5e3628d67250`, SHA-256 `8e1fc5fbca1618659acf7a26baa22bbabc6c6b6772a03ec04dbf2e830cfeaa70`), deterministic GS1 `890*` Indian product filtering.
  - **`OpenFoodFactsS3Adapter`**: anonymous AWS Open Data S3 `list-type=2` (`openfoodfacts-images.s3.eu-west-3.amazonaws.com`) skipping `.100.jpg`/`.200.jpg` thumbnails, exact panel mapping via `product/{barcode}.json` `images.<role>.imgid`, JPEG/PNG integrity checks (`PIL.verify` + `load`), and quality scoring via existing [`backend/vision_preprocess.py`](../backend/vision_preprocess.py).
  - **Cross-dataset deduplication (`analyze_cross_dataset_overlaps`)**: SHA-256, `dHash <= 6`, and canonical GTIN across acquired images and against `.local/hf_legal_metrology/_cleaned_split_v1.json`.
  - **OCR pre-annotation (`preannotate_image`)**: reuses existing [`backend/vision.py`](../backend/vision.py) (`tesseract eng+hin`, optional in-memory `max_ocr_side=1600`, originals untouched on disk), `4`-worker `ThreadPoolExecutor`, resumable JSONL cache (`_preannotations_cache.jsonl`), and stamps **every** output `PENDING_HUMAN_VERIFICATION` (`approved_as_ground_truth: false`).
  - **Leak-free evaluation manifest (`build_evaluation_manifest`)**: union-find clustering by canonical GTIN, SHA-256, and `dHash <= 6` into `dev`/`calibration`/`test` (`test` frozen & excluded from tuning; `modality: public_web_images`; separate from future smartphone validation).
- **[`tests/test_open_acquisition.py`](../tests/test_open_acquisition.py)**: `9/9` unit tests covering licence rejection, S3 XML selection, resumable `.part` downloads, cache hits, checksum mismatch, `429`/`503` backoff, storage caps, `416` recovery, corrupt images, PackSense filtering, `imgid` panel mapping, cross-dataset overlaps, coverage metadata separation, disagreement priority, and leak-free manifest isolation.

## 2. Live Pilot Results (PackSense India → Open Food Facts AWS S3)

| Metric | Value | Notes |
|---|---|---|
| PackSense `india_products.csv` rows | `25,894` | `5,824,109` bytes, SHA-256 verified |
| Indian GS1 `890*` rows | `20,387` | `18,413` eligible (`confirmed_exists: 12`, `present_in_snapshot: 25,744`; `138` unverified excluded) |
| Candidate products checked | `50` | Bounded pilot; `49/50` (`98%`) returned S3 images |
| Images downloaded | `149` | `~231 MiB` total (`0` rejected, `0` download failures; below `250 MiB` cap) |
| Usable images (quality gate) | **`132` (`88.6%`)** | `17` unusable (`low_resolution: 11`, `blurry: 6`) |
| Multi-image products | `42 / 49` | Up to `4` distinct panel photos per product |
| Quality issue flags (non-exclusive) | `slightly_soft: 20`, `partial_label: 16`, `low_resolution: 11`, `blurry: 6`, `low_contrast: 6`, `low_light: 5` | Computed by `backend.vision_preprocess.assess_quality` |
| Panel distribution (`imgid`) | `Back: 60`, `Front: 46`, `Unknown: 38`, `Side: 5` | Mapped via OFF `images.<role>.imgid` |
| Decoded barcodes (`zxingcpp`) | `17 / 132` | Live decode on usable public panel images |
| OCR pre-annotations generated | `132 / 132` | **`0` approved as ground truth** (`100%` `PENDING_HUMAN_VERIFICATION`) |
| Script classification (raw OCR) | `mixed: 122`, `en: 7`, `unknown: 3` | Noisy `eng+hin` reads emit stray Devanagari glyphs on English-only packs |
| OCR latency (`max_ocr_side=1600`) | mean `8,750.3 ms`, median `7,298.2 ms`, p95 `21,583.6 ms`, max `28,681.5 ms` | Min `1,157.4 ms`; single `3007×4096` photo exceeded `30s` before resize |

> **Target vs Actual:** The 50-product pilot yielded `132` usable panel images (`18` shy of the `150` usable-image target). The pipeline supports expanding `--max-products` (e.g. `100`–`500`) whenever additional compute/storage budget is approved for longer OCR pre-annotation runs.

## 3. Cross-Dataset Deduplication & Leakage Analysis

| Check | Result |
|---|---|
| Within-pilot exact SHA-256 duplicates | `0` groups |
| Within-pilot near-duplicates (`dHash <= 6`) | `1` pair (`off-8901018018259-2` ↔ `off-8901018018259-4`, same product, `distance=3`; grouped) |
| Cross-dataset vs `.local/hf_legal_metrology/` (`794` images) — exact SHA-256 | `0` overlaps |
| Cross-dataset vs `.local/hf_legal_metrology/` — canonical GTIN | `0` overlaps |
| Cross-dataset vs `.local/hf_legal_metrology/` — `dHash <= 6` | `3` borderline pairs (`distance=6`, queued for human inspection; do not assume independence without visual check) |

All PackSense, OFF S3, OFF Nutrition Table Detection, and Keetly OFF rows share `independence_group: "openfoodfacts_ecosystem"`.

## 4. Product-Grouped Evaluation Manifest (`_eval_manifest_v1.json`)

| Split | Products | Usable Images | Frozen | Modality |
|---|---:|---:|---|---|
| `dev` | `20` | `63` | No | `public_web_images` |
| `calibration` | `10` | `25` | No | `public_web_images` |
| `test` | `19` | `44` | **Yes (`exclude_from_tuning: true`)** | `public_web_images` |
| **Total** | **`49`** | **`132`** (`49` clusters) | — | Separate from smartphone validation |

Cross-split leak verification: `canonical_gtin_cross_split = 0`, `sha256_cross_split = 0`, `near_dup_le6_cross_split = 0` (`leak_free = true`).

## 5. Key Engineering Findings

1. **Real-world OCR latency gap**: Synthetic cards averaged `~2.9s` for a 3-image scan; real dense packaging photos averaged `8.75s` **per image** (p95 `21.6s`) even resized to `1600px`, driven by dozens of noisy lines firing uncapped subprocess Tesseract rechecks in `backend/vision.py`. Capping or prioritizing line rechecks is a high-value optimization for a future phase (after human ground truth exists to guard accuracy!).
2. **Real-world OCR text noise**: Sample pre-annotations contain realistic distortion (e.g. `"NOODLES (80. ny Refined"`, `"Refined Wheat Flow (Maia) Edt"`, `"1 Pack (200 mi) ]"`). Machine outputs MUST remain `PENDING_HUMAN_VERIFICATION`.
3. **OFF API search wall vs AWS Open Data S3**: `world.openfoodfacts.org/api/v2/search` returned HTTP `503` (account-gated). Combining pinned PackSense India CSV (`5.8 MB`) with anonymous AWS Open Data S3 listing/GET cleanly acquired real Indian `890*` packaging photos with zero access bypasses.
4. **No PaddleOCR / dual-engine comparison executed in this batch**: Single-engine Tesseract `eng+hin` pre-annotation was used; cross-engine disagreement ranking (`compare_preannotations`) is implemented and unit-tested, awaiting optional `.venv-paddle` batch run on a human-verified subset.

## 6. Verification Executed (2026-12-26)

| Check | Result |
|---|---|
| `npm run check` (`tsc` frontend + server) | **PASS** |
| `npm run lint` | **PASS** |
| `npm run build` | **PASS** (`6.58s`) |
| `npm test` | **`24/24` PASS** (`33/33` real OCR samples, `0/8` guessed values, `15/15` fixtures) |
| `ruff check backend tests benchmarks` | **PASS** |
| `python -m pytest -q` | **`266/266` PASS** (`2` existing `httpx2` deprecation warnings; up from `257`) |
| `tests/node/browser_suite.py` | **PASS** (`3/3` + 5-page PDF) |
| `tests/node/pilot_browser.py` | **PASS** |
| `tests/node/review_browser.py` | **PASS** |
| `tests/node/benchmark.py` | **`30/30` completed (`6×5`), `120/120` peer denials** (`upload p95=1.479s`, `processing p95=2.604s`, `report p95=0.193s`) |
| `tests/node/confidentiality.py` | Verified separately after doc updates (see PR #7 check / final report) |

## 7. Remaining Blockers & Restrictions Honoured

- **Human verification pending**: `0/132` public-web pre-annotations verified by a human (`0/50` human-verified independent real products).
- **Legal approval**: `0/45` approved/active in [`LEGAL_REVIEW.csv`](LEGAL_REVIEW.csv); all `13/13` draft rules inactive.
- **No YOLO training**, **no production OCR default change**, **no raw images committed**, **no compliance inference from OFF metadata**.
