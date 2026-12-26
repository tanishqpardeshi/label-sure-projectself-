"""Offline evaluation only. Never downloads weights or reads a frozen test split."""
import io
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter, process_time

from PIL import Image

from backend.dataset import check_leakage
from backend.vision_multi import hamming_distance, image_fingerprint

REVISION = "93082956d77a52ef105e81711f904e7c535fac31"
FIELDS = ("consumer_contact", "origin", "use_by", "product_name", "manufacturer",
          "manufacture_date", "mrp", "net_quantity", "unit_price")
EXPECTED = {"train": [515, 119, 481, 413, 494, 527, 586, 574, 90],
            "val": [123, 40, 120, 114, 118, 134, 142, 140, 30]}
_PROD_RE = re.compile(r"Flipkart_Input_(?:hres_)?([0-9]+)(?:_([a-f0-9]+))?", re.IGNORECASE)
_EAN_RE = re.compile(r"Flipkart_Input_(?:hres_)?([0-9]{6,14})_")


def polygon(coords, size):
    if len(coords) != 8 or not all(0 <= x <= 1 for x in coords):
        raise ValueError("Expected four normalized corners")
    points = [(x * size[0], y * size[1]) for x, y in zip(coords[::2], coords[1::2], strict=True)]
    turns = []
    for i, (x, y) in enumerate(points):
        u, v = points[(i+1) % 4]
        a, b = points[(i+2) % 4]
        turns.append((u-x)*(b-v) - (v-y)*(a-u))
    if not (min(turns) > 0 or max(turns) < 0):
        raise ValueError("Degenerate or crossed box")
    return points if turns[0] > 0 else [points[0], *points[:0:-1]]


def crop(image, coords):
    """Return a rectified patch and its normalized-patch to pixel transform."""
    p = polygon(coords, image.size)
    if math.dist(p[0], p[1]) < math.dist(p[1], p[2]):
        p = p[1:] + p[:1]
    a, b, c, d = p
    size = (round(math.dist(a, b)), round(math.dist(a, d)))
    if min(size) < 2:
        raise ValueError("Box too small")

    def original(u, v):
        return tuple((1-u)*(1-v)*a[i] + u*(1-v)*b[i] + u*v*c[i] + (1-u)*v*d[i]
                     for i in (0, 1))

    quad = tuple(k for pair in (a, d, c, b) for k in pair)
    return image.transform(size, Image.Transform.QUAD, quad, Image.Resampling.BILINEAR), original


def audit(root, products):
    entries, counts, images = [], {}, {}
    for split in EXPECTED:
        labels = root / "labels" / split
        files = sorted((root / "images" / split).glob("*.jpg"))
        if not files or {p.stem for p in files} != {p.stem for p in labels.glob("*.txt")}:
            raise ValueError("Missing images or unmatched labels")
        images[split] = len(files)
        counter = Counter()
        for path in files:
            key = path.relative_to(root).as_posix()
            fp = image_fingerprint(path.read_bytes())
            entries.append(dict(fp, split=split, image_path=key, product_id=products.get(key, key)))
            with Image.open(path) as image:
                image.load()
                for line in (labels / path.with_suffix(".txt").name).read_text().splitlines():
                    category, *coords = line.split()
                    if int(category) not in range(len(FIELDS)):
                        raise ValueError("Unknown class")
                    polygon(list(map(float, coords)), image.size)
                    counter[int(category)] += 1
        counts[split] = [counter[i] for i in range(len(FIELDS))]
    missing = sum(not products.get(e["image_path"]) for e in entries)
    leakage = check_leakage(entries)
    return dict(images=images, counts=counts, fields=FIELDS,
                matches_card=counts == EXPECTED and images == {"train": 635, "val": 159},
                exact_repeats=len(entries)-len({e["sha256"] for e in entries}),
                missing_product_ids=missing, product_overlap=len(leakage["product_overlaps"]),
                near_overlap=len(leakage["near_duplicate_overlaps"]))


def extract_product_group(filename: str) -> str:
    """Derive a conservative product grouping key from dataset filenames for leakage checks."""
    match = _PROD_RE.search(filename)
    if match:
        suffix = f":{match.group(2)}" if match.group(2) else ""
        return f"fk:{match.group(1)}{suffix}"
    base = filename.split(".rf.")[0]
    base = re.sub(r"_Ecom_\d+(?:-\d+-)?_jpg$", "", base, flags=re.IGNORECASE)
    base = re.sub(r"^\d+_", "", base)
    return f"other:{base}"


def _shoelace_area(pts: list[tuple[float, float]]) -> float:
    n = len(pts)
    return abs(sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))) / 2.0


def full_audit(root: Path, products: dict[str, str] | None = None) -> dict:
    """Run full integrity, OBB geometry, duplicate, near-duplicate, and leakage audit."""
    products = products or {}
    entries: list[dict] = []
    counts: dict[str, list[int]] = {}
    images_count: dict[str, int] = {}
    corrupted: list[dict] = []
    missing_labels: list[str] = []
    extra_labels: list[str] = []
    empty_labels: list[str] = []
    bad_boxes: list[dict] = []
    unknown_classes: list[dict] = []
    tiny_boxes: list[dict] = []
    box_area_vals: dict[str, list[float]] = defaultdict(list)
    box_angles: list[float] = []
    resolutions: list[tuple[int, int]] = []
    formats: Counter = Counter()
    modes: Counter = Counter()
    metadata_counts: dict[str, int] = {}
    metadata_mismatches = 0
    group_splits: dict[str, set[str]] = defaultdict(set)
    ean_splits: dict[str, set[str]] = defaultdict(set)

    for split in EXPECTED:
        img_dir = root / "images" / split
        lbl_dir = root / "labels" / split
        imgs = sorted(img_dir.glob("*.jpg"))
        lbls = sorted(lbl_dir.glob("*.txt"))
        img_stems = {p.stem for p in imgs}
        lbl_stems = {p.stem for p in lbls}
        missing_labels.extend(sorted(img_stems - lbl_stems))
        extra_labels.extend(sorted(lbl_stems - img_stems))
        images_count[split] = len(imgs)

        meta_path = img_dir / "metadata.jsonl"
        meta_by_name: dict[str, dict] = {}
        if meta_path.exists():
            for line in meta_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    obj = json.loads(line)
                    meta_by_name[obj["file_name"]] = obj
            metadata_counts[split] = len(meta_by_name)

        counter = Counter()
        for path in imgs:
            rel = path.relative_to(root).as_posix()
            fp = image_fingerprint(path.read_bytes())
            grp = products.get(rel) or extract_product_group(path.name)
            group_splits[grp].add(split)
            ean_match = _EAN_RE.search(path.name)
            if ean_match:
                ean_splits[ean_match.group(1)].add(split)
            entries.append(dict(fp, split=split, image_path=rel, product_id=grp))

            try:
                with Image.open(path) as im:
                    im.verify()
                with Image.open(path) as im:
                    im.load()
                    w, h = im.size
                    resolutions.append((w, h))
                    formats[im.format or "UNKNOWN"] += 1
                    modes[im.mode] += 1
            except Exception as exc:
                corrupted.append({"file": rel, "error": f"{type(exc).__name__}: {exc}"})
                continue

            lbl = lbl_dir / f"{path.stem}.txt"
            if not lbl.exists():
                continue
            lines = [ln.strip() for ln in lbl.read_text(encoding="utf-8").splitlines() if ln.strip()]
            if not lines:
                empty_labels.append(rel)
            if path.name in meta_by_name:
                mcats = meta_by_name[path.name].get("objects", {}).get("categories", [])
                if len(mcats) != len(lines):
                    metadata_mismatches += 1
            for idx, ln in enumerate(lines, 1):
                parts = ln.split()
                try:
                    cls_id = int(parts[0])
                    coords = [float(v) for v in parts[1:]]
                except Exception as exc:
                    bad_boxes.append({"file": rel, "line": idx, "error": str(exc)})
                    continue
                if cls_id not in range(len(FIELDS)):
                    unknown_classes.append({"file": rel, "line": idx, "class_id": cls_id})
                    continue
                counter[cls_id] += 1
                try:
                    pts = polygon(coords, (w, h))
                    rel_area = _shoelace_area(pts) / (w * h)
                    box_area_vals[FIELDS[cls_id]].append(rel_area)
                    if rel_area < 0.0001:
                        tiny_boxes.append({"file": rel, "line": idx, "field": FIELDS[cls_id], "rel_area": round(rel_area, 7)})
                    dx, dy = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
                    deg = abs(math.degrees(math.atan2(dy, dx))) % 180
                    deg = min(deg, 180 - deg)
                    box_angles.append(90 - deg if deg > 45 else deg)
                except Exception as exc:
                    bad_boxes.append({"file": rel, "line": idx, "error": str(exc)})
        counts[split] = [counter[i] for i in range(len(FIELDS))]

    by_sha: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for e in entries:
        by_sha[e["sha256"]].append((e["split"], e["image_path"]))
    exact_groups = {sha: items for sha, items in by_sha.items() if len(items) > 1}
    exact_cross = {sha: items for sha, items in exact_groups.items() if len({sp for sp, _ in items}) > 1}

    near_pairs = 0
    near_cross = 0
    for i in range(len(entries)):
        hi = entries[i]["dhash"]
        for j in range(i + 1, len(entries)):
            if hamming_distance(hi, entries[j]["dhash"]) <= 6:
                near_pairs += 1
                if entries[i]["split"] != entries[j]["split"]:
                    near_cross += 1

    prod_overlap = sum(1 for sps in group_splits.values() if len(sps) > 1)
    ean_overlap = sum(1 for sps in ean_splits.values() if len(sps) > 1)
    ws = sorted(w for w, _ in resolutions)
    hs = sorted(h for _, h in resolutions)
    mps = sorted((w * h) / 1e6 for w, h in resolutions)

    return {
        "revision": REVISION,
        "images": images_count,
        "total_images": sum(images_count.values()),
        "total_annotations": sum(sum(v) for v in counts.values()),
        "matches_card_totals": images_count == {"train": 635, "val": 159} and counts == EXPECTED,
        "metadata_jsonl_counts": metadata_counts,
        "metadata_annotation_count_mismatches": metadata_mismatches,
        "corrupted_files": corrupted,
        "missing_labels": missing_labels,
        "extra_labels": extra_labels,
        "empty_label_files": empty_labels,
        "bad_box_count": len(bad_boxes),
        "unknown_class_count": len(unknown_classes),
        "tiny_box_count": len(tiny_boxes),
        "formats": dict(formats),
        "modes": dict(modes),
        "unique_product_groups": len(group_splits),
        "unique_eans": len(ean_splits),
        "product_group_cross_split_overlap_count": prod_overlap,
        "ean_cross_split_overlap_count": ean_overlap,
        "exact_sha256_duplicate_groups": len(exact_groups),
        "exact_sha256_cross_split_groups": len(exact_cross),
        "near_dup_dhash_le6_pairs": near_pairs,
        "near_dup_dhash_le6_cross_split_pairs": near_cross,
        "resolution_summary": {
            "min_w": ws[0] if ws else 0,
            "median_w": int(statistics.median(ws)) if ws else 0,
            "max_w": ws[-1] if ws else 0,
            "min_h": hs[0] if hs else 0,
            "median_h": int(statistics.median(hs)) if hs else 0,
            "max_h": hs[-1] if hs else 0,
            "min_mp": round(mps[0], 2) if mps else 0.0,
            "median_mp": round(statistics.median(mps), 2) if mps else 0.0,
            "max_mp": round(mps[-1], 2) if mps else 0.0,
        },
        "obb_rotation_stats": {
            "boxes_gt_2deg": sum(1 for a in box_angles if a > 2.0),
            "boxes_gt_5deg": sum(1 for a in box_angles if a > 5.0),
            "boxes_gt_15deg": sum(1 for a in box_angles if a > 15.0),
            "median_deg": round(statistics.median(box_angles), 2) if box_angles else 0.0,
            "max_deg": round(max(box_angles), 2) if box_angles else 0.0,
        },
        "class_stats": [
            {
                "id": i,
                "field": name,
                "train": counts["train"][i],
                "val": counts["val"][i],
                "total": counts["train"][i] + counts["val"][i],
                "matches_card": counts["train"][i] == EXPECTED["train"][i] and counts["val"][i] == EXPECTED["val"][i],
                "median_rel_area": round(statistics.median(box_area_vals[name]), 4) if box_area_vals[name] else None,
            }
            for i, name in enumerate(FIELDS)
        ],
    }


def assisted(image, recognize, detections):
    """Consume model predictions only. Preserve baseline on conflicts for review."""
    result = recognize(image)
    for category, coords in detections:
        if category not in range(len(FIELDS)):
            continue
        key = FIELDS[category]
        try:
            patch, original = crop(image, coords)
        except ValueError:
            continue
        candidate = recognize(patch).get(key)
        if not candidate or candidate.get("issue") or not candidate.get("value"):
            continue
        prior = result.get(key) or {}
        if prior.get("value") and prior["value"] != candidate["value"]:
            result[key] = dict(prior, issue="Conflicting panel values")
        elif not prior.get("value") and not prior.get("issue"):
            corners = [original(u, v) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
            result[key] = dict(candidate, crop_pixels=corners)
    return result


def read_fields(image):
    from backend import vision

    buf = io.BytesIO()
    image.save(buf, format="PNG")
    result = vision.recognize(buf.getvalue(), "validation", {})
    fields = {}
    for f in vision.extract([result]):
        key = f["key"]
        fields[key] = dict(f, issue="Multiple candidates") if key in fields else f
    return fields


def yolo_adapter(model):
    """Caller supplies a loaded, authorized OBB model in dataset class order."""
    def run(image):
        boxes = model.predict(image, device="cpu", verbose=False)[0].obb
        if boxes is None:
            return read_fields(image)
        predictions = [(int(k), points.flatten().tolist())
                       for k, points in zip(boxes.cls.tolist(), boxes.xyxyxyxyn, strict=True)]
        return assisted(image, read_fields, predictions)
    return run


def compare(samples, engines, *, confidence_threshold: float = 0.85):
    """Run callable adapters on identical authorized validation inputs with separated metric groups.

    Never synthesizes compliance PASS/FAIL/false_fail scores from OCR text matching:
    compliance metrics remain NOT_EVALUATED unless reviewed expected/predicted outcomes exist.
    """
    from benchmarks.metrology_metrics import (
        _peak_rss_mb_self,
        evaluate_compliance_metrics,
        evaluate_field_metrics,
        evaluate_ocr_metrics,
        summarize_performance,
    )

    if not samples or any(s.get("split") != "val" or s.get("authorized") is not True
                          or s.get("verified") is not True or not s.get("truth") for s in samples):
        raise ValueError("Need authorized, transcribed validation samples")
    reports = {}
    for name, engine in engines.items():
        field_rows: dict[str, list[dict]] = defaultdict(list)
        ocr_rows: list[dict] = []
        compliance_rows: list[dict] = []
        latencies_s: list[float] = []
        cpu_total = 0.0
        for sample in samples:
            with Image.open(sample["path"]) as image:
                rgb = image.convert("RGB")
            start, clock = perf_counter(), process_time()
            fields = engine(rgb)
            latencies_s.append(perf_counter() - start)
            cpu_total += process_time() - clock

            truth_units = sample.get("truth_units") or {}
            raw_transcripts = sample.get("ocr_transcripts") or {}
            lang = sample.get("language") or "eng"
            for key, expected in sample["truth"].items():
                field = fields.get(key) or {}
                value = str(field.get("value") or "")
                raw_pred = str(field.get("raw") if field.get("raw") is not None else value)
                unit = str(field.get("unit") or "")
                conf = field.get("confidence")
                issue = bool(field.get("issue"))
                field_rows[key].append(
                    {
                        "expected_value": expected,
                        "expected_unit": str(truth_units.get(key) or ""),
                        "predicted_value": value,
                        "predicted_unit": unit,
                        "confidence": conf,
                        "issue": issue,
                    }
                )
                ocr_rows.append(
                    {
                        "expected_text": str(raw_transcripts.get(key, expected)),
                        "predicted_text": raw_pred,
                        "language": lang,
                    }
                )
            for comp_item in sample.get("compliance_truth") or []:
                pred_comp = (fields.get("_compliance") or {}).get(comp_item["rule_id"])
                if pred_comp:
                    compliance_rows.append(
                        {
                            "expected_status": comp_item["expected_status"],
                            "predicted_status": pred_comp,
                        }
                    )

        scores = {}
        for key, records in field_rows.items():
            fm = evaluate_field_metrics(records, confidence_threshold=confidence_threshold)
            om = evaluate_ocr_metrics(
                [
                    {
                        "expected_text": str(r["expected_value"]),
                        "predicted_text": str(r["predicted_value"]),
                        "language": "all",
                    }
                    for r in records
                ]
            )
            scores[key] = {
                "n_samples": fm["n_samples"],
                "precision": fm["precision"],
                "recall": fm["recall"],
                "f1": fm["f1"],
                "exact_match": fm["exact_normalized_match"],
                "unit_accuracy": fm["unit_accuracy"],
                "unverified_rate": fm["unverified_rate"],
                "cer": om["cer"],
                "wer": om["wer"],
                # Compliance error rates are strictly NOT_EVALUATED per field without reviewed outcomes.
                "false_pass_rate": None,
                "false_fail_rate": None,
            }
        perf = summarize_performance(
            latencies_s,
            init_time_s=0.0,
            cpu_s=cpu_total,
            peak_rss_mb=_peak_rss_mb_self(),
            isolated=False,
        )
        reports[name] = {
            # Backward-compatible top-level summary fields
            "wall_s": perf["wall_s"],
            "process_cpu_s": perf["cpu_s"],
            "peak_rss_mb": perf["peak_rss_mb"],
            # Separated Phase 6.1 metric groups
            "ocr": evaluate_ocr_metrics(ocr_rows),
            "fields": scores,
            "compliance": evaluate_compliance_metrics(compliance_rows),
            "performance": perf,
        }
    return reports


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--full"]
    folder = Path(args[0])
    groups = json.loads(Path(args[1]).read_text()) if len(args) > 1 else {}
    runner = full_audit if "--full" in sys.argv[1:] else audit
    print(json.dumps(runner(folder, groups), indent=2))
