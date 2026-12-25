# Phase 4 Benchmark Reconciliation

**Date:** December 25, 2026  
**Branch:** `feature/phase-4-5-ocr-optimization`  
**Canonical scorer:** [`benchmarks/score_synthetic_v1.py`](../benchmarks/score_synthetic_v1.py)

## 1. Reported Discrepancy

An independent comparison between `datasets/synthetic/LabelSure_Synthetic_v1/ground_truth.json` and the committed Phase 4 `docs/OCR_RESULTS.csv` surfaced three discrepancies on the Phase 4 FastAPI run (`3bd4903`):

| Metric | Phase 4 Markdown / JSON (`score.py`) | Independent CSV Check (`cands[0]`) | Canonical Scorer (`select_primary_candidate`) |
|---|---:|---:|---:|
| Combined overall (`50` SKUs) | `257/288` (`89.24%`) | `258/288` (`89.58%`) | **`260/288` (`90.28%`)** |
| `test` split (`10` SKUs) | `51/59` (`86.44%`) | `52/59` (`88.14%`) | **`53/59` (`89.83%`)** |
| `batch` (`50` SKUs) | `49/50` (`98.00%`) | `50/50` (`100.00%`) | **`50/50` (`100.00%`)** |

## 2. Confirmed Root Cause

1. The unmodified dataset scorer `datasets/synthetic/LabelSure_Synthetic_v1/score.py` builds a dictionary via `{f['key']: f for f in fields}` (**last-write-wins**, picking `cands[-1]`).
2. The Phase 4 wrapper `benchmarks/score_synthetic_v1.py` populated CSV rows using `cands[0]` (**first candidate**) while importing `exact_fields` totals from `score.py`.
3. Whenever two panels extracted different candidates for the same field key (all flagged as conflicting / **Unverified**, `0` false passes), `cands[0]`, `cands[-1]`, and canonical non-empty ranking differed.

### Exact Disagreements on Phase 4 FastAPI Snapshots (`3bd4903`)

| Split | SKU | Field | Expected | Candidates `(value, unit, conf)` | `cands[0]` (old CSV) | `cands[-1]` (`score.py`) | Canonical | Bucket |
|---|---|---|---|---|---|---|---|---|
| `development` | `LSX009` | `net_quantity` | `["200", "g"]` | `('200','g',0.9198)`, `('','',0.8546)` | `200 g` ✓ | `''` ✗ | `200 g` ✓ | `correct_unverified` |
| `development` | `LSX025` | `net_quantity` | `["500", "mL"]` | `('','',0.5186)`, `('500','mL',0.9614)` | `''` ✗ | `500 mL` ✓ | `500 mL` ✓ | `correct_unverified` |
| `test` | `LSX003` | `batch` | `"LX3127"` | `('LX3127','',0.7902)`, `('','',0.4200)` | `LX3127` ✓ | `''` ✗ | `LX3127` ✓ | `correct_unverified` |
| `test` | `LSX045` | `net_quantity` | `["250", "g"]` | `('','',0.8623)`, `('250','g',0.8804)` | `''` ✗ | `250 g` ✓ | `250 g` ✓ | `correct_unverified` |
| `test` | `LSX049` | `net_quantity` | `["250", "g"]` | `('250','g',0.9118)`, `('','',0.9594)` | `250 g` ✓ | `''` ✗ | `250 g` ✓ | `correct_unverified` |

On `development`, `LSX009` and `LSX025` cancelled each other (`151/170` in both old CSV and `score.py`). On `test`, `LSX003` (`batch`) and `LSX049` vs `LSX045` gave `52/59` (`cands[0]`) vs `51/59` (`score.py`). None of these fields were auto-accepted (`false_pass = 0`).

### Root Cause of `LSX003` Secondary Candidate

On `LSX003`, cand 0 parsed `LX3127` (`conf=0.7902`, below `0.85`). Cand 1 had raw OCR `'Batch: 1231 27'` (`conf=0.4200`); crop re-OCR read `'Batch: LX3127'` (`0.8975`), which Phase 4 rejected because `_numeric_anchors` compared `['1231', '27']` against `['3127']`. Phase 4.5 adds conservative space-split batch recovery (identical compact length, matching trailing 2+ digits, capped at `0.84` so human review remains mandatory).

## 3. Canonical Solution

[`benchmarks/score_synthetic_v1.py`](../benchmarks/score_synthetic_v1.py) now serves as the single source of truth for JSON, CSV, and Markdown outputs:

- Deterministic `select_primary_candidate(cands)` (never inspects ground truth: prefers non-empty parsed value, then clean non-conflict issue, then highest confidence).
- Mutually exclusive outcome buckets: `correct_verified`, `correct_unverified`, `incorrect_accepted` (false pass), `incorrect_unverified`, `missing`.
- Tracks `raw_ocr_exact_fields`, `conflicting_count`, `automated_acceptance_coverage_pct`, and `legacy_score_py_exact`.
- Built-in `_assert_consistency()` checks that JSON, CSV, buckets, `per_field`, and `per_category` agree exactly before finishing.

Verification on [`OCR_RESULTS.json`](OCR_RESULTS.json) and [`OCR_RESULTS.csv`](OCR_RESULTS.csv): **`16` runs, `1,852` CSV rows verified with `0` discrepancies**. Regression coverage: `test_canonical_scorer_reconciles_multi_candidate_conflict_and_buckets` in [`tests/test_phase4_5_ocr.py`](../tests/test_phase4_5_ocr.py).

## 4. Reconciled Phase 4 Baseline vs Phase 4.5 Frozen (`SYNTHETIC`)

| Run | Split | Raw OCR | Normalized Exact | Correct & Verified | Correct & Unverified | False Pass | Incorrect Unv. | Missing | Conflict | Auto Accept Cov. | Legacy `score.py` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Phase 4 FastAPI (`3bd4903`) | `development` | 150/170 | 152/170 (89.41%) | 139 | 13 | 0 | 0 | 18 | 4 | 81.76% | 151/170 |
| Phase 4 FastAPI (`3bd4903`) | `calibration` | 54/59 | 55/59 (93.22%) | 52 | 3 | 0 | 1 | 3 | 0 | 88.14% | 55/59 |
| Phase 4 FastAPI (`3bd4903`) | `test` | 51/59 | 53/59 (89.83%) | 49 | 4 | 0 | 0 | 6 | 4 | 83.05% | 51/59 |
| **Phase 4.5 FastAPI (`61267ce`)** | `development` | 150/170 | **158/170 (92.94%)** | 139 | 19 | **0** | **0** | 12 | 4 | 81.76% | 157/170 |
| **Phase 4.5 FastAPI (`61267ce`)** | `calibration` | 54/59 | **56/59 (94.92%)** | 52 | 4 | **0** | **0** | 3 | 0 | 88.14% | 56/59 |
| **Phase 4.5 FastAPI (`61267ce`)** | `test` | 51/59 | **55/59 (93.22%)** | 50 | 5 | **0** | **0** | 4 | 3 | 84.75% | 54/59 |

> Note: `LabelSure_Synthetic_v1` `test` was previously examined during Phase 4; fresh independent held-out validation is reported separately on `LabelSure_Challenge_v2b`.
