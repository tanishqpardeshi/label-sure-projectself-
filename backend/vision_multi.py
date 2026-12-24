"""Multi-image panel tracking, duplicate detection, quality ranking, and conflict summaries."""

from __future__ import annotations

import hashlib
import io

from PIL import Image

PANELS = ("Front", "Back", "Left", "Right", "Top", "Bottom", "Side", "Other")
CONFLICT_KEYS = (
    "mrp",
    "net_quantity",
    "batch",
    "manufacture_date",
    "packing_date",
    "use_by",
    "best_before",
    "product_name",
    "variant",
)


def image_fingerprint(data: bytes) -> dict:
    """Compute exact SHA-256 and 64-bit difference hash (dHash) for duplicate checks."""
    sha256 = hashlib.sha256(data).hexdigest()
    with Image.open(io.BytesIO(data)) as img:
        gray = img.convert("L").resize((9, 8), Image.Resampling.BILINEAR)
        px = list(gray.get_flattened_data() if hasattr(gray, "get_flattened_data") else gray.getdata())
    bits = 0
    for row in range(8):
        offset = row * 9
        for col in range(8):
            bits = (bits << 1) | (1 if px[offset + col] < px[offset + col + 1] else 0)
    return {"sha256": sha256, "dhash": f"{bits:016x}"}


def hamming_distance(a: str, b: str) -> int:
    """Bitwise Hamming distance between two hex dHash strings."""
    if not a or not b or len(a) != len(b):
        return 64
    return (int(a, 16) ^ int(b, 16)).bit_count()


def find_duplicates(images: list[dict], *, max_distance: int = 6) -> list[dict]:
    """Identify exact and near-duplicate images within one analysis submission."""
    duplicates: list[dict] = []
    for idx in range(len(images)):
        a = images[idx]
        for jdx in range(idx + 1, len(images)):
            b = images[jdx]
            if a.get("sha256") and a.get("sha256") == b.get("sha256"):
                duplicates.append(
                    {
                        "type": "exact",
                        "image_ids": [a["id"], b["id"]],
                        "panels": [a.get("panel", ""), b.get("panel", "")],
                        "distance": 0,
                    }
                )
            elif a.get("dhash") and b.get("dhash"):
                dist = hamming_distance(a["dhash"], b["dhash"])
                if dist <= max_distance:
                    duplicates.append(
                        {
                            "type": "near",
                            "image_ids": [a["id"], b["id"]],
                            "panels": [a.get("panel", ""), b.get("panel", "")],
                            "distance": dist,
                        }
                    )
    return duplicates


def _panel_name(label: str) -> str:
    clean = (label or "").strip().title()
    return clean if clean in PANELS else "Other"


def analyze_panel_set(
    images: list[dict],
    fields: list[dict],
    ocr_results: list[dict] | None = None,
) -> dict:
    """Summarize multi-panel coverage, duplicate photos, conflicts, and retake hints."""
    ocr_by_id = {r["image_id"]: r for r in (ocr_results or []) if "image_id" in r}
    present_panels = sorted({_panel_name(i.get("panel", "")) for i in images})

    quality_ranking = []
    for img in images:
        res = ocr_by_id.get(img["id"], {})
        q = res.get("quality") or {}
        quality_ranking.append(
            {
                "image_id": img["id"],
                "panel": _panel_name(img.get("panel", "")),
                "quality_score": q.get("quality_score"),
                "issues": list(q.get("issues") or []),
            }
        )
    quality_ranking.sort(
        key=lambda row: (-1.0 if row["quality_score"] is None else -row["quality_score"])
    )

    found_keys = {f["key"] for f in fields if f.get("value")}
    missing_prompts: list[str] = []
    if "Back" not in present_panels and not ({"mrp", "manufacturer"} <= found_keys):
        missing_prompts.append(
            "Capture the back panel for MRP, dates, and manufacturer details."
        )
    if "mrp" not in found_keys:
        missing_prompts.append("Capture the price declaration (MRP) clearly.")
    if "net_quantity" not in found_keys:
        missing_prompts.append("Capture the net quantity declaration on the front or side panel.")

    # Group distinct extracted candidates per critical key.
    grouped: dict[str, list[dict]] = {}
    for f in fields:
        if f["key"] in CONFLICT_KEYS:
            grouped.setdefault(f["key"], []).append(f)

    region_to_image = {}
    for res in ocr_results or []:
        for line in res.get("lines", []):
            region_to_image[line["id"]] = res.get("image_id", line.get("image_id", ""))

    conflicts: list[dict] = []
    variant_mismatch = False
    for key, items in grouped.items():
        if len(items) > 1:
            rids = [rid for item in items for rid in item.get("region_ids", [])]
            img_ids = list(
                dict.fromkeys(region_to_image[rid] for rid in rids if rid in region_to_image)
            )
            conflicts.append(
                {
                    "key": key,
                    "values": [
                        {"value": i.get("value") or i.get("raw", ""), "unit": i.get("unit", "")}
                        for i in items
                    ],
                    "image_ids": img_ids,
                    "region_ids": rids,
                }
            )
            if key in ("product_name", "variant"):
                variant_mismatch = True

    duplicates = find_duplicates(images)
    notices: list[str] = []
    if duplicates:
        notices.append(
            f"{len(duplicates)} duplicate or near-duplicate photo pair(s) detected. Capture distinct sides of the package."
        )
    if variant_mismatch:
        notices.append(
            "Different product names or variants were read across photos. Do not mix separate variants in one scan."
        )
    notices.extend(missing_prompts)

    # Best available evidence mapping per field key.
    best_evidence: dict[str, str] = {}
    q_map = {row["image_id"]: row["quality_score"] or 0.0 for row in quality_ranking}
    for f in fields:
        best_img = None
        best_score = -1.0
        for rid in f.get("region_ids", []):
            iid = region_to_image.get(rid)
            if iid and q_map.get(iid, 0.0) > best_score:
                best_score = q_map.get(iid, 0.0)
                best_img = iid
        if best_img:
            best_evidence[f["key"]] = best_img

    return {
        "panels_present": present_panels,
        "quality_ranking": quality_ranking,
        "duplicates": duplicates,
        "conflicts": conflicts,
        "variant_mismatch": variant_mismatch,
        "missing_prompts": missing_prompts,
        "best_evidence": best_evidence,
        "notices": notices,
    }
