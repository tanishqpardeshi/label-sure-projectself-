"""Dataset manifest validation, product-grouped splits, and near-duplicate leakage checks."""

from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from .vision_multi import PANELS, hamming_distance

CATEGORIES = (
    "snacks",
    "biscuits",
    "dairy",
    "beverages",
    "cosmetics",
    "grocery",
    "household",
    "imported",
)
QUALITY_LABELS = (
    "clean",
    "blurry",
    "glare",
    "low_light",
    "rotated",
    "skewed",
    "partial",
    "low_res",
)
SOURCE_TYPES = ("real", "synthetic", "challenging")
SPLITS = ("dev", "calibration", "test")
TARGET_PRODUCTS = 50
TARGET_IMAGES = 150


def load_manifest(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate_entry(entry: dict) -> list[str]:
    errors: list[str] = []
    for req in (
        "product_id",
        "image_path",
        "side",
        "category",
        "languages",
        "quality_label",
        "source_type",
        "expected_fields",
    ):
        if req not in entry:
            errors.append(f"missing required field '{req}'")
    if entry.get("side") not in PANELS:
        errors.append(f"invalid side '{entry.get('side')}'")
    if entry.get("category") not in CATEGORIES:
        errors.append(f"invalid category '{entry.get('category')}'")
    if entry.get("quality_label") not in QUALITY_LABELS:
        errors.append(f"invalid quality_label '{entry.get('quality_label')}'")
    if entry.get("source_type") not in SOURCE_TYPES:
        errors.append(f"invalid source_type '{entry.get('source_type')}'")
    if entry.get("split") is not None and entry.get("split") not in SPLITS:
        errors.append(f"invalid split '{entry.get('split')}'")
    langs = entry.get("languages")
    if not isinstance(langs, list) or not langs:
        errors.append("languages must be a non-empty list")
    boxes = entry.get("evidence_boxes") or {}
    if not isinstance(boxes, dict):
        errors.append("evidence_boxes must be an object")
    else:
        for k, b in boxes.items():
            if (
                not isinstance(b, list)
                or len(b) != 4
                or not all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in b)
            ):
                errors.append(f"invalid evidence box for '{k}'")
    return errors


def assign_product_splits(
    entries: list[dict],
    *,
    dev: float = 0.5,
    calibration: float = 0.2,
    test: float = 0.3,
    seed: int = 42,
    near_dup_distance: int = 6,
) -> list[dict]:
    """Assign dev/calibration/test splits grouped by product_id and near-duplicate dHash."""
    if not abs((dev + calibration + test) - 1.0) < 1e-6:
        raise ValueError("Split fractions must sum to 1.0.")

    # Union-find grouping by product_id AND near-duplicate image hash.
    parent: dict[str, str] = {}

    def find(x: str) -> str:
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    pids = [e["product_id"] for e in entries]
    for pid in pids:
        find(pid)
    for i in range(len(entries)):
        hi = entries[i].get("dhash")
        if not hi:
            continue
        for j in range(i + 1, len(entries)):
            hj = entries[j].get("dhash")
            if hj and hamming_distance(hi, hj) <= near_dup_distance:
                union(entries[i]["product_id"], entries[j]["product_id"])

    groups: dict[str, list[dict]] = defaultdict(list)
    for entry in entries:
        groups[find(entry["product_id"])].append(entry)

    group_keys = sorted(groups.keys())
    rng = random.Random(seed)
    rng.shuffle(group_keys)

    n = len(group_keys)
    n_dev = int(round(n * dev))
    n_cal = int(round(n * calibration))
    out: list[dict] = []
    for idx, gkey in enumerate(group_keys):
        if idx < n_dev:
            split = "dev"
        elif idx < n_dev + n_cal:
            split = "calibration"
        else:
            split = "test"
        for item in groups[gkey]:
            out.append({**item, "split": split})
    return out


def check_leakage(entries: list[dict], *, near_dup_distance: int = 6) -> dict:
    """Verify no product_id or near-duplicate dHash leaks across splits."""
    product_splits: dict[str, set[str]] = defaultdict(set)
    for e in entries:
        sp = e.get("split")
        if sp:
            product_splits[e["product_id"]].add(sp)
    product_overlaps = {
        pid: sorted(sps) for pid, sps in product_splits.items() if len(sps) > 1
    }

    hash_overlaps: list[dict] = []
    for i in range(len(entries)):
        a = entries[i]
        if not a.get("dhash") or not a.get("split"):
            continue
        for j in range(i + 1, len(entries)):
            b = entries[j]
            if not b.get("dhash") or not b.get("split") or a["split"] == b["split"]:
                continue
            dist = hamming_distance(a["dhash"], b["dhash"])
            if dist <= near_dup_distance:
                hash_overlaps.append(
                    {
                        "a": a["image_path"],
                        "b": b["image_path"],
                        "splits": [a["split"], b["split"]],
                        "distance": dist,
                    }
                )

    return {
        "leak_free": not product_overlaps and not hash_overlaps,
        "product_overlaps": product_overlaps,
        "near_duplicate_overlaps": hash_overlaps,
    }


def summarize_dataset(entries: list[dict]) -> dict:
    """Summarize coverage honestly separating real commercial photos from synthetic sets."""
    real_entries = [e for e in entries if e.get("source_type") == "real"]
    synth_entries = [e for e in entries if e.get("source_type") != "real"]
    return {
        "total_images": len(entries),
        "total_products": len({e["product_id"] for e in entries}),
        "real_images": len(real_entries),
        "real_products": len({e["product_id"] for e in real_entries}),
        "synthetic_or_challenging_images": len(synth_entries),
        "meets_initial_target": (
            len({e["product_id"] for e in real_entries}) >= TARGET_PRODUCTS
            and len(real_entries) >= TARGET_IMAGES
        ),
        "target_products": TARGET_PRODUCTS,
        "target_images": TARGET_IMAGES,
        "by_category": dict(Counter(e.get("category", "unknown") for e in entries)),
        "by_quality": dict(Counter(e.get("quality_label", "unknown") for e in entries)),
        "by_split": dict(Counter(e.get("split", "unassigned") for e in entries)),
        "by_language": dict(
            Counter(lang for e in entries for lang in e.get("languages", []))
        ),
    }


def validate_box_quad(box: dict) -> list[tuple[float, float]]:
    """Validate and return four CCW normalized corners for xywh_norm_4 or obb_norm_8."""
    import math

    fmt = box.get("format")
    coords = box.get("coords")
    if fmt == "xywh_norm_4":
        if not isinstance(coords, list) or len(coords) != 4:
            raise ValueError("xywh_norm_4 expects 4 numbers")
        x, y, w, h = (float(v) for v in coords)
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0 and w > 0 and h > 0 and x + w <= 1.001 and y + h <= 1.001):
            raise ValueError("xywh_norm_4 out of bounds")
        return [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    if fmt == "obb_norm_8":
        if not isinstance(coords, list) or len(coords) != 8:
            raise ValueError("obb_norm_8 expects 8 numbers")
        vals = [float(v) for v in coords]
        if not all(0.0 <= v <= 1.0 and math.isfinite(v) for v in vals):
            raise ValueError("obb_norm_8 out of bounds")
        pts = [(vals[i], vals[i + 1]) for i in range(0, 8, 2)]
        turns = []
        for i in range(4):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % 4]
            cx, cy = pts[(i + 2) % 4]
            turns.append((bx - ax) * (cy - by) - (by - ay) * (cx - bx))
        if not (min(turns) > 0 or max(turns) < 0):
            raise ValueError("Degenerate or self-intersecting OBB polygon")
        return pts if turns[0] > 0 else [pts[0], *pts[:0:-1]]
    raise ValueError(f"Unsupported box format: {fmt!r}")


_REQUIRED_GT_KEYS = (
    "record_id",
    "product_id",
    "image_path",
    "side",
    "category",
    "languages",
    "source_type",
    "image_rights",
    "split_lock",
    "detection_boxes",
    "ocr_transcripts",
    "normalized_fields",
    "expected_compliance",
)
_COMPLIANCE_STATUSES = {"PASS", "FAIL", "WARNING", "UNVERIFIED", "NOT_APPLICABLE", "EXEMPT"}


def validate_ground_truth_record(
    record: dict,
    *,
    expected_split: str | None = "calibration",
    allow_frozen_test: bool = False,
    require_human_verified: bool = True,
) -> list[str]:
    """Validate a single record against the four-layer OCR and compliance schema."""
    errors: list[str] = []
    if not isinstance(record, dict):
        return ["record must be an object"]
    for key in _REQUIRED_GT_KEYS:
        if key not in record:
            errors.append(f"missing required key '{key}'")
    if errors:
        return errors
    for key in ("record_id", "product_id", "image_path"):
        if not isinstance(record[key], str) or not record[key].strip():
            errors.append(f"{key} must be a nonempty string")
    if record.get("side") not in PANELS:
        errors.append(f"invalid side '{record.get('side')}'")
    if record.get("category") not in CATEGORIES:
        errors.append(f"invalid category '{record.get('category')}'")
    if not isinstance(record.get("languages"), list) or not record["languages"]:
        errors.append("languages must be a non-empty list")

    rights = record.get("image_rights")
    if not isinstance(rights, dict) or rights.get("authorized") is not True:
        errors.append("image_rights.authorized must be true")

    if isinstance(rights, dict) and rights.get("provenance_status") == "UNRESOLVED_IMAGE_RIGHTS":
        errors.append("Image provenance unresolved")

    split_lock = record.get("split_lock")
    if not isinstance(split_lock, dict):
        errors.append("split_lock must be an object")
    else:
        sp = split_lock.get("split")
        group = split_lock.get("group_key")
        if not isinstance(group, str) or not group.strip():
            errors.append("Missing split group")
        if type(split_lock.get("frozen")) is not bool:
            errors.append("Invalid frozen flag")
        if require_human_verified and sp == "test" and not split_lock.get("frozen"):
            errors.append("Test data must be frozen before evaluation")
        if sp not in SPLITS:
            errors.append(f"invalid split_lock.split '{sp}'")
        if sp == "test" and split_lock.get("frozen") is True and not allow_frozen_test:
            errors.append("frozen test split is locked and cannot be accessed during tuning/validation")
        if expected_split is not None and sp != expected_split:
            errors.append(f"split '{sp}' does not match expected split '{expected_split}'")

    boxes = record.get("detection_boxes")
    if not isinstance(boxes, list):
        errors.append("detection_boxes must be a list")
    else:
        for idx, box in enumerate(boxes):
            if not isinstance(box, dict) or box.get("format") not in ("obb_norm_8", "xywh_norm_4") or not box.get("class_name"):
                errors.append(f"detection_boxes[{idx}] malformed")
                continue
            try:
                validate_box_quad(box)
            except Exception as exc:
                errors.append(f"detection_boxes[{idx}] invalid geometry: {exc}")

    transcripts = record.get("ocr_transcripts")
    if require_human_verified and not transcripts:
        errors.append("No human-verified transcripts")
    if not isinstance(transcripts, list):
        errors.append("ocr_transcripts must be a list")
    else:
        for idx, tr in enumerate(transcripts):
            if not isinstance(tr, dict):
                errors.append(f"ocr_transcripts[{idx}] malformed")
                continue
            for req in ("field_key", "raw_text", "script", "verified_by_human", "legible"):
                if req not in tr:
                    errors.append(f"ocr_transcripts[{idx}] missing '{req}'")
            if require_human_verified and tr.get("verified_by_human") is not True:
                errors.append(f"ocr_transcripts[{idx}] is not human-verified")

    norm = record.get("normalized_fields")
    if require_human_verified and not norm:
        errors.append("Missing normalized fields")
    if not isinstance(norm, dict):
        errors.append("normalized_fields must be an object")
    else:
        for k, v in norm.items():
            if not isinstance(v, dict) or not {"value", "unit", "present"}.issubset(v.keys()):
                errors.append(f"normalized_fields['{k}'] malformed")

    comp = record.get("expected_compliance")
    if not isinstance(comp, dict) or comp.get("rule_pack_status") not in (
        "SYNTHETIC_DEMO",
        "DRAFT_SANDBOX_ONLY",
        "APPROVED_ACTIVE",
    ):
        errors.append("expected_compliance malformed")
    elif not isinstance(comp.get("expectations"), list):
        errors.append("expected_compliance.expectations must be a list")
    else:
        for idx, exp in enumerate(comp["expectations"]):
            if (
                not isinstance(exp, dict)
                or not exp.get("rule_id")
                or exp.get("expected_status") not in _COMPLIANCE_STATUSES
            ):
                errors.append(f"expected_compliance.expectations[{idx}] malformed")
    return errors
