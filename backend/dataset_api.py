"""Maintainer-only real-world dataset collection and four-layer annotation API.

Stores private photographs and annotation JSON strictly under storage.ROOT/datasets/collection
(never inside Git-tracked paths or public static routes). Reuses existing authentication,
image fingerprinting, quality assessment (blur/glare/low-light), and optional OCR pre-annotation.
"""

from __future__ import annotations

import io
import json
import os
import re
from datetime import UTC, datetime
from functools import wraps
from pathlib import Path
from threading import RLock
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import Response
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from . import core, storage, vision, vision_preprocess
from .dataset import CATEGORIES, TARGET_IMAGES, TARGET_PRODUCTS
from .models import User
from .vision_multi import PANELS, image_fingerprint

router = APIRouter(prefix="/api/dataset", tags=["Dataset Collection"])
_PRODUCT_ID_RE = re.compile(r"^REAL-[0-9]{4,}$")
_RECORD_ID_RE = re.compile(r"^[a-f0-9]{16,32}$")
_MAX_UPLOAD_BYTES = int(os.getenv("MAX_IMAGE_BYTES", "").strip() or "10485760")
SplitName = Literal["dev", "calibration", "test"]
ProvenanceName = Literal[
    "TEAM_CAPTURED_AUTHORIZED",
    "LICENSED_THIRD_PARTY",
    "UNRESOLVED_IMAGE_RIGHTS",
    "SYNTHETIC_GENERATED",
]


def _maintainer(user: Annotated[User, Depends(core.current)]) -> User:
    core.allow(user, "maintainer")
    return user


AdminUser = Annotated[User, Depends(_maintainer)]


def _collection_root() -> Path:
    root = Path(storage.ROOT) / "datasets" / "collection"
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    (root / "images").mkdir(parents=True, exist_ok=True, mode=0o700)
    return root


def _state_path() -> Path:
    return _collection_root() / "state.json"


def _load_state() -> dict:
    path = _state_path()
    if not path.exists():
        return {"next_product_seq": 1, "products": {}, "records": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def _save_state(state: dict) -> None:
    path = _state_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


_writer = RLock()


def _serialized(fn):
    """Serialize local read-modify-write operations, including across POSIX workers."""
    @wraps(fn)
    def call(*args, **kwargs):
        with _writer, (_collection_root() / ".writer.lock").open("a") as lock:
            if os.name == "posix":
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX)
            return fn(*args, **kwargs)
    return call


def _check_split(state, item):
    lock = item["split_lock"]
    for existing in (*state["products"].values(), *state["records"].values()):
        other = existing["split_lock"]
        same_product = item["product_id"] == existing["product_id"]
        same_group = lock["group_key"].strip().casefold() == other["group_key"].strip().casefold()
        if (same_product or same_group) and lock["split"] != other["split"]:
            raise HTTPException(409, "Product or barcode already belongs to another split.")
        if same_product and not same_group:
            raise HTTPException(409, "Product grouping cannot be changed during import.")
        if existing.get("record_id") and item.get("record_id") != existing["record_id"]:
            same_hash = item.get("sha256") and item["sha256"] == existing.get("sha256")
            if same_hash or item.get("image_path") == existing["image_path"]:
                raise HTTPException(409, "Image already registered.")


def _completeness(rec: dict) -> dict:
    missing: list[str] = []
    if not rec.get("image_rights", {}).get("authorized"):
        missing.append("authorization")
    if not rec.get("ocr_transcripts"):
        missing.append("ocr_transcripts")
    elif not all(t.get("verified_by_human") for t in rec["ocr_transcripts"]):
        missing.append("human_verification")
    if not rec.get("normalized_fields"):
        missing.append("normalized_fields")
    if not rec.get("languages"):
        missing.append("languages")
    score = round((5 - len(missing)) / 5.0, 2)
    return {"score": score, "complete": not missing, "missing": missing}


class CreateProductBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=40)
    barcode: str = Field(default="", max_length=64)
    authorized: StrictBool = False
    redistribution_allowed: StrictBool = False
    provenance_status: ProvenanceName = "TEAM_CAPTURED_AUTHORIZED"
    split: SplitName = "dev"
    frozen: StrictBool = False


class AnnotationUpdateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    languages: list[str] | None = None
    conditions: list[str] | None = None
    detection_boxes: list[dict] | None = None
    ocr_transcripts: list[dict] | None = None
    normalized_fields: dict | None = None
    expected_compliance: dict | None = None
    authorized: StrictBool | None = None


class ImportManifestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entries: list[dict]


@router.get("/dashboard")
def dashboard(_actor: AdminUser):
    """Return real-world collection progress vs 50 products / 150 panel photos."""
    state = _load_state()
    records = list(state["records"].values())
    by_category: dict[str, int] = {}
    by_language: dict[str, int] = {}
    by_side: dict[str, int] = {}
    by_split: dict[str, int] = {}
    blur_flagged = glare_flagged = verified_count = complete_count = 0
    for rec in records:
        cat = rec.get("category", "unknown")
        by_category[cat] = by_category.get(cat, 0) + 1
        by_side[rec.get("side", "Other")] = by_side.get(rec.get("side", "Other"), 0) + 1
        sp = rec.get("split_lock", {}).get("split", "dev")
        by_split[sp] = by_split.get(sp, 0) + 1
        for lang in rec.get("languages", []):
            by_language[lang] = by_language.get(lang, 0) + 1
        conds = set(rec.get("conditions") or [])
        if "blurry" in conds:
            blur_flagged += 1
        if "glare" in conds:
            glare_flagged += 1
        trs = rec.get("ocr_transcripts") or []
        if trs and all(t.get("verified_by_human") for t in trs):
            verified_count += 1
        if _completeness(rec)["complete"]:
            complete_count += 1

    eligible = [
        r for r in records if r.get("source_type") == "real"
        and r.get("image_rights", {}).get("authorized") is True
        and r["image_rights"].get("provenance_status") in ("TEAM_CAPTURED_AUTHORIZED", "LICENSED_THIRD_PARTY")
        and _completeness(r)["complete"]
        and _RECORD_ID_RE.fullmatch(r["record_id"])
        and any((_collection_root() / "images" / (r["record_id"] + ext)).is_file() for ext in (".jpg", ".png"))
    ]
    real_products = {r["split_lock"]["group_key"].strip().casefold() for r in eligible}
    real_images = len(eligible)
    return {
        "target_products": TARGET_PRODUCTS,
        "target_images": TARGET_IMAGES,
        "product_count": len(state["products"]),
        "record_count": len(records),
        "real_products": len(real_products),
        "real_images": real_images,
        "meets_initial_target": len(real_products) >= TARGET_PRODUCTS and real_images >= TARGET_IMAGES,
        "human_verified_records": verified_count,
        "complete_records": complete_count,
        "blur_flagged": blur_flagged,
        "glare_flagged": glare_flagged,
        "by_category": by_category,
        "by_language": by_language,
        "by_side": by_side,
        "by_split": by_split,
    }


@router.post("/products", status_code=201)
@_serialized
def create_product(body: CreateProductBody, _actor: AdminUser):
    """Register a product group with a generated REAL-XXXX identifier."""
    if body.category not in CATEGORIES:
        raise HTTPException(422, f"Category must be one of: {', '.join(CATEGORIES)}.")
    state = _load_state()
    seq = int(state.get("next_product_seq") or 1)
    used = {r["product_id"] for r in state["records"].values()}
    while f"REAL-{seq:04d}" in used or f"REAL-{seq:04d}" in state["products"]:
        seq += 1
    pid = f"REAL-{seq:04d}"
    state["next_product_seq"] = seq + 1
    product = {
        "product_id": pid,
        "name": body.name.strip(),
        "category": body.category,
        "barcode": body.barcode.strip(),
        "image_rights": {
            "authorized": bool(body.authorized),
            "redistribution_allowed": bool(body.redistribution_allowed),
            "provenance_status": body.provenance_status,
        },
        "split_lock": {
            "split": body.split,
            "frozen": bool(body.frozen),
            "group_key": f"barcode:{body.barcode.strip()}" if body.barcode.strip() else pid,
        },
        "created_at": datetime.now(UTC).isoformat(),
    }
    _check_split(state, product)
    state["products"][pid] = product
    _save_state(state)
    return product


@router.post("/products/{product_id}/images", status_code=201)
@_serialized
def upload_panel(
    product_id: str,
    _actor: AdminUser,
    file: UploadFile = File(),
    side: str = Form("Front"),
    languages: str = Form("eng"),
    pre_annotate: bool = Form(False),
    authorized: bool | None = Form(None),
):
    """Upload a private packaging panel photo, compute quality/hash tags, and optionally pre-annotate."""
    if not _PRODUCT_ID_RE.fullmatch(product_id):
        raise HTTPException(404, "Product not found.")
    state = _load_state()
    product = state["products"].get(product_id)
    if not product:
        raise HTTPException(404, "Product not found.")
    if side not in PANELS:
        raise HTTPException(422, f"Side must be one of: {', '.join(PANELS)}.")

    raw = file.file.read(_MAX_UPLOAD_BYTES + 1)
    if not raw or len(raw) > _MAX_UPLOAD_BYTES:
        raise HTTPException(422, "Image is empty or exceeds size limit.")
    is_png = raw.startswith(b"\x89PNG\r\n\x1a\n")
    is_jpeg = raw.startswith(b"\xff\xd8\xff")
    if not (is_png or is_jpeg):
        raise HTTPException(422, "Only PNG and JPEG images are accepted.")
    try:
        with Image.open(io.BytesIO(raw)) as im:
            im.load()
            rgb = im.convert("RGB")
            quality = vision_preprocess.assess_quality(rgb)
    except Exception:
        raise HTTPException(422, "Corrupt or unreadable image.") from None

    fp = image_fingerprint(raw)
    ext = "png" if is_png else "jpg"
    record_id = fp["sha256"][:24]
    if record_id in state["records"]:
        raise HTTPException(409, "Duplicate panel. Edit the existing annotation instead.")
    img_dir = _collection_root() / "images"
    rel_path = f"collection/images/{record_id}.{ext}"
    out_file = img_dir / f"{record_id}.{ext}"


    issues = set(quality.get("issues") or [])
    conditions: list[str] = []
    if quality.get("is_blurry") or "blurry" in issues:
        conditions.append("blurry")
    if quality.get("has_glare") or "glare" in issues:
        conditions.append("glare")
    if quality.get("is_low_light") or "low_light" in issues:
        conditions.append("low_light")
    if not conditions:
        conditions.append("clean")

    langs = [ln.strip() for ln in languages.split(",") if ln.strip()] or ["eng"]
    ocr_transcripts: list[dict] = []
    normalized_fields: dict = {}
    if pre_annotate:
        buf = io.BytesIO()
        rgb.save(buf, format="PNG")
        res = vision.recognize(buf.getvalue(), record_id, {})
        for f in vision.extract([res]):
            raw_text = str(f.get("raw") or "").strip()
            if raw_text:
                ocr_transcripts.append(
                    {
                        "field_key": f["key"],
                        "raw_text": raw_text,
                        "script": "devanagari" if any("\u0900" <= ch <= "\u097f" for ch in raw_text) else "latin",
                        "verified_by_human": False,
                        "legible": not bool(f.get("issue")),
                        "notes": "OCR pre-annotation; human verification required.",
                    }
                )
            if f.get("value"):
                normalized_fields[f["key"]] = {
                    "value": str(f["value"]),
                    "unit": str(f.get("unit") or ""),
                    "present": True,
                    "ambiguous": bool(f.get("issue")),
                }

    rights = dict(product["image_rights"])
    if authorized is not None:
        rights["authorized"] = bool(authorized)

    record = {
        "record_id": record_id,
        "product_id": product_id,
        "image_path": rel_path,
        "sha256": fp["sha256"],
        "dhash": fp["dhash"],
        "side": side,
        "category": product["category"],
        "languages": langs,
        "conditions": conditions,
        "source_type": "real",
        "image_rights": rights,
        "split_lock": dict(product["split_lock"]),
        "detection_boxes": [],
        "ocr_transcripts": ocr_transcripts,
        "normalized_fields": normalized_fields,
        "expected_compliance": {"rule_pack_status": "DRAFT_SANDBOX_ONLY", "expectations": []},
    }
    _check_split(state, record)
    if out_file.exists():
        raise HTTPException(409, "Existing panel file needs reconciliation.")
    with out_file.open("xb") as target:
        os.chmod(out_file, 0o600)
        target.write(raw)
    state["records"][record_id] = record
    _save_state(state)
    return {
        **record,
        "quality": {
            "quality_score": quality.get("quality_score"),
            "blur_variance": quality.get("blur_variance"),
            "glare_ratio": quality.get("glare_ratio"),
            "issues": sorted(issues),
        },
        "completeness": _completeness(record),
    }


@router.put("/records/{record_id}/annotation")
@_serialized
def update_annotation(record_id: str, body: AnnotationUpdateBody, _actor: AdminUser):
    """Save manual transcript corrections and verification status (blocks frozen test mutation)."""
    if not _RECORD_ID_RE.fullmatch(record_id):
        raise HTTPException(404, "Record not found.")
    state = _load_state()
    rec = state["records"].get(record_id)
    if not rec:
        raise HTTPException(404, "Record not found.")
    if rec.get("split_lock", {}).get("split") == "test" and rec.get("split_lock", {}).get("frozen") is True:
        raise HTTPException(409, "Frozen test records cannot be modified.")
    if body.languages is not None:
        if not body.languages:
            raise HTTPException(422, "languages cannot be empty.")
        rec["languages"] = body.languages
    if body.conditions is not None:
        rec["conditions"] = body.conditions
    if body.detection_boxes is not None:
        rec["detection_boxes"] = body.detection_boxes
    if body.ocr_transcripts is not None:
        rec["ocr_transcripts"] = body.ocr_transcripts
    if body.normalized_fields is not None:
        rec["normalized_fields"] = body.normalized_fields
    if body.expected_compliance is not None:
        rec["expected_compliance"] = body.expected_compliance
    if body.authorized is not None:
        rec["image_rights"]["authorized"] = bool(body.authorized)
    state["records"][record_id] = rec
    _save_state(state)
    return {**rec, "completeness": _completeness(rec)}


@router.get("/export")
def export_manifest(_actor: AdminUser):
    """Export four-layer annotation JSON without exposing private image bytes."""
    state = _load_state()
    entries = list(state["records"].values())
    return {
        "schema": "datasets/annotations/ocr_ground_truth.schema.json",
        "exported_at": datetime.now(UTC).isoformat(),
        "entry_count": len(entries),
        "entries": entries,
    }


@router.post("/import")
@_serialized
def import_manifest(body: ImportManifestBody, _actor: AdminUser):
    """Validate and import four-layer annotation records without overwriting frozen test entries."""
    from .dataset import validate_ground_truth_record

    state = _load_state()
    imported = 0
    for idx, entry in enumerate(body.entries):
        errs = validate_ground_truth_record(
            entry,
            expected_split=None,
            allow_frozen_test=True,
            require_human_verified=False,
        )
        if errs:
            raise HTTPException(422, f"entry[{idx}] invalid: {'; '.join(errs[:5])}")
        rid = entry["record_id"]
        existing = state["records"].get(rid)
        if (
            existing
            and existing.get("split_lock", {}).get("split") == "test"
            and existing.get("split_lock", {}).get("frozen") is True
        ):
            raise HTTPException(409, f"Cannot overwrite frozen test record '{rid}'.")
        if existing and any(entry.get(k) != existing.get(k) for k in ("product_id", "image_path", "sha256")):
            raise HTTPException(409, "Cannot replace an existing panel identity.")
        _check_split(state, entry)
        state["records"][rid] = entry
        imported += 1
    _save_state(state)
    return {"imported": imported, "total_records": len(state["records"])}


EvidenceState = Literal[
    "DETECTED",
    "OCR_NOT_DETECTED",
    "UNREADABLE",
    "NOT_PHOTOGRAPHED",
    "CONFIRMED_MISSING",
    "NOT_APPLICABLE",
    "CONTEXT_REQUIRED",
    "CONFLICTING",
]
OriginContext = Literal[
    "DOMESTIC_CONFIRMED",
    "IMPORTED_CONFIRMED",
    "UNKNOWN",
    "CONFLICTING",
]
_SAFE_IMAGE_ID_RE = re.compile(r"^[A-Za-z0-9._-]{3,80}$")
_OPEN_DATASETS_ROOT = Path(
    os.getenv("LABELSURE_OPEN_DATASETS_DIR", "").strip()
    or (Path(__file__).resolve().parent.parent / ".local" / "open_datasets")
)


def _review_state_path() -> Path:
    return _collection_root() / "open_review.json"


def _load_review_state() -> dict:
    path = _review_state_path()
    if not path.exists():
        return {"reviews": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def _save_review_state(data: dict) -> None:
    path = _review_state_path()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _load_open_pilot_items() -> list[dict]:
    manifest_path = _OPEN_DATASETS_ROOT / "_eval_manifest_v1.json"
    preann_path = _OPEN_DATASETS_ROOT / "_preannotations_pending_review.json"
    if not manifest_path.exists():
        return []
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    pre_by_id: dict[str, dict] = {}
    if preann_path.exists():
        for ann in json.loads(preann_path.read_text(encoding="utf-8")):
            if isinstance(ann, dict) and ann.get("image_id"):
                pre_by_id[ann["image_id"]] = ann
    reviews = _load_review_state().get("reviews", {})
    repo_root = Path(__file__).resolve().parent.parent
    items: list[dict] = []
    for entry in manifest.get("entries", []):
        iid = entry["image_id"]
        ann = pre_by_id.get(iid, {})
        rev = reviews.get(iid, {})
        rel = entry.get("local_path") or ""
        local_exists = bool(rel and (repo_root / rel).is_file())
        extracted = rev.get("extracted_fields") if rev.get("extracted_fields") is not None else ann.get("extracted_fields", [])
        lines = ann.get("lines", [])
        confs = [ln.get("confidence") for ln in lines if isinstance(ln.get("confidence"), (int, float))]
        mean_conf = round(sum(confs) / len(confs), 3) if confs else None
        barcode = str(entry.get("barcode") or "")
        items.append(
            {
                "record_id": iid,
                "source": "open_pilot",
                "product_id": barcode or iid,
                "barcode": barcode,
                "barcode_registration": {
                    "prefix": barcode[:3] if len(barcode) >= 3 else "",
                    "gs1_member_org": "GS1_INDIA" if barcode.startswith("890") else "OTHER_OR_UNKNOWN",
                    "is_country_of_origin_proof": False,
                },
                "split": entry.get("split", "dev"),
                "frozen": bool(entry.get("frozen")),
                "exclude_from_tuning": bool(entry.get("exclude_from_tuning")),
                "modality": entry.get("modality", "public_web_images"),
                "image_available": local_exists,
                "image_url": f"/api/dataset/records/{iid}/image?source=open_pilot",
                "raw_text": ann.get("raw_text", ""),
                "edited_transcript": rev.get("edited_transcript", ann.get("raw_text", "")),
                "lines": lines,
                "mean_confidence": mean_conf,
                "extracted_fields": extracted,
                "script": ann.get("script", "unknown"),
                "quality": ann.get("quality", {}),
                "origin_context": rev.get("origin_context", "UNKNOWN"),
                "field_states": rev.get("field_states", {}),
                "complete_panel_coverage": bool(rev.get("complete_panel_coverage", False)),
                "verification_status": rev.get("verification_status", "PENDING_HUMAN_VERIFICATION"),
                "notes": rev.get("notes", ""),
                "corrected_values": rev.get("corrected_values", {}),
                "updated_at": rev.get("updated_at"),
                "updated_by": rev.get("updated_by"),
                "local_path": rel,
            }
        )
    return items


class ReviewUpdateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_updated_at: str | None = None
    corrected_values: dict[str, str] | None = None
    edited_transcript: str | None = Field(default=None, max_length=20000)
    extracted_fields: list[dict] | None = None
    origin_context: OriginContext | None = None
    field_states: dict[str, EvidenceState] | None = None
    complete_panel_coverage: StrictBool = False
    verification_status: Literal[
        "PENDING_HUMAN_VERIFICATION",
        "VERIFIED_BY_HUMAN",
        "NEEDS_RECHECK",
    ] = "PENDING_HUMAN_VERIFICATION"
    notes: str = Field(default="", max_length=2000)


@router.get("/records")
def list_review_records(
    _actor: AdminUser,
    source: Literal["all", "open_pilot", "collection"] = "all",
    split: Literal["all", "dev", "calibration", "test"] = "all",
    status: Literal["all", "pending", "verified", "uncertain"] = "all",
    field_filter: str = Query(default="", max_length=40),
    q: str = Query(default="", max_length=120),
):
    """List maintainer-reviewable dataset records with completion stats (no image bytes)."""
    rows: list[dict] = []
    if source in ("all", "open_pilot"):
        rows.extend(_load_open_pilot_items())
    if source in ("all", "collection"):
        col_state = _load_state()
        for rid, rec in col_state.get("records", {}).items():
            trs = rec.get("ocr_transcripts") or []
            verified = bool(trs and all(t.get("verified_by_human") for t in trs))
            sp_lock = rec.get("split_lock") or {}
            rows.append(
                {
                    "record_id": rid,
                    "source": "collection",
                    "product_id": rec.get("product_id", rid),
                    "barcode": str((sp_lock.get("group_key") or "").removeprefix("gtin:")),
                    "split": sp_lock.get("split", "dev"),
                    "frozen": bool(sp_lock.get("frozen")),
                    "exclude_from_tuning": bool(sp_lock.get("split") == "test" and sp_lock.get("frozen")),
                    "modality": "real_collection",
                    "image_available": True,
                    "image_url": f"/api/dataset/records/{rid}/image?source=collection",
                    "raw_text": "\n".join(t.get("text", "") for t in trs),
                    "edited_transcript": "\n".join(t.get("text", "") for t in trs),
                    "lines": [],
                    "mean_confidence": None,
                    "extracted_fields": [{"key": k, "value": v} for k, v in (rec.get("normalized_fields") or {}).items()],
                    "script": ",".join(rec.get("languages") or []),
                    "quality": {},
                    "origin_context": "UNKNOWN",
                    "field_states": {},
                    "complete_panel_coverage": False,
                    "verification_status": "VERIFIED_BY_HUMAN" if verified else "PENDING_HUMAN_VERIFICATION",
                    "notes": "",
                }
            )

    total_all = len(rows)
    verified_all = sum(1 for r in rows if r["verification_status"] == "VERIFIED_BY_HUMAN")
    frozen_all = sum(1 for r in rows if r["frozen"])

    needle = q.strip().casefold()
    ff = field_filter.strip().casefold()
    filtered: list[dict] = []
    for r in rows:
        if split != "all" and r["split"] != split:
            continue
        if status == "pending" and r["verification_status"] != "PENDING_HUMAN_VERIFICATION":
            continue
        if status == "verified" and r["verification_status"] != "VERIFIED_BY_HUMAN":
            continue
        if status == "uncertain":
            low_conf = r["mean_confidence"] is not None and r["mean_confidence"] < 0.70
            flagged = r["verification_status"] == "NEEDS_RECHECK" or any(
                v in ("CONTEXT_REQUIRED", "CONFLICTING", "UNREADABLE")
                for v in (r.get("field_states") or {}).values()
            )
            if not (low_conf or flagged):
                continue
        if ff:
            keys_present = {str(f.get("key", "")).casefold() for f in r.get("extracted_fields", [])}
            if ff == "missing_mrp" and "mrp" in keys_present:
                continue
            if ff == "missing_qty" and "net_quantity" in keys_present:
                continue
            if ff == "missing_fssai" and "fssai" in keys_present:
                continue
            if ff == "has_mrp" and "mrp" not in keys_present:
                continue
        if needle:
            hay = " ".join(
                [r["record_id"], r["product_id"], r["barcode"], r["edited_transcript"], r["notes"]]
            ).casefold()
            if needle not in hay:
                continue
        # Strip internal local_path from API response.
        public_row = {k: v for k, v in r.items() if k != "local_path"}
        filtered.append(public_row)

    return {
        "summary": {
            "total": total_all,
            "verified": verified_all,
            "pending": total_all - verified_all,
            "frozen": frozen_all,
            "filtered": len(filtered),
        },
        "records": filtered,
    }


@router.get("/records/{record_id}/image")
def get_dataset_image(
    record_id: str,
    _actor: AdminUser,
    source: Literal["open_pilot", "collection"] = "collection",
):
    """Stream private dataset image bytes strictly to authenticated maintainers."""
    if not _SAFE_IMAGE_ID_RE.fullmatch(record_id):
        raise HTTPException(404, "Image not found.")

    if source == "collection":
        if not _RECORD_ID_RE.fullmatch(record_id):
            raise HTTPException(404, "Image not found.")
        img_root = (_collection_root() / "images").resolve()
        for ext, media in ((".jpg", "image/jpeg"), (".png", "image/png")):
            cand = (img_root / f"{record_id}{ext}").resolve()
            try:
                cand.relative_to(img_root)
            except ValueError:
                raise HTTPException(404, "Image not found.") from None
            if cand.is_file():
                return Response(
                    cand.read_bytes(),
                    media_type=media,
                    headers={
                        "Cache-Control": "private, no-store",
                        "X-Content-Type-Options": "nosniff",
                    },
                )
        raise HTTPException(404, "Image not found.")

    # open_pilot image resolved strictly via manifest entry and contained under .local/open_datasets.
    allowed_root = (_OPEN_DATASETS_ROOT / "openfoodfacts_images" / "images").resolve()
    repo_root = Path(__file__).resolve().parent.parent
    manifest_path = _OPEN_DATASETS_ROOT / "_eval_manifest_v1.json"
    if not manifest_path.exists():
        raise HTTPException(404, "Open pilot manifest not found.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    rel = next(
        (e.get("local_path") for e in manifest.get("entries", []) if e.get("image_id") == record_id),
        None,
    )
    if not rel:
        raise HTTPException(404, "Image not found.")
    cand = (repo_root / rel).resolve()
    try:
        cand.relative_to(allowed_root)
    except ValueError:
        raise HTTPException(404, "Image not found.") from None
    if not cand.is_file():
        raise HTTPException(404, "Image not found.")
    media = "image/png" if cand.suffix.lower() == ".png" else "image/jpeg"
    return Response(
        cand.read_bytes(),
        media_type=media,
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.put("/review/{image_id}")
@_serialized
def save_open_pilot_review(image_id: str, body: ReviewUpdateBody, actor: AdminUser):
    """Persist maintainer transcript, origin context, and 8-state evidence review for a pilot image."""
    if not _SAFE_IMAGE_ID_RE.fullmatch(image_id):
        raise HTTPException(404, "Record not found.")
    manifest_path = _OPEN_DATASETS_ROOT / "_eval_manifest_v1.json"
    if not manifest_path.exists():
        raise HTTPException(404, "Open pilot manifest not found.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entry = next((e for e in manifest.get("entries", []) if e.get("image_id") == image_id), None)
    if not entry:
        raise HTTPException(404, "Record not found.")
    if entry.get("split") == "test" and entry.get("frozen") is True:
        raise HTTPException(409, "Frozen test records cannot be modified.")

    state = _load_review_state()
    prev = state.setdefault("reviews", {}).get(image_id, {})
    if prev.get("updated_at") != body.expected_updated_at:
        raise HTTPException(409, "Review changed. Reload before saving.")
    field_states = body.field_states if body.field_states is not None else prev.get("field_states", {})
    values = body.corrected_values if body.corrected_values is not None else prev.get("corrected_values", {})
    if any(not key.strip() or not value.strip() or len(value) > 2000 for key, value in values.items()):
        raise HTTPException(422, "Provide a field name and a nonempty value.")
    verified = body.verification_status == "VERIFIED_BY_HUMAN"
    transcript = body.edited_transcript if body.edited_transcript is not None else prev.get("edited_transcript")
    if verified:
        root = (_OPEN_DATASETS_ROOT / "openfoodfacts_images" / "images").resolve()
        panel = (Path(__file__).resolve().parent.parent / (entry.get("local_path") or "")).resolve()
        if not panel.is_relative_to(root) or not panel.is_file():
            raise HTTPException(422, "A local source image is required for verification.")
        if not field_states or not ((transcript or "").strip() or body.notes.strip()):
            raise HTTPException(422, "Review a field and provide a transcript or a reason.")
        if "DETECTED" in field_states.values() and not (transcript or "").strip():
            raise HTTPException(422, "Transcribe the detected text before verification.")
    for key, status in field_states.items():
        if status in {"CONFIRMED_MISSING", "NOT_APPLICABLE"}:
            if not verified or not body.notes.strip() or key in values:
                raise HTTPException(422, "Exclusions require human review, a reason and no conflicting value.")
            if status == "CONFIRMED_MISSING" and not body.complete_panel_coverage:
                raise HTTPException(422, "Confirm all panels before marking a field missing.")
            if status == "NOT_APPLICABLE" and key == "importer" and (
                body.origin_context or prev.get("origin_context")
            ) != "DOMESTIC_CONFIRMED":
                raise HTTPException(422, "Confirm domestic origin before excluding the importer.")
    if any(field_states.get(key) != "DETECTED" for key in values):
        raise HTTPException(422, "Mark corrected fields DETECTED or clear their values.")
    updated = {
        "image_id": image_id,
        "edited_transcript": body.edited_transcript if body.edited_transcript is not None else prev.get("edited_transcript"),
        "extracted_fields": body.extracted_fields if body.extracted_fields is not None else prev.get("extracted_fields"),
        "origin_context": body.origin_context or prev.get("origin_context", "UNKNOWN"),
        "field_states": field_states,
        "corrected_values": values,
        "complete_panel_coverage": bool(body.complete_panel_coverage),
        "verification_status": body.verification_status,
        "notes": body.notes,
        "updated_at": datetime.now(UTC).isoformat(),
        "updated_by": actor.email,
    }
    if prev:
        state.setdefault("history", {}).setdefault(image_id, []).append(prev)
    state["reviews"][image_id] = updated
    _save_review_state(state)
    return updated


@router.get("/review/export")
def export_open_pilot_reviews(_actor: AdminUser):
    """Export reviewed open-pilot annotations JSON (never includes image bytes)."""
    items = _load_open_pilot_items()
    return {
        "exported_at": datetime.now(UTC).isoformat(),
        "separate_from_smartphone_validation": True,
        "entry_count": len(items),
        "verified_count": sum(1 for i in items if i["verification_status"] == "VERIFIED_BY_HUMAN"),
        "entries": [{k: v for k, v in i.items() if k not in ("local_path", "image_url")} for i in items],
    }
