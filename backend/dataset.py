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
