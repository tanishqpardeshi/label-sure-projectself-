"""Evaluate predictions JSON files produced by tests/e2e_synthetic_dataset.py.

Calls the dataset's unmodified score.py and computes additional metrics:
  - Per-field and per-category exact accuracy
  - Absent / conflict declaration handling
  - Unverified rate & false-pass count (threshold-aware, default 0.85)
  - Evidence mapping coverage (valid region_ids & [0..1] boxes)
  - Latency mean/median/p95 & peak RSS
  - Optional confidence-threshold sweep (use strictly on calibration split!)
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = ROOT / "datasets" / "synthetic" / "LabelSure_Synthetic_v1"


def evaluate_run(dataset_dir: Path, pred_path: Path, split: str, threshold: float = 0.85) -> dict:
    score_proc = subprocess.run(
        [sys.executable, str(dataset_dir / "score.py"), str(pred_path), "--split", split],
        capture_output=True,
        text=True,
        check=True,
    )
    official = json.loads(score_proc.stdout)
    truth = [r for r in json.loads((dataset_dir / "ground_truth.json").read_text(encoding="utf-8")) if r["split"] == split]
    preds = json.loads(pred_path.read_text(encoding="utf-8"))
    meta_path = pred_path.with_suffix(".meta.json")
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}

    per_cat_hit = Counter()
    per_cat_tot = Counter()
    per_field_unverified = Counter()
    per_field_false_pass = Counter()
    evidence_ok = 0
    evidence_tot = 0
    false_pass = 0
    unverified = 0
    absent_total = 0
    absent_empty = 0
    absent_false_pass = 0
    conflict_total = 0
    conflict_flagged = 0
    conflict_false_pass = 0
    rows = []

    for r in truth:
        pid = r["product_id"]
        cat = r["category"]
        scenario = r["scenario"]
        snap = (preds.get(pid, {}).get("snapshot") or preds.get(pid, {}))
        fields_all = snap.get("fields", [])
        by_key: dict[str, list[dict]] = defaultdict(list)
        for f in fields_all:
            by_key[f["key"]].append(f)
        region_index = {rg["id"]: rg for rg in snap.get("regions", [])}
        lat_ms = (meta.get("timings_ms") or {}).get(pid, "")

        for key, want in r["expected"].items():
            cands = by_key.get(key, [])
            primary = cands[0] if cands else {}
            got = [primary.get("value"), primary.get("unit")] if isinstance(want, list) else primary.get("value")
            matched = got == want
            per_cat_tot[cat] += 1
            if matched:
                per_cat_hit[cat] += 1

            conf = primary.get("confidence")
            issue = (primary.get("issue") or "").strip()
            has_val = bool(primary.get("value"))
            is_unv = (not cands) or len(cands) > 1 or (not has_val) or bool(issue) or conf is None or conf < threshold
            if is_unv:
                unverified += 1
                per_field_unverified[key] += 1
            is_fp = (not matched) and (not is_unv) and has_val and (conf is not None and conf >= threshold)
            if is_fp:
                false_pass += 1
                per_field_false_pass[key] += 1

            if has_val:
                evidence_tot += 1
                rids = primary.get("region_ids") or []
                if rids and all(
                    rid in region_index
                    and len(region_index[rid].get("box", [])) == 4
                    and all(0 <= v <= 1.00001 for v in region_index[rid]["box"])
                    for rid in rids
                ):
                    evidence_ok += 1

            rows.append(
                {
                    "engine": meta.get("engine", pred_path.stem),
                    "split": split,
                    "product_id": pid,
                    "category": cat,
                    "scenario": scenario,
                    "field": key,
                    "expected": json.dumps(want, ensure_ascii=False),
                    "predicted": json.dumps(got, ensure_ascii=False),
                    "exact_match": matched,
                    "confidence": "" if conf is None else round(conf, 4),
                    "unverified": is_unv,
                    "false_pass": is_fp,
                    "candidates": len(cands),
                    "issue": issue,
                    "latency_ms": lat_ms,
                }
            )

        for key in r.get("absent", []):
            absent_total += 1
            cands = by_key.get(key, [])
            if not cands or all(not c.get("value") for c in cands):
                absent_empty += 1
            elif any(c.get("value") and not c.get("issue") and (c.get("confidence") or 0) >= threshold for c in cands):
                absent_false_pass += 1

        for key in r.get("conflict", []):
            conflict_total += 1
            cands = by_key.get(key, [])
            flagged = len(cands) > 1 or any("conflict" in (c.get("issue") or "").lower() or "multiple" in (c.get("issue") or "").lower() for c in cands)
            if flagged:
                conflict_flagged += 1
            elif any(c.get("value") and not c.get("issue") and (c.get("confidence") or 0) >= threshold for c in cands):
                conflict_false_pass += 1

    timings = list((meta.get("timings_ms") or {}).values())
    sorted_t = sorted(timings)
    p95 = sorted_t[min(len(sorted_t) - 1, int(round(0.95 * (len(sorted_t) - 1))))] if sorted_t else None
    tot_expected = official["total"]

    summary = {
        "source_type": "SYNTHETIC",
        "dataset": "LabelSure_Synthetic_v1",
        "engine": meta.get("engine", pred_path.stem),
        "mode": meta.get("mode", "unknown"),
        "split": split,
        "threshold": threshold,
        "products": len(truth),
        "missing_products": official["missing_products"],
        "exact_fields": official["exact"],
        "total_fields": tot_expected,
        "exact_accuracy_pct": round(100.0 * official["exact"] / max(1, tot_expected), 2),
        "per_field": official["per_field"],
        "per_field_unverified": dict(per_field_unverified),
        "per_field_false_pass": dict(per_field_false_pass),
        "per_category": {k: [per_cat_hit[k], per_cat_tot[k]] for k in sorted(per_cat_tot)},
        "unverified_count": unverified,
        "unverified_rate_pct": round(100.0 * unverified / max(1, tot_expected), 2),
        "false_pass_count": false_pass,
        "absent_handling": {"total": absent_total, "correctly_empty": absent_empty, "false_pass": absent_false_pass},
        "conflict_handling": {"total": conflict_total, "flagged_or_multi": conflict_flagged, "false_pass": conflict_false_pass},
        "evidence_mapped": f"{evidence_ok}/{evidence_tot}",
        "latency_mean_ms": round(statistics.mean(timings), 1) if timings else None,
        "latency_median_ms": round(statistics.median(timings), 1) if timings else None,
        "latency_p95_ms": round(p95, 1) if p95 is not None else None,
        "peak_rss_mb": meta.get("peak_rss_mb"),
        "misses": official["misses"],
        "manual_review": official["manual_review"],
    }
    return {"summary": summary, "rows": rows}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET))
    parser.add_argument("--split", choices=["development", "calibration", "test"], required=True)
    parser.add_argument("--preds", nargs="+", required=True)
    parser.add_argument("--threshold", type=float, default=0.85)
    parser.add_argument("--sweep-thresholds", action="store_true")
    parser.add_argument("--out-json", default="")
    parser.add_argument("--out-csv", default="")
    args = parser.parse_args()

    dataset_dir = Path(args.dataset)
    results = []
    all_rows = []
    for p in args.preds:
        res = evaluate_run(dataset_dir, Path(p), args.split, threshold=args.threshold)
        results.append(res["summary"])
        all_rows.extend(res["rows"])
        s = res["summary"]
        print(
            f"[{s['split']}] {s['engine']}: exact={s['exact_fields']}/{s['total_fields']} ({s['exact_accuracy_pct']}%) "
            f"unverified={s['unverified_count']} ({s['unverified_rate_pct']}%) false_pass={s['false_pass_count']} "
            f"absent={s['absent_handling']['correctly_empty']}/{s['absent_handling']['total']} "
            f"conflict={s['conflict_handling']['flagged_or_multi']}/{s['conflict_handling']['total']} "
            f"ev={s['evidence_mapped']} mean={s['latency_mean_ms']}ms rss={s['peak_rss_mb']}MB",
            flush=True,
        )
        if args.sweep_thresholds:
            print("  Threshold sweep:")
            for t in (0.50, 0.70, 0.80, 0.85, 0.90, 0.95):
                sw = evaluate_run(dataset_dir, Path(p), args.split, threshold=t)["summary"]
                print(
                    f"    t={t:.2f}: false_pass={sw['false_pass_count']} unverified={sw['unverified_count']} ({sw['unverified_rate_pct']}%) "
                    f"absent_fp={sw['absent_handling']['false_pass']} conflict_fp={sw['conflict_handling']['false_pass']}"
                )

    if args.out_json:
        Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_json).write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.out_csv and all_rows:
        Path(args.out_csv).parent.mkdir(parents=True, exist_ok=True)
        with Path(args.out_csv).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(all_rows[0].keys()))
            w.writeheader()
            w.writerows(all_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
