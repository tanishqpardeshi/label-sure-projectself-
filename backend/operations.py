"""Local batch, private partner sandbox and scoped operations dashboard."""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import os
import re
import secrets
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    UploadFile,
)
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .core import (
    Analysis,
    Record,
    User,
    attach,
    audit,
    current,
    db,
    new_analysis,
    notify,
    now,
    retry,
    submit,
    uid,
)
from .engine import DISCLAIMER

# State and UT names only. Grid positions are schematic; no geometry or GPS is stored.
# Moving to a GIS layer requires approved administrative boundaries.
TILES = [
    ("JK", "Jammu and Kashmir", 2, 1),
    ("LA", "Ladakh", 3, 1),
    ("PB", "Punjab", 2, 2),
    ("HP", "Himachal Pradesh", 3, 2),
    ("CH", "Chandigarh", 2, 3),
    ("UK", "Uttarakhand", 4, 3),
    ("HR", "Haryana", 3, 3),
    ("DL", "Delhi", 3, 4),
    ("RJ", "Rajasthan", 2, 4),
    ("UP", "Uttar Pradesh", 4, 4),
    ("BR", "Bihar", 5, 4),
    ("SK", "Sikkim", 6, 3),
    ("AR", "Arunachal Pradesh", 9, 3),
    ("AS", "Assam", 8, 4),
    ("NL", "Nagaland", 9, 4),
    ("MG", "Meghalaya", 7, 4),
    ("MN", "Manipur", 9, 5),
    ("TR", "Tripura", 7, 5),
    ("MZ", "Mizoram", 8, 5),
    ("WB", "West Bengal", 6, 5),
    ("JH", "Jharkhand", 5, 5),
    ("OD", "Odisha", 5, 6),
    ("CG", "Chhattisgarh", 4, 5),
    ("MP", "Madhya Pradesh", 3, 5),
    ("GJ", "Gujarat", 1, 5),
    ("DN", "Dadra and Nagar Haveli and Daman and Diu", 1, 6),
    ("MH", "Maharashtra", 2, 6),
    ("TG", "Telangana", 3, 6),
    ("AP", "Andhra Pradesh", 4, 7),
    ("GA", "Goa", 2, 7),
    ("KA", "Karnataka", 3, 7),
    ("KL", "Kerala", 3, 8),
    ("TN", "Tamil Nadu", 4, 8),
    ("PY", "Puducherry", 5, 8),
    ("LD", "Lakshadweep", 1, 8),
    ("AN", "Andaman and Nicobar Islands", 7, 8),
]
REGIONS = sorted(t[1] for t in TILES)
MAX_ROWS = 50
MAX_TOTAL = 250 * 1024 * 1024
router = APIRouter(prefix="/api")


@router.get("/regions")
def regions() -> list[str]:
    return REGIONS


def _path_ok(path: str) -> bool:
    return bool(
        path
        and len(path) <= 320
        and not re.search(r"[\x00-\x1f\\:|]", path)
        and all(part not in {"", "..", "."} for part in path.split("/"))
    )


def parse_manifest(content: bytes, paths: list[str]) -> list[dict]:
    """Resolve exact relative names only. Never read file paths from the host."""
    if len(content) > 65536:
        raise HTTPException(413, "Use a UTF-8 CSV smaller than 64 KiB.")
    if len(paths) > 100 or any(not _path_ok(path) for path in paths):
        raise HTTPException(422, "Select up to 100 images with safe relative names.")
    try:
        reader = csv.DictReader(
            io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True
        )
        header = reader.fieldnames or []
        if (
            not {"product_key", "images"}.issubset(header)
            or set(header) - {"product_key", "name", "images", "category", "origin"}
            or len(header) != len(set(header))
        ):
            raise HTTPException(
                422,
                "Required headers are product_key and images. Optional headers are name, category and origin.",
            )
        raw = list(reader)
    except (UnicodeError, csv.Error) as exc:
        raise HTTPException(
            422, "Save a valid comma-separated UTF-8 CSV and retry."
        ) from exc
    if not 1 <= len(raw) <= MAX_ROWS:
        raise HTTPException(422, f"Provide 1–{MAX_ROWS} product rows.")
    indexes = defaultdict(list)
    for i, path in enumerate(paths):
        indexes[path].append(i)
    keys = Counter((row.get("product_key") or "").strip() for row in raw)
    rows = []
    for row in raw:
        key = (row.get("product_key") or "").strip()
        name = (row.get("name") or "").strip() or key
        category = (row.get("category") or "").strip() or "Food"
        origin = (row.get("origin") or "").strip().lower() or "unknown"
        files = [part.strip() for part in (row.get("images") or "").split("|")]
        error = ""
        if None in row or None in row.values():
            error = "Check the number of cells in this row."
        elif not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}", key):
            error = "Enter a product key of 1–64 letters, numbers, dots, underscores or dashes."
        elif keys[key] > 1:
            error = "Duplicate key. Use one row per product."
        elif (
            len(name) > 120
            or len(category) > 50
            or origin not in {"unknown", "imported", "domestic"}
        ):
            error = "Check name (120 characters), category (50) and origin."
        elif not 1 <= len(files) <= 6 or len(set(files)) != len(files):
            error = "Map 1–6 different panels for this product."
        else:
            for filename in files:
                if not _path_ok(filename) or not filename.lower().endswith(
                    (".jpg", ".png", ".jpeg")
                ):
                    error = "Use safe, relative JPEG or PNG names."
                elif not indexes[filename]:
                    error = f"Missing image — {filename}"
                elif len(indexes[filename]) != 1:
                    error = f"Ambiguous image — use a folder path for {filename}."
                if error:
                    break
        rows.append(
            {
                "product_key": key[:64],
                "name": name[:120],
                "category": category[:50],
                "origin": origin[:8],
                "files": files[:6],
                "indices": [] if error else [indexes[f][0] for f in files],
                "error": error,
            }
        )
    return rows


def _csv_safe(value: object) -> str:
    s = str(value if value is not None else "")
    return (
        "'" + s
        if s.lstrip().startswith(("=", "+", "-", "@"))
        or s.startswith(("\t", "\r", "\n"))
        else s
    )


class Listing(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(default="Food", min_length=1, max_length=50)
    origin: Literal["domestic", "imported", "unknown"] = "unknown"
    quantity: str | None = Field(default=None, pattern=r"^\d{1,8}(?:\.\d{1,5})?$")
    unit: Literal["g", "kg", "mL", "L"] = "g"
    mrp: str | None = Field(default=None, pattern=r"^\d{1,9}(?:\.\d{1,2})?$")


def compare_listing(listing: dict, snapshot: dict) -> list[dict]:
    """Only compare explicit, supported declarations. Leave uncertainty intact."""
    results = []
    units = {"g": ("g", 1), "kg": ("g", 1000), "ml": ("mL", 1), "l": ("mL", 1000)}
    threshold = snapshot.get("pack", {}).get("threshold", 0.85)
    for key, expected, unit in [
        ("product_name", listing.get("name"), ""),
        ("net_quantity", listing.get("quantity"), listing.get("unit", "g")),
        ("mrp", listing.get("mrp"), "INR"),
    ]:
        if expected is None:
            continue
        matches = [f for f in snapshot["fields"] if f["key"] == key]
        item = {
            "field": key,
            "listed": f"{expected} {unit}".strip(),
            "printed": "",
            "status": "Unverified",
            "region_ids": [],
            "action": "Review the original declaration and retake unclear photos.",
        }
        results.append(item)
        if len(matches) != 1:
            continue
        f = matches[0]
        item.update(printed=f["raw"], region_ids=f["region_ids"])
        if (
            f["issue"]
            or not f["region_ids"]
            or f["confidence"] is None
            or f["confidence"] < threshold
        ):
            continue
        try:
            if key == "product_name":
                match = " ".join(f["value"].casefold().split()) == " ".join(
                    expected.casefold().split()
                )
            elif key == "mrp":
                if f["unit"] != "INR":
                    continue
                match = Decimal(f["value"]) == Decimal(expected)
            else:
                base, factor = units[f["unit"].lower()]
                other, multiplier = units[unit.lower()]
                if base != other:
                    continue
                match = Decimal(f["value"]) * factor == Decimal(expected) * multiplier
        except (KeyError, InvalidOperation):
            continue
        item.update(
            status="Match" if match else "Mismatch",
            action="No action suggested."
            if match
            else "Check the listing against the photographed declaration before publishing.",
        )
    return results


CURRENT = Depends(current)
DB = Depends(db)


def _operator(user: User = CURRENT) -> User:
    if user.role not in {"manufacturer", "inspector"}:
        raise HTTPException(403, "An inspection account is required.")
    return user


OPERATOR = Depends(_operator)


def _record(s: Session, user: User, kind: str, key: str) -> Record:
    item = s.get(Record, key)
    if not item or item.kind != kind or item.owner_id != user.id:
        raise HTTPException(404, "Record unavailable.")
    return item


def _context(data: dict) -> dict:
    return {
        "category": data["category"],
        "origin": data["origin"],
        "jurisdiction": "IN",
        "date": now()[:10],
        "exception": "",
        "region": "",
        "mode": "demo",
    }


def _attach_all(s: Session, a: Analysis, files: list[UploadFile]):
    for i, file in enumerate(files):
        file.file.seek(0)
        buf = file.file.read(10 * 1024 * 1024 + 1)
        attach(
            s, a, buf, file.filename or "", ["front", "back"][i] if i < 2 else "other"
        )
    submit(s, a)


def _hash_files(files: list[UploadFile], fields: list[str]) -> str:
    digests = []
    total = 0
    for file in files:
        h = hashlib.sha256()
        file.file.seek(0)
        while piece := file.file.read(1024 * 1024):
            total += len(piece)
            if total > MAX_TOTAL:
                raise HTTPException(413, "Limit total images to 250 MiB.")
            h.update(piece)
        digests.append([file.filename, h.hexdigest()])
    return hashlib.sha256(json.dumps([fields, digests]).encode()).hexdigest()


def _idempotency(
    s: Session, kind: str, owner_id: str, identity: str, digest: str
) -> tuple[Record, bool]:
    if not re.fullmatch("[A-Za-z0-9._-]{8,80}", identity):
        raise HTTPException(
            422,
            "Use an Idempotency-Key with 8–80 ASCII letters, numbers, dots, dashes or underscores.",
        )
    key = f"{kind}:{owner_id}:{identity}"
    record = s.scalar(select(Record).where(Record.unique_key == key))
    if record:
        if (
            record.kind != kind
            or record.owner_id != owner_id
            or record.data.get("digest") != digest
        ):
            raise HTTPException(
                409, "This key was already used for a different request."
            )
        return record, True
    record = Record(
        id=uid(),
        kind=kind,
        owner_id=owner_id,
        data={"digest": digest},
        unique_key=key,
        created_at=now(),
    )
    s.add(record)
    try:
        s.flush()
    except IntegrityError as exc:
        s.rollback()
        raise HTTPException(
            409, "Request already in progress. Retry with the same key."
        ) from exc
    return record, False


def _batch_rows(s: Session, batch: Record) -> list[dict]:
    ids = [r["id"] for r in batch.data["rows"] if r.get("id")]
    children = {
        a.id: a
        for a in s.scalars(
            select(Analysis).where(
                Analysis.id.in_(ids),
                Analysis.owner_id == batch.owner_id,
                Analysis.kind == "standard",
            )
        )
    }
    items = []
    for row in batch.data["rows"]:
        a = children.get(row.get("id"))
        if not a or a.context.get("batch_id") != batch.id:
            items.append(
                {
                    **row,
                    "status": "rejected",
                    "error": row["error"] or "Record unavailable.",
                    "id": None,
                }
            )
        else:
            items.append(
                {
                    **row,
                    "status": a.status,
                    "error": a.error,
                    "outcome": a.outcome,
                    "needs_review": a.needs_review,
                    "version": a.version,
                }
            )
    return items


def _batch_info(s: Session, b: Record, page: int = 1, limit: int = 10) -> dict:
    rows = _batch_rows(s, b)
    counts = Counter(r["status"] for r in rows)
    done = sum(counts[k] for k in ("rejected", "failed", "completed", "cancelled"))
    return {
        "id": b.id,
        "created_at": b.created_at,
        "counts": counts,
        "total": len(rows),
        "done": done,
        "page": page,
        "limit": limit,
        "rows": rows[(page - 1) * limit : page * limit],
    }


def batch_finished(s: Session, a: Analysis):
    batch_id = a.context.get("batch_id")
    if not batch_id or a.kind != "standard":
        return
    s.flush()
    b = s.scalar(
        select(Record)
        .where(
            Record.id == batch_id,
            Record.kind == "op_batch",
            Record.owner_id == a.owner_id,
        )
        .with_for_update()
    )
    if b:
        info = _batch_info(s, b)
        if info["done"] == info["total"]:
            c = info["counts"]
            notify(
                s,
                a.owner_id,
                "batch",
                f"Batch {b.id[:8]} finished. {c['completed']} completed, {c['failed']} failed, "
                f"{c['rejected']} rejected and {c['cancelled']} cancelled.",
                "batch:" + b.id,
            )


@router.post("/batches/validate")
def validate_manifest(
    manifest: UploadFile, paths: Annotated[list[str], Form()], user: User = OPERATOR
):
    return {"rows": parse_manifest(manifest.file.read(65537), paths)}


@router.post("/batches")
def create_batch(
    manifest: UploadFile,
    images: Annotated[list[UploadFile], File()],
    paths: Annotated[list[str], Form()],
    mode: Annotated[Literal["demo"], Form()],
    idempotency_key: Annotated[str, Header()],
    s: Session = DB,
    user: User = OPERATOR,
):
    csv_data = manifest.file.read(65537)
    rows = parse_manifest(csv_data, paths)
    if len(images) != len(paths) or any(
        p.split("/")[-1] != f.filename for p, f in zip(paths, images, strict=False)
    ):
        raise HTTPException(
            422, "The upload names must match the selected paths in order."
        )
    if not any(r["indices"] for r in rows):
        raise HTTPException(422, "Correct at least one mapping before submitting.")
    digest = _hash_files(images, [hashlib.sha256(csv_data).hexdigest(), mode, *paths])
    b, replayed = _idempotency(s, "op_batch", user.id, idempotency_key, digest)
    if not replayed:
        children = []
        for r in rows:
            entry = {
                "product_key": r["product_key"],
                "name": r["name"],
                "error": r["error"],
                "id": None,
            }
            if not r["error"]:
                try:
                    with s.begin_nested():
                        a = new_analysis(
                            s, user, r["name"], {**_context(r), "batch_id": b.id}
                        )
                        _attach_all(s, a, [images[i] for i in r["indices"]])
                        entry["id"] = a.id
                except (ValueError, HTTPException) as exc:
                    entry["error"] = str(
                        exc.detail if isinstance(exc, HTTPException) else exc
                    )[:300]
            children.append(entry)
        b.data = {**b.data, "rows": children}
        if all(not r["id"] for r in children):
            notify(
                s,
                user.id,
                "batch",
                f"Batch {b.id[:8]} finished. All rows rejected.",
                "batch:" + b.id,
            )
        else:
            record = next(row for row in children if row["id"])
            batch_finished(s, s.get(Analysis, record["id"]))
        audit(s, user.id, "batch.create", b.id)
        s.commit()
    return _batch_info(s, b)


@router.get("/batches")
def list_batches(page: int = Query(1, ge=1), s: Session = DB, user: User = OPERATOR):
    batches = list(
        s.scalars(
            select(Record)
            .where(Record.owner_id == user.id, Record.kind == "op_batch")
            .order_by(Record.created_at.desc(), Record.id.desc())
            .offset((page - 1) * 8)
            .limit(9)
        )
    )
    return {
        "items": [
            {"id": b.id, "created_at": b.created_at, "total": len(b.data["rows"])}
            for b in batches[:8]
        ],
        "has_more": len(batches) > 8,
    }


@router.get("/batches/{batch_id}")
def get_batch(
    batch_id: str, page: int = Query(1, ge=1), s: Session = DB, user: User = OPERATOR
):
    return _batch_info(s, _record(s, user, "op_batch", batch_id), page)


@router.post("/batches/{batch_id}/rows/{analysis_id}/{action}")
def change_row(
    batch_id: str,
    analysis_id: str,
    action: Literal["retry", "cancel"],
    s: Session = DB,
    user: User = OPERATOR,
):
    from sqlalchemy import update

    b = _record(s, user, "op_batch", batch_id)
    if not any(r.get("id") == analysis_id for r in b.data["rows"]):
        raise HTTPException(404, "Batch row unavailable.")
    a = s.get(Analysis, analysis_id)
    if not a or a.owner_id != user.id or a.context.get("batch_id") != b.id:
        raise HTTPException(404, "Batch row unavailable.")
    if action == "cancel":
        result = s.execute(
            update(Analysis)
            .where(Analysis.id == a.id, Analysis.status == "queued")
            .values(status="cancelled", updated_at=now())
        )
        if result.rowcount != 1:
            raise HTTPException(409, "Only queued rows can be cancelled.")
        batch_finished(s, a)
    else:
        if a.status != "failed":
            raise HTTPException(409, "Only failed jobs can be retried.")
        retry(s, a)
    audit(s, user.id, "batch." + action, a.id)
    s.commit()
    return {"status": a.status}


@router.get("/batches/{batch_id}/summary.csv")
def batch_csv(batch_id: str, s: Session = DB, user: User = OPERATOR):
    rows = _batch_rows(s, _record(s, user, "op_batch", batch_id))
    target = io.StringIO(newline="")
    writer = csv.writer(target, quoting=csv.QUOTE_ALL)
    columns = [
        "product_key",
        "name",
        "id",
        "status",
        "outcome",
        "version",
        "needs_review",
        "error",
    ]
    writer.writerow([*columns, "mode", "scope"])
    for row in rows:
        writer.writerow(
            [
                *[_csv_safe(row.get(c)) for c in columns],
                "DEMO RULES — illustrative checks only",
                DISCLAIMER,
            ]
        )
    return Response(
        "\ufeff" + target.getvalue(),
        media_type="text/csv",
        headers={
            "Content-Disposition": f'attachment; filename="batch-{batch_id}.csv"',
            "Cache-Control": "private, no-store",
        },
    )


class PartnerRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    label: str = Field(min_length=1, max_length=64)
    scopes: list[Literal["submit", "status", "report", "prelisting"]] = Field(
        min_length=1, max_length=4
    )


PARTNER_QUOTA = 20


def _token_info(record: Record):
    return {
        "id": record.id,
        "created_at": record.created_at,
        "label": record.data["label"],
        "scopes": record.data["scopes"],
        "expires": record.data["expires"],
        "revoked": record.data.get("revoked"),
        "daily_quota": PARTNER_QUOTA,
        "used": record.data["used"] if record.data.get("day") == now()[:10] else 0,
    }


@router.get("/partner-keys")
def partner_keys(s: Session = DB, user: User = OPERATOR):
    return [
        _token_info(r)
        for r in s.scalars(
            select(Record)
            .where(Record.kind == "op_token", Record.owner_id == user.id)
            .order_by(Record.created_at.desc())
            .limit(50)
        )
    ]


@router.post("/partner-keys")
def create_key(request: PartnerRequest, s: Session = DB, user: User = OPERATOR):
    keys = s.scalars(
        select(Record).where(Record.kind == "op_token", Record.owner_id == user.id)
    )
    if (
        sum(
            1
            for k in keys
            if not k.data.get("revoked") and k.data["expires"] > now()[:10]
        )
        >= 5
    ):
        raise HTTPException(409, "Revoke an active key before adding another. Limit 5.")
    token_id = uid()
    token = f"ls_{token_id}." + secrets.token_urlsafe(32)
    expires = datetime.now(UTC).date() + timedelta(days=30)
    entry = Record(
        id=token_id,
        owner_id=user.id,
        kind="op_token",
        created_at=now(),
        data={
            "label": request.label,
            "scopes": sorted(set(request.scopes)),
            "digest": hashlib.sha256(token.encode()).hexdigest(),
            "expires": expires.isoformat(),
            "used": 0,
        },
    )
    s.add(entry)
    audit(s, user.id, "partner.issue", token_id)
    s.commit()
    return {**_token_info(entry), "token": token}


@router.delete("/partner-keys/{token_id}")
def revoke_key(token_id: str, s: Session = DB, user: User = OPERATOR):
    record = _record(s, user, "op_token", token_id)
    record.data = {**record.data, "revoked": now()}
    audit(s, user.id, "partner.revoke", token_id)
    s.commit()
    return _token_info(record)


def _bearer(s: Session, authorization: str, scope: str) -> tuple[User, Record]:
    from sqlalchemy import update

    denied = HTTPException(
        401,
        "A valid partner sandbox token is required.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    match = re.fullmatch(
        r"Bearer (ls_([A-Za-z0-9_-]+)\.[A-Za-z0-9_-]+)", authorization, re.IGNORECASE
    )
    if not match:
        raise denied
    token, token_id = match.groups()
    # Serialize quota updates for this key, including SQLite's write transaction.
    if scope in {"submit", "prelisting"}:
        s.execute(
            update(Record)
            .where(Record.id == token_id, Record.kind == "op_token")
            .values(kind="op_token")
        )
    record = s.get(Record, token_id)
    if (
        not record
        or record.kind != "op_token"
        or record.data.get("revoked")
        or record.data["expires"] <= now()[:10]
        or not hmac.compare_digest(
            record.data["digest"], hashlib.sha256(token.encode()).hexdigest()
        )
    ):
        raise denied
    user = s.get(User, record.owner_id)
    if (
        not user
        or user.role not in {"manufacturer", "inspector"}
        or not getattr(user, "active", True)
    ):
        raise denied
    if scope not in record.data["scopes"]:
        raise HTTPException(403, f"Token lacks {scope} scope.")
    return user, record


def _partner_result(record: Record, a: Analysis):
    return {
        "id": a.id,
        "status": a.status,
        "mode": "demo",
        "environment": "partner sandbox",
        "error": a.error,
        "type": record.data["type"],
        "version": a.version,
        "outcome": a.outcome,
        "needs_review": a.needs_review,
        "disclaimer": DISCLAIMER,
        "watermark": "DEMO RULES — illustrative checks only",
    }


def _partner_submit(
    s: Session,
    scope: str,
    authorization: str,
    key: str,
    listing: str,
    images: list[UploadFile],
):
    user, token = _bearer(s, authorization, scope)
    if not 1 <= len(images) <= 6 or len(listing.encode()) > 4096:
        raise HTTPException(
            422, "Provide 1–6 images and a listing of up to 4096 bytes."
        )
    try:
        data = Listing.model_validate_json(listing).model_dump()
    except ValidationError as exc:
        raise HTTPException(
            422,
            "Provide a JSON name and valid category, origin, quantity, unit and INR mrp when applicable. Send decimals as strings.",
        ) from exc
    if scope == "submit" and (data.get("quantity") or data.get("mrp")):
        raise HTTPException(
            422, "Use /api/v1/prelisting to compare listing declarations."
        )
    digest = _hash_files(images, [scope, json.dumps(data)])
    entry, replay = _idempotency(s, "op_job", user.id, f"{token.id}.{key}", digest)
    if replay:
        a = s.get(Analysis, entry.analysis_id) if entry.analysis_id else None
        if a is None or a.owner_id != user.id:
            raise HTTPException(410, "Submission was removed.")
    else:
        count = _token_info(token)["used"]
        if count >= PARTNER_QUOTA:
            raise HTTPException(429, "Token quota exhausted. Retry after 00:00 UTC.")
        token.data = {**token.data, "day": now()[:10], "used": count + 1}
        a = new_analysis(
            s, user, data["name"], {**_context(data), "source": "partner sandbox"}
        )
        _attach_all(s, a, images)
        entry.data = {
            **entry.data,
            "type": scope,
            "token_id": token.id,
            "listing": data,
        }
        entry.analysis_id = a.id
        audit(s, user.id, "partner." + scope, a.id)
        s.commit()
    return {**_partner_result(entry, a), "replayed": replay}


@router.post("/v1/submissions")
def submit_partner(
    listing: Annotated[str, Form()],
    images: Annotated[list[UploadFile], File()],
    mode: Annotated[Literal["demo"], Form()],
    permitted: Annotated[Literal["yes"], Form()],
    idempotency_key: Annotated[str, Header(pattern=r"^[A-Za-z0-9._-]{8,40}$")],
    authorization: str = Header(""),
    s: Session = DB,
):
    return _partner_submit(s, "submit", authorization, idempotency_key, listing, images)


@router.post("/v1/prelisting")
def submit_prelisting(
    listing: Annotated[str, Form()],
    images: Annotated[list[UploadFile], File()],
    mode: Annotated[Literal["demo"], Form()],
    permitted: Annotated[Literal["yes"], Form()],
    idempotency_key: Annotated[str, Header(pattern=r"^[A-Za-z0-9._-]{8,40}$")],
    authorization: str = Header(""),
    s: Session = DB,
):
    return _partner_submit(
        s, "prelisting", authorization, idempotency_key, listing, images
    )


def _partner_get(s: Session, authorization: str, scope: str, analysis_id: str):
    user, token = _bearer(s, authorization, scope)
    record = s.scalar(
        select(Record).where(
            Record.kind == "op_job",
            Record.owner_id == user.id,
            Record.analysis_id == analysis_id,
        )
    )
    a = s.get(Analysis, analysis_id)
    if (
        not record
        or record.data["token_id"] != token.id
        or not a
        or a.owner_id != user.id
        or a.kind != "standard"
    ):
        raise HTTPException(404, "Partner submission unavailable.")
    return record, a


@router.get("/v1/submissions/{analysis_id}")
def partner_status(analysis_id: str, authorization: str = Header(""), s: Session = DB):
    return _partner_result(*_partner_get(s, authorization, "status", analysis_id))


@router.get("/v1/submissions/{analysis_id}/report")
def partner_report(analysis_id: str, authorization: str = Header(""), s: Session = DB):
    entry, a = _partner_get(s, authorization, "report", analysis_id)
    if a.status != "completed" or not a.snapshot:
        raise HTTPException(409, "Report unavailable. Check processing status.")
    result = _partner_result(entry, a)
    result["report"] = a.snapshot
    if entry.data["type"] == "prelisting":
        result["comparison"] = compare_listing(entry.data["listing"], a.snapshot)
    return result


def _minimum_group() -> int:
    return max(3, int(os.getenv("REGION_MIN_COUNT", "").strip() or "5"))


def _heatmap(areas: dict[str, Counter], minimum: int) -> list[dict]:
    cells = []
    for code, name, x, y in TILES:
        c = areas.get(name, Counter())
        cell = {"code": code, "name": name, "x": x, "y": y}
        if c["total"] >= minimum:
            cell["total"] = c["total"]
            # Do not disclose a small positive subgroup or its small complement.
            for key in ("suspected", "reviewed", "pending"):
                if (
                    c[key] in {0, c["total"]}
                    or minimum <= c[key] <= c["total"] - minimum
                ):
                    cell[key] = c[key]
        cells.append(cell)
    return cells


@router.get("/analytics")
def analytics(
    start: date | None = None,
    end: date | None = None,
    category: str = Query("", max_length=50),
    region: str = "",
    version: int | None = None,
    state: Literal["all", "pending", "clear", "revised"] = "all",
    mode: Literal["demo"] = "demo",
    page: int = Query(1, ge=1),
    rule: str = "",
    s: Session = DB,
    user: User = CURRENT,
):
    if user.role not in {"manufacturer", "inspector", "maintainer"}:
        raise HTTPException(
            403, "Analytics is restricted to inspection and maintenance accounts."
        )
    if region and region not in REGIONS:
        raise HTTPException(422, "Choose a listed state or union territory.")
    if start and end and start > end:
        raise HTTPException(422, "The end date must be on or after the start date.")
    stmt = select(Analysis).where(
        Analysis.kind.in_(["standard", "revision"]), Analysis.status == "completed"
    )
    aggregate_only = user.role == "maintainer"
    if not aggregate_only:
        own = Analysis.owner_id == user.id
        if user.role == "inspector":
            own = own | (Analysis.assigned_id == user.id)
        stmt = stmt.where(own)
    if start:
        stmt = stmt.where(Analysis.created_at >= start.isoformat())
    if end:
        stmt = stmt.where(
            Analysis.created_at <= end.isoformat() + "T23:59:59.999999+00:00"
        )
    stmt = stmt.order_by(
        Analysis.created_at.desc(), Analysis.id.desc()
    ).execution_options(yield_per=50)
    total = Counter()
    by_area = defaultdict(Counter)
    by_rule = defaultdict(Counter)
    by_day = defaultdict(Counter)
    titles = {}
    versions, categories = Counter(), Counter()
    items = []
    minimum = _minimum_group()
    for a in s.scalars(stmt):
        obj = a.snapshot
        if not obj or obj.get("mode") != mode:
            continue
        area = a.context.get("region")
        cat = a.context.get("category")
        versions[a.version] += 1
        categories[cat] += 1
        revised = bool(obj.get("revision"))
        if (
            category
            and category != cat
            or region
            and region != area
            or version is not None
            and version != a.version
            or state == "pending"
            and not a.needs_review
            or state == "clear"
            and a.needs_review
            or state == "revised"
            and not revised
        ):
            continue
        checks = obj["checks"]
        if rule and not any(c["id"] == rule and c["outcome"] == "Fail" for c in checks):
            continue
        unresolved = any(c["outcome"] == "Unverified" for c in checks)
        reviewed = (
            a.outcome == "Fail" and revised and not a.needs_review and not unresolved
        )
        stats = {
            "total": 1,
            "pending": int(a.needs_review),
            "uncertain": int(unresolved),
            "suspected": int(a.outcome == "Fail" and not reviewed),
            "reviewed": int(reviewed),
        }
        total.update(stats)
        by_day[a.created_at[:10]].update(stats)
        if area in REGIONS:
            by_area[area].update(stats)
        for c in checks:
            titles[c["id"]] = c["title"]
            by_rule[c["id"]].update(["total", c["outcome"]])
        if not aggregate_only and (page - 1) * 10 < total["total"] <= page * 10:
            items.append(
                {
                    "id": a.id,
                    "name": a.name,
                    "date": a.created_at[:10],
                    "outcome": a.outcome,
                    "pending": a.needs_review,
                    "version": a.version,
                }
            )
    private = aggregate_only or bool(region)
    suppressed = private and total["total"] < minimum

    def options(data):
        return sorted(
            key
            for key, count in data.items()
            if key and (not aggregate_only or count >= minimum)
        )

    return {
        "mode": mode,
        "minimum": minimum,
        "suppressed": suppressed,
        "aggregate_only": aggregate_only,
        "categories": options(categories),
        "versions": options(versions),
        "items": [] if suppressed else items,
        "volume": {} if suppressed else total,
        "map": _heatmap(by_area, minimum),
        "rules": [
            {"id": key, "title": titles[key], **values}
            for key, values in sorted(by_rule.items())
            if not private or values["total"] >= minimum
        ],
        "trend": [
            {"date": day, **v}
            for day, v in sorted(by_day.items())
            if not private or v["total"] >= minimum
        ],
    }
