"""Four-layer ground-truth validation, separated evaluation metrics, and subprocess engine timing.

Separates:
  1. Detection metrics (OBB polygon IoU, precision, recall, mAP50, mAP50-95, per-class)
  2. Raw OCR metrics (CER, WER, exact transcription match, by-language)
  3. Field extraction metrics (precision, recall, F1, exact normalized match, unit accuracy, unverified rate)
  4. Compliance metrics (true_pass, true_fail, false_pass, false_fail, warning, unverified, not_applicable;
     returns NOT_EVALUATED when independently reviewed compliance expectations are absent)
  5. Performance metrics (init_time_s, wall_s, cpu_s, median/p95 latency, isolated child peak_rss_mb)
"""

from __future__ import annotations

import importlib
import json
import math
import resource
import statistics
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from time import perf_counter, process_time

from backend.calibration import character_error_rate, word_error_rate
from backend.dataset import (
    _COMPLIANCE_STATUSES,
    validate_ground_truth_record,
)
from backend.dataset import validate_box_quad as _norm_quad


def _poly_area(pts: list[tuple[float, float]]) -> float:
    if len(pts) < 3:
        return 0.0
    return abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))) / 2.0


def _clip_polygon(subject: list[tuple[float, float]], clip: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Sutherland-Hodgman intersection for two CCW convex polygons."""
    output = list(subject)
    for i in range(len(clip)):
        a = clip[i]
        b = clip[(i + 1) % len(clip)]
        input_list = output
        output = []
        if not input_list:
            break

        def _inside(p, a=a, b=b):
            return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= -1e-12

        def _intersect(p1, p2, a=a, b=b):
            dcx, dcy = a[0] - b[0], a[1] - b[1]
            dpx, dpy = p1[0] - p2[0], p1[1] - p2[1]
            n1 = a[0] * b[1] - a[1] * b[0]
            n2 = p1[0] * p2[1] - p1[1] * p2[0]
            denom = dcx * dpy - dcy * dpx
            if abs(denom) < 1e-15:
                return p2
            return ((n1 * dpx - n2 * dcx) / denom, (n1 * dpy - n2 * dcy) / denom)

        prev = input_list[-1]
        for curr in input_list:
            if _inside(curr):
                if not _inside(prev):
                    output.append(_intersect(prev, curr))
                output.append(curr)
            elif _inside(prev):
                output.append(_intersect(prev, curr))
            prev = curr
    return output


def polygon_iou(box_a: dict, box_b: dict) -> float:
    """Compute exact oriented polygon IoU between two normalized box dicts."""
    pa = _norm_quad(box_a)
    pb = _norm_quad(box_b)
    inter = _poly_area(_clip_polygon(pa, pb))
    union = _poly_area(pa) + _poly_area(pb) - inter
    return round(inter / union, 6) if union > 0 else 0.0


def load_ground_truth_records(
    manifest_path: str | Path,
    *,
    expected_split: str | None = "calibration",
    allow_frozen_test: bool = False,
    require_human_verified: bool = True,
) -> list[dict]:
    """Load and strictly validate four-layer ground-truth records before benchmarking."""
    path = Path(manifest_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    entries = payload.get("entries") if isinstance(payload, dict) else payload
    if not isinstance(entries, list) or not entries:
        raise ValueError("Ground-truth manifest contains no entries.")
    all_errors: list[str] = []
    for idx, entry in enumerate(entries):
        errs = validate_ground_truth_record(
            entry,
            expected_split=expected_split,
            allow_frozen_test=allow_frozen_test,
            require_human_verified=require_human_verified,
        )
        for e in errs:
            all_errors.append(f"entry[{idx}] ({entry.get('record_id', '?')}): {e}")
    if all_errors:
        raise ValueError("Invalid ground-truth manifest:\n" + "\n".join(all_errors[:20]))
    return entries


def _ap_from_matches(pairs: list[tuple[float, bool]], total_gt: int) -> float | None:
    if total_gt == 0:
        return None
    if not pairs:
        return 0.0
    ordered = sorted(pairs, key=lambda x: -x[0])
    tp = fp = 0
    precs: list[float] = []
    recs: list[float] = []
    for _score, hit in ordered:
        if hit:
            tp += 1
        else:
            fp += 1
        precs.append(tp / (tp + fp))
        recs.append(tp / total_gt)
    # 11-point/all-point monotonic envelope AP
    mrec = [0.0, *recs, 1.0]
    mpre = [1.0, *precs, 0.0]
    for i in range(len(mpre) - 2, -1, -1):
        mpre[i] = max(mpre[i], mpre[i + 1])
    ap = 0.0
    for i in range(len(mrec) - 1):
        if mrec[i + 1] != mrec[i]:
            ap += (mrec[i + 1] - mrec[i]) * mpre[i + 1]
    return round(ap, 4)


def evaluate_detection_metrics(
    gt_boxes_by_image: dict[str, list[dict]],
    pred_boxes_by_image: dict[str, list[dict]],
) -> dict:
    """Evaluate oriented bounding box detection: precision, recall, mAP50, mAP50-95, per-class."""
    classes = sorted(
        {b["class_name"] for boxes in gt_boxes_by_image.values() for b in boxes}
        | {b["class_name"] for boxes in pred_boxes_by_image.values() for b in boxes}
    )
    if not classes:
        return {"status": "NOT_EVALUATED", "precision": None, "recall": None, "map50": None, "map50_95": None, "mean_obb_iou": None, "per_class": {}}

    thresholds = [round(0.50 + 0.05 * k, 2) for k in range(10)]
    per_class: dict[str, dict] = {}
    all_ious: list[float] = []
    total_tp50 = total_fp50 = total_gt = 0

    for cls_name in classes:
        gt_total = sum(1 for boxes in gt_boxes_by_image.values() for b in boxes if b["class_name"] == cls_name)
        total_gt += gt_total
        ap_by_thr: dict[float, float | None] = {}
        cls_ious: list[float] = []

        for thr in thresholds:
            scored_matches: list[tuple[float, bool]] = []
            for img_id in set(gt_boxes_by_image) | set(pred_boxes_by_image):
                gts = [b for b in gt_boxes_by_image.get(img_id, []) if b["class_name"] == cls_name]
                preds = sorted(
                    [b for b in pred_boxes_by_image.get(img_id, []) if b["class_name"] == cls_name],
                    key=lambda x: -float(x.get("score", 1.0)),
                )
                used: set[int] = set()
                for pr in preds:
                    best_iou = 0.0
                    best_idx = -1
                    for gi, gt in enumerate(gts):
                        if gi in used:
                            continue
                        iou = polygon_iou(pr, gt)
                        if iou > best_iou:
                            best_iou = iou
                            best_idx = gi
                    hit = best_idx >= 0 and best_iou >= thr
                    if hit:
                        used.add(best_idx)
                        if thr == 0.50:
                            cls_ious.append(best_iou)
                            all_ious.append(best_iou)
                    scored_matches.append((float(pr.get("score", 1.0)), hit))
            ap_by_thr[thr] = _ap_from_matches(scored_matches, gt_total)
            if thr == 0.50:
                tp = sum(1 for _, h in scored_matches if h)
                fp = sum(1 for _, h in scored_matches if not h)
                total_tp50 += tp
                total_fp50 += fp
                prec50 = round(tp / (tp + fp), 4) if (tp + fp) else None
                rec50 = round(tp / gt_total, 4) if gt_total else None

        valid_aps = [v for v in ap_by_thr.values() if v is not None]
        per_class[cls_name] = {
            "gt_count": gt_total,
            "precision_50": prec50,
            "recall_50": rec50,
            "ap50": ap_by_thr[0.50],
            "ap50_95": round(sum(valid_aps) / len(valid_aps), 4) if valid_aps else None,
            "mean_obb_iou": round(sum(cls_ious) / len(cls_ious), 4) if cls_ious else None,
        }

    ap50s = [v["ap50"] for v in per_class.values() if v["ap50"] is not None]
    ap95s = [v["ap50_95"] for v in per_class.values() if v["ap50_95"] is not None]
    return {
        "status": "EVALUATED",
        "precision": round(total_tp50 / (total_tp50 + total_fp50), 4) if (total_tp50 + total_fp50) else None,
        "recall": round(total_tp50 / total_gt, 4) if total_gt else None,
        "map50": round(sum(ap50s) / len(ap50s), 4) if ap50s else None,
        "map50_95": round(sum(ap95s) / len(ap95s), 4) if ap95s else None,
        "mean_obb_iou": round(sum(all_ious) / len(all_ious), 4) if all_ious else None,
        "per_class": per_class,
    }


def evaluate_ocr_metrics(records: list[dict]) -> dict:
    """Evaluate raw OCR transcription quality strictly separate from compliance or normalization."""
    if not records:
        return {"status": "NOT_EVALUATED", "n_samples": 0, "cer": None, "wer": None, "exact_transcription_match": None, "by_language": {}}
    cers: list[float] = []
    wers: list[float] = []
    exact = 0
    by_lang: dict[str, dict] = defaultdict(lambda: {"cers": [], "wers": [], "exact": 0, "n": 0})
    for r in records:
        ref = str(r.get("expected_text") or "")
        hyp = str(r.get("predicted_text") or "")
        lang = str(r.get("language") or "unknown")
        c = character_error_rate(ref, hyp)
        w = word_error_rate(ref, hyp)
        hit = ref.strip() == hyp.strip()
        cers.append(c)
        wers.append(w)
        if hit:
            exact += 1
        by_lang[lang]["cers"].append(c)
        by_lang[lang]["wers"].append(w)
        by_lang[lang]["exact"] += 1 if hit else 0
        by_lang[lang]["n"] += 1
    n = len(records)
    return {
        "status": "EVALUATED",
        "n_samples": n,
        "cer": round(sum(cers) / n, 4),
        "wer": round(sum(wers) / n, 4),
        "exact_transcription_match": round(exact / n, 4),
        "by_language": {
            lang: {
                "n_samples": d["n"],
                "cer": round(sum(d["cers"]) / d["n"], 4),
                "wer": round(sum(d["wers"]) / d["n"], 4),
                "exact_transcription_match": round(d["exact"] / d["n"], 4),
            }
            for lang, d in sorted(by_lang.items())
        },
    }


def evaluate_field_metrics(records: list[dict], *, confidence_threshold: float = 0.85) -> dict:
    """Evaluate normalized field extraction and unit recognition independently of compliance."""
    if not records:
        return {
            "status": "NOT_EVALUATED",
            "n_samples": 0,
            "precision": None,
            "recall": None,
            "f1": None,
            "exact_normalized_match": None,
            "unit_accuracy": None,
            "unverified_rate": None,
        }
    tp = fp = fn = exact = unverified = unit_total = unit_hit = 0
    for r in records:
        exp_val = str(r.get("expected_value") or "").strip()
        exp_unit = str(r.get("expected_unit") or "").strip()
        pred_val = str(r.get("predicted_value") or "").strip()
        pred_unit = str(r.get("predicted_unit") or "").strip()
        conf = r.get("confidence")
        issue = bool(r.get("issue"))
        is_unverified = (
            not pred_val
            or issue
            or (conf is not None and float(conf) < confidence_threshold)
        )
        if exp_unit:
            unit_total += 1
            if not is_unverified and pred_unit == exp_unit:
                unit_hit += 1
        if is_unverified:
            unverified += 1
            if exp_val:
                fn += 1
            else:
                exact += 1
            continue
        match = pred_val == exp_val and (not exp_unit or pred_unit == exp_unit)
        if match:
            exact += 1
            if exp_val:
                tp += 1
        else:
            fp += 1
            if exp_val:
                fn += 1
    n = len(records)
    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    f1 = (2 * precision * recall) / (precision + recall) if (precision is not None and recall is not None and (precision + recall) > 0) else None
    return {
        "status": "EVALUATED",
        "n_samples": n,
        "precision": round(precision, 4) if precision is not None else None,
        "recall": round(recall, 4) if recall is not None else None,
        "f1": round(f1, 4) if f1 is not None else None,
        "exact_normalized_match": round(exact / n, 4),
        "unit_accuracy": round(unit_hit / unit_total, 4) if unit_total else None,
        "unverified_rate": round(unverified / n, 4),
    }


def evaluate_compliance_metrics(records: list[dict] | None) -> dict:
    """Evaluate compliance outcomes ONLY when independently reviewed expected statuses exist."""
    if not records:
        return {
            "status": "NOT_EVALUATED",
            "n_samples": 0,
            "true_pass": None,
            "true_fail": None,
            "false_pass": None,
            "false_fail": None,
            "warning": None,
            "unverified": None,
            "not_applicable": None,
        }
    reviewed = [
        r
        for r in records
        if r.get("expected_status") in _COMPLIANCE_STATUSES and r.get("predicted_status") in _COMPLIANCE_STATUSES
    ]
    if not reviewed:
        return {
            "status": "NOT_EVALUATED",
            "n_samples": 0,
            "true_pass": None,
            "true_fail": None,
            "false_pass": None,
            "false_fail": None,
            "warning": None,
            "unverified": None,
            "not_applicable": None,
        }
    counts = {
        "true_pass": 0,
        "true_fail": 0,
        "false_pass": 0,
        "false_fail": 0,
        "warning": 0,
        "unverified": 0,
        "not_applicable": 0,
    }
    for r in reviewed:
        exp = r["expected_status"]
        pred = r["predicted_status"]
        if pred in ("NOT_APPLICABLE", "EXEMPT"):
            counts["not_applicable"] += 1
        elif pred == "WARNING":
            counts["warning"] += 1
        elif pred == "UNVERIFIED":
            counts["unverified"] += 1
        elif pred == "PASS":
            if exp == "PASS":
                counts["true_pass"] += 1
            else:
                counts["false_pass"] += 1
        elif pred == "FAIL":
            if exp == "FAIL":
                counts["true_fail"] += 1
            else:
                counts["false_fail"] += 1
    return {"status": "EVALUATED", "n_samples": len(reviewed), **counts}


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(pct * len(ordered)) - 1))
    return round(ordered[idx], 4)


def summarize_performance(
    latencies_s: list[float],
    *,
    init_time_s: float,
    cpu_s: float,
    peak_rss_mb: float,
    isolated: bool,
) -> dict:
    return {
        "init_time_s": round(init_time_s, 4),
        "wall_s": round(sum(latencies_s), 4),
        "cpu_s": round(cpu_s, 4),
        "median_latency_s": round(statistics.median(latencies_s), 4) if latencies_s else None,
        "p95_latency_s": _percentile(latencies_s, 0.95),
        "peak_rss_mb": round(peak_rss_mb, 2),
        "isolated_subprocess": isolated,
    }


def _peak_rss_mb_self() -> float:
    # ru_maxrss is KiB on Linux, bytes on macOS.
    raw = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    divisor = 1024.0 * 1024.0 if sys.platform == "darwin" else 1024.0
    return round(raw / divisor, 2)


def run_engine_isolated(factory_spec: str, image_paths: list[str], *, timeout_s: float = 120.0) -> dict:
    """Execute one OCR engine factory ('module.path:func') in a fresh subprocess for isolated RSS/timing."""
    worker_code = (
        "import importlib, json, resource, sys, time\n"
        "from PIL import Image\n"
        "spec = sys.argv[1]\n"
        "paths = json.loads(sys.argv[2])\n"
        "mod_name, fn_name = spec.split(':', 1)\n"
        "t0 = time.perf_counter()\n"
        "engine = getattr(importlib.import_module(mod_name), fn_name)()\n"
        "init_s = time.perf_counter() - t0\n"
        "lats = []\n"
        "outputs = []\n"
        "cpu0 = time.process_time()\n"
        "for p in paths:\n"
        "    with Image.open(p) as im:\n"
        "        rgb = im.convert('RGB')\n"
        "    s = time.perf_counter()\n"
        "    out = engine(rgb)\n"
        "    lats.append(time.perf_counter() - s)\n"
        "    outputs.append(out)\n"
        "cpu_s = time.process_time() - cpu0\n"
        "rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss\n"
        "div = 1048576.0 if sys.platform == 'darwin' else 1024.0\n"
        "print(json.dumps({'init_time_s': init_s, 'latencies_s': lats, 'cpu_s': cpu_s, 'peak_rss_mb': rss / div, 'outputs': outputs}))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", worker_code, factory_spec, json.dumps([str(p) for p in image_paths])],
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=True,
    )
    last_line = [ln for ln in proc.stdout.splitlines() if ln.strip()][-1]
    data = json.loads(last_line)
    data["performance"] = summarize_performance(
        data["latencies_s"],
        init_time_s=data["init_time_s"],
        cpu_s=data["cpu_s"],
        peak_rss_mb=data["peak_rss_mb"],
        isolated=True,
    )
    return data


def load_factory(factory_spec: str):
    mod_name, fn_name = factory_spec.split(":", 1)
    return getattr(importlib.import_module(mod_name), fn_name)()


def measure_in_process(engine, images: list) -> tuple[list[dict], dict]:
    lats: list[float] = []
    outputs: list[dict] = []
    cpu0 = process_time()
    for im in images:
        t0 = perf_counter()
        outputs.append(engine(im))
        lats.append(perf_counter() - t0)
    cpu_s = process_time() - cpu0
    perf = summarize_performance(
        lats,
        init_time_s=0.0,
        cpu_s=cpu_s,
        peak_rss_mb=_peak_rss_mb_self(),
        isolated=False,
    )
    return outputs, perf


# A dashboard correction is an explicit positive field label, never a legal verdict.
_REVIEW_KEYS = {"mrp": "mrp", "net_quantity": "net_quantity", "fssai_license": "fssai"}


def _review_value(key, value, unit=""):
    """Canonical decimal spelling without guessing units or converting quantities."""
    import re

    text = " ".join(str(value if value is not None else "").split())
    if key == "fssai":
        digits = re.sub(r"[ -]", "", text)
        return (digits, "") if re.fullmatch(r"[0-9]{14}", digits) else None
    prefix = r"(?:(?:₹|INR|Rs\.?)\s*)?" if key == "mrp" else ""
    match = re.fullmatch(prefix + r"([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z]*)", text)
    if not match:
        return None
    amount, suffix = match.groups()
    number, _, fraction = amount.partition(".")
    fraction = fraction.rstrip("0")
    amount = (number.lstrip("0") or "0") + ("." + fraction if fraction else "")
    suffix = suffix.replace(" ", "").replace("₹", "INR").replace("Rs.", "INR")
    if key == "mrp":
        if suffix not in ("", "INR") or unit not in ("", "INR"):
            return None
        return amount, "INR"
    if suffix and unit and suffix != unit:
        return None
    label = suffix or unit
    valid = r"mg|g|kg|mL|cL|L|mm|cm|m|count"
    return (amount, label) if re.fullmatch(valid, label) else None


def _eligible_reviews(export, skipped):
    seen = set()
    for rec in export["entries"]:
        iid = rec["record_id"]
        if iid in seen:
            raise ValueError("Duplicate review")
        seen.add(iid)
        if (rec.get("source") != "open_pilot" or rec.get("split") != "dev"
                or rec.get("frozen") is not False or rec.get("exclude_from_tuning") is not False):
            skipped["excluded_split_or_source"] += 1
            continue
        if (rec.get("verification_status") != "VERIFIED_BY_HUMAN" or not rec.get("updated_by")
                or not rec.get("updated_at") or rec.get("image_available") is not True
                or not (rec.get("edited_transcript") or "").strip()):
            skipped["incomplete_review"] += 1
            continue
        yield iid, rec


def score_dashboard_reviews(export, report):
    """Aggregate paired positive-field scores from private dev-only exports."""
    if report.get("split_used") != "dev_only_frozen_test_excluded":
        raise ValueError("Expected a dev-only engine report")
    queue = {}
    for pair in report["ranked_queue"]:
        iid = pair["image_id"]
        if iid in queue:
            raise ValueError("Duplicate engine comparison")
        queue[iid] = pair
    skipped = defaultdict(int)
    rows = defaultdict(lambda: defaultdict(list))
    scored = set()
    for iid, rec in _eligible_reviews(export, skipped):
        pair = queue.get(iid, {})
        engines = ("tesseract", "paddle")
        if any(not pair.get(e) or pair[e].get("error") or pair[e].get("image_id") != iid
               or pair[e].get("engine") != e or not isinstance(pair[e].get("extracted_fields"), list)
               for e in engines):
            skipped["missing_engine_pair"] += 1
            continue
        for name, correction in rec.get("corrected_values", {}).items():
            if rec.get("field_states", {}).get(name) != "DETECTED":
                continue
            key = _REVIEW_KEYS.get(name)
            if not key:
                skipped["unsupported_fields"] += 1
                continue
            target = _review_value(key, correction)
            if not target:
                skipped["invalid_field_labels"] += 1
                continue
            scored.add(iid)
            for engine in engines:
                candidates = [f for f in pair[engine]["extracted_fields"] if f["key"] == key]
                field = candidates[0] if len(candidates) == 1 else {}
                if field and not {"confidence", "issue", "unit"} <= field.keys():
                    raise ValueError("Regenerate engine report with confidence, issue and unit metadata")
                conf = field.get("confidence")
                valid = type(conf) in (float, int) and 0 <= conf <= 1
                value = _review_value(key, field.get("value"), field.get("unit"))
                rows[key][engine].append(dict(
                    expected_value=target[0], expected_unit=target[1],
                    predicted_value=value[0] if value else "", predicted_unit=value[1] if value else "",
                    confidence=conf if valid else 0, issue=bool(field.get("issue")) or not valid,
                ))
        if iid not in scored:
            skipped["no_scoreable_correction"] += 1
    return {
        "status": "DEV_ONLY" if scored else "NOT_EVALUATED",
        "paired_images": len(scored), "excluded": dict(skipped),
        "positive_fields": {key: {e: evaluate_field_metrics(items) for e, items in group.items()}
                            for key, group in rows.items()},
    }


def _licence_outcome(lines, target, experimental):
    from backend.vision_fields import extract

    fields = [f for f in extract([{"lines": lines}], review_licences=experimental)
              if f["key"] == "fssai"]
    if not fields:
        return "missing"
    if len(fields) != 1:
        return "conflict"
    field = fields[0]
    match = _review_value("fssai", field["value"]) == target
    if field["issue"] or field["confidence"] is None or field["confidence"] < 0.85:
        return "review_match" if match else "review_other"
    return "exact" if match else "wrong"


def compare_licence_parsers(export):
    """Replay original OCR only. Return paired counts without identifiers or digits."""
    from collections import Counter

    skipped = Counter()
    transitions = defaultdict(Counter)
    paired = gains = losses = new_errors = 0
    for _, rec in _eligible_reviews(export, skipped):
        target = _review_value("fssai", rec.get("corrected_values", {}).get("fssai_license"))
        if not target or rec.get("field_states", {}).get("fssai_license") != "DETECTED":
            skipped["no_verified_licence"] += 1
            continue
        raw = rec.get("lines")
        if not isinstance(raw, list) or not raw or any(
            not isinstance(line, dict) or not isinstance(line.get("text"), str)
            or not line["text"].strip() for line in raw
        ):
            skipped["invalid_ocr_lines"] += 1
            continue
        lines = [dict(id=str(i), text=line["text"], confidence=line.get("confidence"))
                 for i, line in enumerate(raw)]
        if any(c is not None and (type(c) not in (float, int) or not 0 <= c <= 1)
               for c in (line["confidence"] for line in lines)):
            skipped["invalid_confidence"] += 1
            continue
        before = _licence_outcome(lines, target, False)
        after = _licence_outcome(lines, target, True)
        transitions[before][after] += 1
        paired += 1
        gains += before != "exact" and after == "exact"
        losses += before == "exact" and after != "exact"
        new_errors += before != "wrong" and after == "wrong"
    return dict(status="DEV_ONLY" if paired else "NOT_EVALUATED", paired_images=paired,
                exact_gains=gains, exact_losses=losses, new_confident_errors=new_errors,
                default_to_experimental=dict(transitions), excluded=dict(skipped))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Compare reviewed development fields only")
    parser.add_argument("reviews", type=Path)
    parser.add_argument("comparison", type=Path, nargs="?")
    parser.add_argument("--licence-parsers", action="store_true",
                        help="Replay the default and experimental parsers on original OCR lines")
    args = parser.parse_args()
    if args.licence_parsers == (args.comparison is not None):
        parser.error("Specify either a comparison report or --licence-parsers")
    reviews = json.loads(args.reviews.read_text(encoding="utf-8"))
    if args.licence_parsers:
        result = compare_licence_parsers(reviews)
    else:
        result = score_dashboard_reviews(reviews, json.loads(args.comparison.read_text(encoding="utf-8")))
    print(json.dumps(result, indent=2, allow_nan=False))
