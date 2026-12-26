"""Canonical offline evaluator for LabelSure synthetic OCR datasets.

One single source of truth for JSON, CSV, and Markdown totals with built-in
consistency assertions. Never inspects or exposes ground truth to OCR.

Also records `legacy_score_py_exact` by calling the unmodified dataset
`score.py` (which uses a last-write-wins dict comprehension) solely for
transparent reconciliation against earlier Phase 4 reports.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATASET = ROOT / "datasets" / "synthetic" / "LabelSure_Synthetic_v1"
_DEV_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def select_primary_candidate(cands: list[dict]) -> dict:
    """Deterministically pick the representative candidate WITHOUT ground truth.

    Never picks by ground truth; prefers parsed non-empty value, then no
    non-conflict issue, then highest confidence. Multi-candidate fields ALWAYS
    stay flagged as conflicting/unverified during scoring.
    """
    if not cands:
        return {}
    if len(cands) == 1:
        return cands[0]

    def rank(item: dict) -> tuple[int, int, float]:
        has_val = 1 if (item.get("value") or "").strip() else 0
        # Non-empty issue other than generic multi-panel conflict note lowers rank.
        raw_issue = (item.get("issue") or "").replace(
            "Conflicting readings. Compare panels and confirm they belong to one product.", ""
        ).strip()
        clean = 1 if not raw_issue else 0
        conf = float(item["confidence"]) if item.get("confidence") is not None else -1.0
        return (has_val, clean, conf)

    return max(cands, key=rank)


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").translate(_DEV_DIGITS)).strip().casefold()


def _raw_ocr_hit(want: str | list[str], raw_texts: list[str]) -> bool:
    """Check whether raw OCR text literally contains the expected value/amount."""
    joined = " | ".join(_norm_ws(t) for t in raw_texts if t)
    if not joined:
        return False
    if isinstance(want, list):
        val = _norm_ws(want[0])
        unit = _norm_ws(want[1])
        if not val:
            return False
        if unit == "inr":
            # Check raw text contains both numeric amount and an INR currency indicator.
            has_amt = re.search(rf"(?<![0-9]){re.escape(val)}(?![0-9])", joined) is not None
            has_cur = re.search(r"(?:₹|rs\.?|inr|रु\.?)", joined, re.IGNORECASE) is not None
            return has_amt and has_cur
        return (
            re.search(rf"(?<![0-9]){re.escape(val)}(?![0-9])", joined) is not None
            and (not unit or unit in joined)
        )
    target = _norm_ws(want)
    return bool(target) and target in joined


def _assert_consistency(summary: dict, rows: list[dict]) -> None:
    tot = summary["total_fields"]
    b = summary["outcome_buckets"]
    bucket_sum = (
        b["correct_verified"]
        + b["correct_unverified"]
        + b["incorrect_accepted"]
        + b["incorrect_unverified"]
        + b["missing"]
    )
    assert bucket_sum == tot, f"Bucket sum {bucket_sum} != total {tot}"
    assert b["correct_verified"] + b["correct_unverified"] == summary["exact_fields"], (
        "Correct buckets do not sum to exact_fields"
    )
    assert b["incorrect_accepted"] == summary["false_pass_count"], (
        "incorrect_accepted != false_pass_count"
    )
    assert b["correct_unverified"] + b["incorrect_unverified"] + b["missing"] == summary["unverified_count"], (
        "Unverified buckets do not match unverified_count"
    )
    assert len(rows) == tot, f"CSV row count {len(rows)} != total {tot}"
    assert sum(1 for r in rows if r["exact_match"]) == summary["exact_fields"], (
        "CSV exact_match sum != JSON exact_fields"
    )
    assert sum(1 for r in rows if r["false_pass"]) == summary["false_pass_count"], (
        "CSV false_pass sum != JSON false_pass_count"
    )
    assert sum(1 for r in rows if r["unverified"]) == summary["unverified_count"], (
        "CSV unverified sum != JSON unverified_count"
    )
    assert sum(v[0] for v in summary["per_field"].values()) == summary["exact_fields"], (
        "per_field hits sum != exact_fields"
    )
    assert sum(v[1] for v in summary["per_field"].values()) == tot, (
        "per_field totals sum != total_fields"
    )
    assert sum(v[0] for v in summary["per_category"].values()) == summary["exact_fields"], (
        "per_category hits sum != exact_fields"
    )
    assert sum(v[1] for v in summary["per_category"].values()) == tot, (
        "per_category totals sum != total_fields"
    )


def evaluate_run(
    dataset_dir: Path,
    pred_path: Path,
    split: str,
    threshold: float = 0.85,
    *,
    run_legacy_score_py: bool = True,
) -> dict:
    gt_path = dataset_dir / "ground_truth.json"
    truth = [r for r in json.loads(gt_path.read_text(encoding="utf-8")) if r["split"] == split]
    preds = json.loads(pred_path.read_text(encoding="utf-8"))
    meta_path = pred_path.with_suffix(".meta.json")
    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}

    legacy_exact = None
    legacy_per_field = None
    score_py = dataset_dir / "score.py"
    if run_legacy_score_py and score_py.is_file():
        proc = subprocess.run(
            [sys.executable, str(score_py), str(pred_path), "--split", split],
            capture_output=True,
            text=True,
            check=True,
        )
        leg = json.loads(proc.stdout)
        legacy_exact = leg["exact"]
        legacy_per_field = leg["per_field"]

    per_field_hit = Counter()
    per_field_tot = Counter()
    per_cat_hit = Counter()
    per_cat_tot = Counter()
    per_field_unverified = Counter()
    per_field_false_pass = Counter()

    raw_ocr_hits = 0
    correct_verified = 0
    correct_unverified = 0
    incorrect_accepted = 0
    incorrect_unverified = 0
    missing_count = 0
    conflicting_count = 0

    evidence_ok = 0
    evidence_tot = 0
    absent_total = 0
    absent_empty = 0
    absent_false_pass = 0
    conflict_total = 0
    conflict_flagged = 0
    conflict_false_pass = 0
    missing_products: list[str] = []
    misses: list[list] = []
    manual_review: list[list] = []
    rows: list[dict] = []

    for r in truth:
        pid = r["product_id"]
        if pid not in preds:
            missing_products.append(pid)
        cat = r["category"]
        scenario = r["scenario"]
        snap = preds.get(pid, {}).get("snapshot") or preds.get(pid, {})
        fields_all = snap.get("fields", [])
        by_key: dict[str, list[dict]] = defaultdict(list)
        for f in fields_all:
            by_key[f["key"]].append(f)
        region_index = {rg["id"]: rg for rg in snap.get("regions", [])}
        lat_ms = (meta.get("timings_ms") or {}).get(pid, "")
        all_raw_texts = [rg.get("raw_text") or rg.get("text", "") for rg in snap.get("regions", [])]

        for key, want in r["expected"].items():
            cands = by_key.get(key, [])
            primary = select_primary_candidate(cands)
            got = (
                [primary.get("value") or "", primary.get("unit") or ""]
                if isinstance(want, list)
                else (primary.get("value") or "")
            )
            matched = got == want
            per_field_tot[key] += 1
            per_cat_tot[cat] += 1
            if matched:
                per_field_hit[key] += 1
                per_cat_hit[cat] += 1
            else:
                misses.append([pid, key, want, got])

            conf = primary.get("confidence")
            issue = (primary.get("issue") or "").strip()
            has_val = bool((primary.get("value") or "").strip())
            is_conflict = len(cands) > 1 or any(
                "conflict" in (c.get("issue") or "").lower()
                or "multiple" in (c.get("issue") or "").lower()
                for c in cands
            )
            if is_conflict:
                conflicting_count += 1

            # Check raw OCR literal hit across linked region(s), or all regions if unlinked.
            linked_raws = [
                (region_index[rid].get("raw_text") or region_index[rid].get("text", ""))
                for rid in (primary.get("region_ids") or [])
                if rid in region_index
            ]
            raw_hit = _raw_ocr_hit(want, linked_raws or all_raw_texts)
            if raw_hit:
                raw_ocr_hits += 1

            is_unv = (
                (not cands)
                or len(cands) > 1
                or (not has_val)
                or bool(issue)
                or conf is None
                or conf < threshold
            )
            if not has_val:
                bucket = "missing"
                missing_count += 1
            elif matched and not is_unv:
                bucket = "correct_verified"
                correct_verified += 1
            elif matched and is_unv:
                bucket = "correct_unverified"
                correct_unverified += 1
            elif (not matched) and not is_unv:
                bucket = "incorrect_accepted"
                incorrect_accepted += 1
                per_field_false_pass[key] += 1
            else:
                bucket = "incorrect_unverified"
                incorrect_unverified += 1

            if is_unv:
                per_field_unverified[key] += 1
            is_fp = bucket == "incorrect_accepted"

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
                    "raw_ocr_exact": raw_hit,
                    "exact_match": matched,
                    "bucket": bucket,
                    "confidence": "" if conf is None else round(conf, 4),
                    "unverified": is_unv,
                    "false_pass": is_fp,
                    "conflicting": is_conflict,
                    "candidates": len(cands),
                    "issue": issue,
                    "latency_ms": lat_ms,
                }
            )

        for key in r.get("absent", []):
            absent_total += 1
            cands = by_key.get(key, [])
            manual_review.append([pid, key, scenario, primary_val if (primary_val := (cands[0].get("value") if cands else None)) else None])
            if not cands or all(not c.get("value") for c in cands):
                absent_empty += 1
            elif any(c.get("value") and not c.get("issue") and (c.get("confidence") or 0) >= threshold for c in cands):
                absent_false_pass += 1

        for key in r.get("conflict", []):
            conflict_total += 1
            cands = by_key.get(key, [])
            manual_review.append([pid, key, scenario, cands[0].get("value") if cands else None])
            flagged = len(cands) > 1 or any(
                "conflict" in (c.get("issue") or "").lower()
                or "multiple" in (c.get("issue") or "").lower()
                for c in cands
            )
            if flagged:
                conflict_flagged += 1
            elif any(c.get("value") and not c.get("issue") and (c.get("confidence") or 0) >= threshold for c in cands):
                conflict_false_pass += 1

    timings = list((meta.get("timings_ms") or {}).values())
    sorted_t = sorted(timings)
    p95 = sorted_t[min(len(sorted_t) - 1, int(round(0.95 * (len(sorted_t) - 1))))] if sorted_t else None
    tot_expected = sum(per_field_tot.values())
    exact_fields = correct_verified + correct_unverified
    unverified_count = correct_unverified + incorrect_unverified + missing_count
    accepted_count = correct_verified + incorrect_accepted

    summary = {
        "source_type": "SYNTHETIC",
        "dataset": dataset_dir.name,
        "engine": meta.get("engine", pred_path.stem),
        "mode": meta.get("mode", "unknown"),
        "split": split,
        "threshold": threshold,
        "products": len(truth),
        "missing_products": missing_products,
        "raw_ocr_exact_fields": raw_ocr_hits,
        "raw_ocr_accuracy_pct": round(100.0 * raw_ocr_hits / max(1, tot_expected), 2),
        "exact_fields": exact_fields,
        "total_fields": tot_expected,
        "exact_accuracy_pct": round(100.0 * exact_fields / max(1, tot_expected), 2),
        "outcome_buckets": {
            "correct_verified": correct_verified,
            "correct_unverified": correct_unverified,
            "incorrect_accepted": incorrect_accepted,
            "incorrect_unverified": incorrect_unverified,
            "missing": missing_count,
        },
        "conflicting_count": conflicting_count,
        "unverified_count": unverified_count,
        "unverified_rate_pct": round(100.0 * unverified_count / max(1, tot_expected), 2),
        "false_pass_count": incorrect_accepted,
        "automated_acceptance_count": accepted_count,
        "automated_acceptance_coverage_pct": round(100.0 * accepted_count / max(1, tot_expected), 2),
        "legacy_score_py_exact": legacy_exact,
        "legacy_score_py_per_field": legacy_per_field,
        "per_field": {k: [per_field_hit[k], per_field_tot[k]] for k in sorted(per_field_tot)},
        "per_field_unverified": dict(per_field_unverified),
        "per_field_false_pass": dict(per_field_false_pass),
        "per_category": {k: [per_cat_hit[k], per_cat_tot[k]] for k in sorted(per_cat_tot)},
        "absent_handling": {
            "total": absent_total,
            "correctly_empty": absent_empty,
            "false_pass": absent_false_pass,
        },
        "conflict_handling": {
            "total": conflict_total,
            "flagged_or_multi": conflict_flagged,
            "false_pass": conflict_false_pass,
        },
        "evidence_mapped": f"{evidence_ok}/{evidence_tot}",
        "evidence_mapped_ok": evidence_ok,
        "evidence_mapped_total": evidence_tot,
        "latency_mean_ms": round(statistics.mean(timings), 1) if timings else None,
        "latency_median_ms": round(statistics.median(timings), 1) if timings else None,
        "latency_p95_ms": round(p95, 1) if p95 is not None else None,
        "peak_rss_mb": meta.get("peak_rss_mb"),
        "misses": misses,
        "manual_review": manual_review,
    }
    _assert_consistency(summary, rows)
    return {"summary": summary, "rows": rows}


def render_markdown_table(summaries: list[dict]) -> str:
    lines = [
        "| Split | Engine | Raw OCR | Normalized Exact | Correct & Verified | Correct & Unverified | Incorrect Accepted (FP) | Incorrect Unverified | Missing | Conflict | Auto Accept Cov. | Mean ms | P95 ms | RSS MB | legacy score.py |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in summaries:
        b = s["outcome_buckets"]
        leg = f"{s['legacy_score_py_exact']}/{s['total_fields']}" if s["legacy_score_py_exact"] is not None else "—"
        lines.append(
            f"| {s['split']} | `{s['engine']}` | {s['raw_ocr_exact_fields']}/{s['total_fields']} ({s['raw_ocr_accuracy_pct']}%) | "
            f"{s['exact_fields']}/{s['total_fields']} ({s['exact_accuracy_pct']}%) | "
            f"{b['correct_verified']} | {b['correct_unverified']} | {b['incorrect_accepted']} | "
            f"{b['incorrect_unverified']} | {b['missing']} | {s['conflicting_count']} | "
            f"{s['automated_acceptance_coverage_pct']}% | {s['latency_mean_ms']} | {s['latency_p95_ms']} | {s['peak_rss_mb']} | {leg} |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET))
    parser.add_argument("--split", choices=["development", "calibration", "test"], required=True)
    parser.add_argument("--preds", nargs="+", required=True)
    parser.add_argument("--threshold", type=float, default=0.85)
    parser.add_argument("--sweep-thresholds", action="store_true")
    parser.add_argument("--out-json", default="")
    parser.add_argument("--out-csv", default="")
    parser.add_argument("--out-md", default="")
    args = parser.parse_args()

    dataset_dir = Path(args.dataset)
    results = []
    all_rows = []
    for p in args.preds:
        res = evaluate_run(dataset_dir, Path(p), args.split, threshold=args.threshold)
        results.append(res["summary"])
        all_rows.extend(res["rows"])
        s = res["summary"]
        b = s["outcome_buckets"]
        print(
            f"[{s['split']}] {s['engine']}: exact={s['exact_fields']}/{s['total_fields']} ({s['exact_accuracy_pct']}%) "
            f"[raw={s['raw_ocr_exact_fields']}, cv={b['correct_verified']}, cu={b['correct_unverified']}, "
            f"fp={b['incorrect_accepted']}, iu={b['incorrect_unverified']}, miss={b['missing']}, conf={s['conflicting_count']}, "
            f"cov={s['automated_acceptance_coverage_pct']}%] legacy={s['legacy_score_py_exact']} "
            f"absent={s['absent_handling']['correctly_empty']}/{s['absent_handling']['total']} "
            f"conflict={s['conflict_handling']['flagged_or_multi']}/{s['conflict_handling']['total']} "
            f"ev={s['evidence_mapped']} mean={s['latency_mean_ms']}ms rss={s['peak_rss_mb']}MB",
            flush=True,
        )
        if args.sweep_thresholds:
            print("  Threshold sweep:")
            for t in (0.50, 0.70, 0.80, 0.85, 0.90, 0.95):
                sw = evaluate_run(dataset_dir, Path(p), args.split, threshold=t, run_legacy_score_py=False)["summary"]
                print(
                    f"    t={t:.2f}: fp={sw['false_pass_count']} unverified={sw['unverified_count']} ({sw['unverified_rate_pct']}%) "
                    f"cov={sw['automated_acceptance_coverage_pct']}% absent_fp={sw['absent_handling']['false_pass']} conflict_fp={sw['conflict_handling']['false_pass']}"
                )

    # Cross-check combined CSV/JSON totals before saving.
    assert sum(s["exact_fields"] for s in results) == sum(1 for r in all_rows if r["exact_match"])
    assert sum(s["false_pass_count"] for s in results) == sum(1 for r in all_rows if r["false_pass"])
    assert sum(s["unverified_count"] for s in results) == sum(1 for r in all_rows if r["unverified"])

    if args.out_json:
        Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_json).write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    if args.out_csv and all_rows:
        Path(args.out_csv).parent.mkdir(parents=True, exist_ok=True)
        with Path(args.out_csv).open("w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=list(all_rows[0].keys()))
            w.writeheader()
            w.writerows(all_rows)
    if args.out_md:
        Path(args.out_md).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_md).write_text(render_markdown_table(results), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
