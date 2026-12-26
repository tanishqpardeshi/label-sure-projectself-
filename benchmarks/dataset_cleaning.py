"""Deterministic dataset cleaning, product/barcode/duplicate grouping, and leakage-free splitting.

Never mutates or deletes original dataset files. Produces versioned split manifests
with separate before/after leakage statistics, ambiguous near-duplicate review queues,
and explicit image-rights metadata.
"""

from __future__ import annotations

import json
import random
import re
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image

from backend.vision_multi import hamming_distance, image_fingerprint
from benchmarks.metrology import (
    EXPECTED,
    FIELDS,
    REVISION,
    extract_product_group,
    polygon,
)

_EAN_RE = re.compile(r"Flipkart_Input_(?:hres_)?([0-9]{6,14})_")


def extract_ean(filename: str) -> str | None:
    """Extract embedded numeric EAN/GTIN barcode from e-commerce listing filenames."""
    match = _EAN_RE.search(filename)
    return match.group(1) if match else None


class _UnionFind:
    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, x: str) -> str:
        self.parent.setdefault(x, x)
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def _collect_records(root: Path) -> list[dict]:
    records: list[dict] = []
    for split in ("train", "val"):
        img_dir = root / "images" / split
        lbl_dir = root / "labels" / split
        if not img_dir.exists():
            continue
        for path in sorted(img_dir.glob("*.jpg")):
            rel = path.relative_to(root).as_posix()
            raw = path.read_bytes()
            fp = image_fingerprint(raw)
            with Image.open(path) as im:
                im.load()
                size = im.size
            lbl = lbl_dir / f"{path.stem}.txt"
            class_counts = [0] * len(FIELDS)
            bad_boxes = 0
            if lbl.exists():
                for line in lbl.read_text(encoding="utf-8").splitlines():
                    parts = line.split()
                    if not parts:
                        continue
                    try:
                        cls_id = int(parts[0])
                        coords = [float(v) for v in parts[1:]]
                        if cls_id not in range(len(FIELDS)):
                            bad_boxes += 1
                            continue
                        polygon(coords, size)
                        class_counts[cls_id] += 1
                    except Exception:
                        bad_boxes += 1
            records.append(
                {
                    "image_path": rel,
                    "filename": path.name,
                    "original_split": split,
                    "sha256": fp["sha256"],
                    "dhash": fp["dhash"],
                    "width": size[0],
                    "height": size[1],
                    "ean": extract_ean(path.name),
                    "product_group": extract_product_group(path.name),
                    "class_counts": class_counts,
                    "annotation_count": sum(class_counts),
                    "bad_boxes": bad_boxes,
                }
            )
    return records


def _split_stats(records: list[dict], split_key: str, *, near_dup_distance: int = 6) -> dict:
    by_split: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        by_split[rec[split_key]].append(rec)

    class_totals: dict[str, list[int]] = {}
    for sp, items in sorted(by_split.items()):
        totals = [0] * len(FIELDS)
        for it in items:
            for i, c in enumerate(it["class_counts"]):
                totals[i] += c
        class_totals[sp] = totals

    def _overlaps(key_fn) -> int:
        seen: dict[str, set[str]] = defaultdict(set)
        for rec in records:
            k = key_fn(rec)
            if k:
                seen[k].add(rec[split_key])
        return sum(1 for sps in seen.values() if len(sps) > 1)

    near_total = 0
    near_cross = 0
    for i in range(len(records)):
        hi = records[i]["dhash"]
        si = records[i][split_key]
        for j in range(i + 1, len(records)):
            if hamming_distance(hi, records[j]["dhash"]) <= near_dup_distance:
                near_total += 1
                if si != records[j][split_key]:
                    near_cross += 1

    return {
        "images": {sp: len(items) for sp, items in sorted(by_split.items())},
        "annotations": {sp: sum(class_totals[sp]) for sp in sorted(by_split)},
        "class_counts": {
            sp: {FIELDS[i]: class_totals[sp][i] for i in range(len(FIELDS))}
            for sp in sorted(by_split)
        },
        "product_group_cross_split_overlaps": _overlaps(lambda r: r["product_group"]),
        "ean_cross_split_overlaps": _overlaps(lambda r: r["ean"]),
        "exact_sha256_cross_split_overlaps": _overlaps(lambda r: r["sha256"]),
        "near_dup_le6_total_pairs": near_total,
        "near_dup_le6_cross_split_pairs": near_cross,
    }


def build_cleaned_splits(
    records: list[dict],
    *,
    val_ratio: float = 0.20,
    seed: int = 42,
    near_dup_distance: int = 6,
    ambiguous_max_distance: int = 10,
) -> dict:
    """Group records by SHA-256, EAN, product_group, and dHash<=6, then assign ~80/20 splits.

    Ambiguous near-duplicate pairs (near_dup_distance < d <= ambiguous_max_distance) are NOT
    silently merged; they are emitted in `ambiguous_near_dup_review` for human review.
    """
    if not 0.05 <= val_ratio <= 0.5:
        raise ValueError("val_ratio must lie in [0.05, 0.5].")

    uf = _UnionFind()
    for rec in records:
        uf.find(rec["image_path"])

    # 1. Exact SHA-256 grouping
    by_sha: dict[str, list[str]] = defaultdict(list)
    for rec in records:
        by_sha[rec["sha256"]].append(rec["image_path"])
    exact_dup_groups = [sorted(v) for v in by_sha.values() if len(v) > 1]
    for paths in exact_dup_groups:
        for other in paths[1:]:
            uf.union(paths[0], other)

    # 2. Verified embedded EAN/GTIN barcode grouping
    by_ean: dict[str, list[str]] = defaultdict(list)
    for rec in records:
        if rec["ean"]:
            by_ean[rec["ean"]].append(rec["image_path"])
    for paths in by_ean.values():
        for other in paths[1:]:
            uf.union(paths[0], other)

    # 3. Filename-derived product group grouping
    by_grp: dict[str, list[str]] = defaultdict(list)
    for rec in records:
        by_grp[rec["product_group"]].append(rec["image_path"])
    for paths in by_grp.values():
        for other in paths[1:]:
            uf.union(paths[0], other)

    # 4. Perceptual dHash near-duplicate grouping (<= near_dup_distance) and ambiguous review queue
    ambiguous_review: list[dict] = []
    near_pairs: list[dict] = []
    for i in range(len(records)):
        a = records[i]
        for j in range(i + 1, len(records)):
            b = records[j]
            dist = hamming_distance(a["dhash"], b["dhash"])
            if dist <= near_dup_distance:
                uf.union(a["image_path"], b["image_path"])
                near_pairs.append(
                    {
                        "a": a["image_path"],
                        "b": b["image_path"],
                        "distance": dist,
                        "same_sha": a["sha256"] == b["sha256"],
                    }
                )
            elif dist <= ambiguous_max_distance:
                ambiguous_review.append(
                    {
                        "a": a["image_path"],
                        "b": b["image_path"],
                        "distance": dist,
                        "same_ean": bool(a["ean"] and a["ean"] == b["ean"]),
                        "same_product_group": a["product_group"] == b["product_group"],
                    }
                )

    clusters: dict[str, list[dict]] = defaultdict(list)
    for rec in records:
        clusters[uf.find(rec["image_path"])].append(rec)

    # Deterministic minority-class-aware greedy stratified group split.
    total_images = len(records)
    target_val_images = total_images * val_ratio
    global_cls = [sum(r["class_counts"][i] for r in records) for i in range(len(FIELDS))]
    target_val_cls = [c * val_ratio for c in global_cls]

    rng = random.Random(seed)
    cluster_items = []
    for ckey in sorted(clusters):
        members = sorted(clusters[ckey], key=lambda r: r["image_path"])
        cls_sum = [sum(m["class_counts"][i] for m in members) for i in range(len(FIELDS))]
        cluster_items.append((ckey, members, cls_sum, rng.random()))

    # Prioritize clusters containing the rarest classes first (e.g. unit_price, origin),
    # breaking ties deterministically using seeded random order.
    rarity_order = sorted(range(len(FIELDS)), key=lambda i: (global_cls[i], i))
    rarest_weight = {cid: (len(FIELDS) - rank) for rank, cid in enumerate(rarity_order)}

    def _cluster_sort_key(item):
        _ckey, members, cls_sum, tie = item
        rarity_score = sum(rarest_weight[i] * (1 if cls_sum[i] > 0 else 0) for i in range(len(FIELDS)))
        return (-rarity_score, -len(members), tie)

    cluster_items.sort(key=_cluster_sort_key)

    val_images = 0
    val_cls = [0] * len(FIELDS)
    assigned_records: list[dict] = []
    cluster_assignments: dict[str, str] = {}

    for ckey, members, cls_sum, _tie in cluster_items:
        # Compare weighted relative class + image error if placed in val vs train.
        err_keep = 0.0
        err_add = 0.0
        for i in range(len(FIELDS)):
            denom = max(1.0, target_val_cls[i])
            err_keep += ((val_cls[i] - target_val_cls[i]) / denom) ** 2
            err_add += ((val_cls[i] + cls_sum[i] - target_val_cls[i]) / denom) ** 2
        img_denom = max(1.0, target_val_images)
        err_keep += 2.0 * (((val_images - target_val_images) / img_denom) ** 2)
        err_add += 2.0 * (((val_images + len(members) - target_val_images) / img_denom) ** 2)

        split = "val" if err_add < err_keep else "train"
        if split == "val":
            val_images += len(members)
            for i in range(len(FIELDS)):
                val_cls[i] += cls_sum[i]
        cluster_assignments[ckey] = split
        for m in members:
            assigned_records.append(
                {
                    **m,
                    "cleaned_split": split,
                    "cluster_id": f"cl-{hash_short(ckey)}",
                }
            )

    before_stats = _split_stats(assigned_records, "original_split", near_dup_distance=near_dup_distance)
    after_stats = _split_stats(assigned_records, "cleaned_split", near_dup_distance=near_dup_distance)

    ambiguous_cross_after = sum(
        1
        for pair in ambiguous_review
        if cluster_assignments[uf.find(pair["a"])] != cluster_assignments[uf.find(pair["b"])]
    )

    # Identify exact duplicate canonical vs redundant entries (never deleted from disk!).
    canonical_paths: set[str] = set()
    redundant_exact_paths: list[str] = []
    for paths in exact_dup_groups:
        canonical_paths.add(paths[0])
        redundant_exact_paths.extend(paths[1:])

    return {
        "pipeline_version": "6.1.0",
        "generated_at": datetime.now(UTC).isoformat(),
        "dataset_id": "arnavgrao/LegalMetrologyDataset",
        "pinned_revision": REVISION,
        "seed": seed,
        "target_val_ratio": val_ratio,
        "near_dup_distance": near_dup_distance,
        "ambiguous_max_distance": ambiguous_max_distance,
        "total_images": total_images,
        "total_annotations": sum(r["annotation_count"] for r in records),
        "total_clusters": len(clusters),
        "exact_duplicate_groups": exact_dup_groups,
        "redundant_exact_duplicate_paths": sorted(redundant_exact_paths),
        "near_dup_grouped_pairs_count": len(near_pairs),
        "ambiguous_near_dup_review_count": len(ambiguous_review),
        "ambiguous_near_dup_cross_split_after": ambiguous_cross_after,
        "ambiguous_near_dup_review_sample": ambiguous_review[:25],
        "source_files_modified": False,
        "final_test_split_reserved_for": "independently_authorized_real_commercial_photos",
        "rights_assessment": {
            "repository_licence": "MIT (declared on Hugging Face dataset card)",
            "annotation_licence": "MIT (declared on dataset card; no separate CLA/license file)",
            "image_provenance": "Mixed: 608 Flipkart_Input e-commerce listing images + 186 camera/WhatsApp captures (observed at revision 93082956)",
            "third_party_image_rights": "UNRESOLVED_IMAGE_RIGHTS",
            "training_permission": "BLOCKED_PENDING_RIGHTS_REVIEW",
            "redistribution_permission": "DENIED_UNTIL_VERIFIED",
            "commercial_usage": "PROHIBITED_UNTIL_VERIFIED",
        },
        "before": before_stats,
        "after": after_stats,
        "leak_free_after": (
            after_stats["product_group_cross_split_overlaps"] == 0
            and after_stats["ean_cross_split_overlaps"] == 0
            and after_stats["exact_sha256_cross_split_overlaps"] == 0
            and after_stats["near_dup_le6_cross_split_pairs"] == 0
        ),
        "entries": [
            {
                "image_path": r["image_path"],
                "original_split": r["original_split"],
                "cleaned_split": r["cleaned_split"],
                "cluster_id": r["cluster_id"],
                "product_group": r["product_group"],
                "ean": r["ean"],
                "sha256": r["sha256"],
                "dhash": r["dhash"],
                "is_exact_duplicate_copy": r["image_path"] in redundant_exact_paths,
            }
            for r in sorted(assigned_records, key=lambda x: x["image_path"])
        ],
    }


def hash_short(value: str) -> str:
    import hashlib

    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]


def run_cleaning_pipeline(
    root: Path,
    out_manifest: Path,
    *,
    val_ratio: float = 0.20,
    seed: int = 42,
) -> dict:
    records = _collect_records(root)
    manifest = build_cleaned_splits(records, val_ratio=val_ratio, seed=seed)
    # Record expected card match cleanly for traceability.
    manifest["matches_card_totals"] = (
        manifest["before"]["images"] == {"train": 635, "val": 159}
        and [manifest["before"]["class_counts"]["train"][f] for f in FIELDS] == EXPECTED["train"]
        and [manifest["before"]["class_counts"]["val"][f] for f in FIELDS] == EXPECTED["val"]
    )
    out_manifest.parent.mkdir(parents=True, exist_ok=True)
    out_manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    # Print sanitized summary (counts only, no image bytes).
    return {
        k: v
        for k, v in manifest.items()
        if k not in ("entries", "ambiguous_near_dup_review_sample")
    }


if __name__ == "__main__":
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".local/hf_legal_metrology")
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src / "_cleaned_split_v1.json"
    summary = run_cleaning_pipeline(src, dst)
    print(json.dumps(summary, indent=2))
