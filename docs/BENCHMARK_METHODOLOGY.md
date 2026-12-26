# LabelSure Benchmark Methodology (Phase 6.1)

Implementation: [`benchmarks/metrology_metrics.py`](../benchmarks/metrology_metrics.py), [`benchmarks/metrology.py`](../benchmarks/metrology.py), and [`backend/dataset.py`](../backend/dataset.py).

## Why Phase 6.1 Separated the Metrics

Prior `compare()` mixed OCR string matching with `PASS`/`UNVERIFIED` regulatory labels, could report meaningless `false_fail` counts without compliance ground truth, and read process-wide `ru_maxrss` across multiple engines in one interpreter (retaining earlier engines' memory peaks).

## Five Independent Metric Groups

### 1. Detection Metrics (`evaluate_detection_metrics`)
- Exact convex-polygon **OBB IoU** (`Sutherland-Hodgman` clipping + shoelace area) supporting both `obb_norm_8` and `xywh_norm_4`.
- Reports `precision` (at IoU `0.50`), `recall`, `map50`, `map50_95` (IoU `0.50:0.05:0.95`), `mean_obb_iou`, and per-class breakdown.

### 2. Raw OCR Metrics (`evaluate_ocr_metrics`)
- Evaluated strictly against human-verified `ocr_transcripts` (raw printed text — **not** normalized values or compliance statuses).
- Reports `cer` (Character Error Rate), `wer` (Word Error Rate), `exact_transcription_match`, and `by_language` breakdown.

### 3. Field Extraction Metrics (`evaluate_field_metrics`)
- Evaluated against canonical `normalized_fields` (`value` + `unit`).
- Reports `precision`, `recall`, `f1`, `exact_normalized_match`, `unit_accuracy`, and `unverified_rate` (values empty, flagged with `issue`, or below `confidence_threshold=0.85`).

### 4. Compliance Metrics (`evaluate_compliance_metrics`)
- Evaluated **only** when independently reviewed `expected_status` and `predicted_status` are supplied.
- Reports `true_pass`, `true_fail`, `false_pass`, `false_fail`, `warning`, `unverified`, and `not_applicable`.
- Returns **`{"status": "NOT_EVALUATED", ...: null}`** whenever reviewed compliance expectations are absent.

### 5. Performance Metrics (`run_engine_isolated` + `summarize_performance`)
- Executes each engine adapter (`module.path:factory`) in a **fresh Python subprocess** so `peak_rss_mb` (`ru_maxrss`, handling KiB on Linux and bytes on macOS) is strictly isolated per engine.
- Reports `init_time_s`, `wall_s`, `cpu_s`, `median_latency_s`, `p95_latency_s`, `peak_rss_mb`, and `isolated_subprocess` (`true` for subprocess runs, `false` for in-process `compare()`).

## Input Validation Gates (`validate_ground_truth_record` / `load_ground_truth_records`)

Before any evaluation runs, the loader rejects:
- Unauthorized records (`image_rights.authorized != true`)
- Unverified OCR transcripts (`verified_by_human != true`)
- Frozen test splits (`split_lock.split == "test"` and `frozen == true` unless `allow_frozen_test=true`)
- Malformed, out-of-bounds, degenerate, or self-intersecting polygons
- Missing required layers or malformed compliance expectations
