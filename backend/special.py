"""Private complaints, nutrition evidence and simulated scale readings.

These workflows consume the common image pipeline. Neither nutrition nor a
measurement edits the screening result.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal, Protocol

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import storage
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
    submit,
    uid,
)
from .engine import DISCLAIMER, WATERMARK

_session = Depends(db)
_principal = Depends(current)
_photos = File(...)
router = APIRouter(prefix="/api", tags=["Specialist workflows"])


# Only extract values with an explicit amount and unit. Keep the original
# region for every candidate, including ambiguous and low-confidence ones.
_NUMBER = r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?"
_PORTION = rf"({_NUMBER})\s*(g(?:rams?)?|ml|millilit(?:re|er)s?)\b"
_SERVING = re.compile(
    r"\bserv(?:ing|e)\s*(?:size|of)\b|\bsize\s+of\s+serving\b", re.IGNORECASE
)
_BASIS = re.compile(
    rf"\bper\s+(?:{_PORTION}|(?:one\s+|1\s+)?serv(?:ing|e)\b)", re.IGNORECASE
)
_NAMES = {
    "energy": ("Energy", r"energy"),
    "protein": ("Protein", r"proteins?"),
    "sugars": ("Sugars", r"(?:total\s+)?sugars?"),
    "fat": ("Fat", r"(?:total\s+)?fat"),
    "saturated_fat": (
        "Saturated fat",
        r"(?:of\s+which\s+)?saturat(?:ed\s+fat(?:ty\s+acids?)?|es)",
    ),
    "sodium": ("Sodium", r"sodium"),
}
_NUTRIENTS = {
    key: re.compile(rf"^[\s•*\-:|]*{label}\b(.*)$", re.IGNORECASE)
    for key, (_, label) in _NAMES.items()
}
_MEASURE = re.compile(
    rf"[\s:|]*(?:\(\s*(kcal|kj|mg|g)\s*\)\s*[:|]?\s*)?({_NUMBER})\s*(kcal|kj|mg|g)?\s*[|*]?",
    re.IGNORECASE,
)
_UNITS = {"kcal": "kcal", "kj": "kJ", "mg": "mg", "g": "g"}


def _portion(match: re.Match | None) -> tuple[str, str]:
    if not match or not match[1]:
        return "", ""
    return match[1].replace(",", ""), "g" if match[2].lower().startswith("g") else "mL"


def _candidate(region: dict, value: str, unit: str, threshold: float) -> dict:
    score = region.get("confidence")
    issue = ""
    if not value or len(value) > 12:
        issue = "The value or unit is unclear. Check the printed line."
    elif score is None or not threshold <= score <= 1:
        issue = "Check the original. OCR confidence is low or unavailable."
    return {"region": region, "value": value, "unit": unit, "issue": issue}


def _merge(label: str, candidates: list[dict]) -> dict:
    data = {
        "label": label,
        "value": None,
        "unit": None,
        "candidates": candidates,
        "issue": "",
    }
    if not candidates:
        data["issue"] = "No readable line found."
    elif len({(r["value"], r["unit"]) for r in candidates}) > 1:
        data["issue"] = "Different readings found. Check all panels."
    else:
        data.update(
            value=candidates[0]["value"] or None, unit=candidates[0]["unit"] or None
        )
        data["issue"] = next((r["issue"] for r in candidates if r["issue"]), "")
    return data


def nutrition(regions: list[dict], threshold: float = 0.85) -> dict:
    """Read a single-column nutrition panel and normalise supported portions."""
    serving, bases = [], []
    found = {key: [] for key in _NAMES}
    for region in regions:
        text = region["text"].strip()
        if _SERVING.search(text):
            portion = re.split(r"\bper\b", text, flags=re.IGNORECASE)[0]
            sizes = list(re.finditer(_PORTION, portion, re.IGNORECASE))
            value, unit = _portion(sizes[0] if len(sizes) == 1 else None)
            serving.append(_candidate(region, value, unit, threshold))
        basis_text = (
            ""
            if re.search(r"₹|\b(?:rs|inr|price|mrp)\b", text, re.IGNORECASE)
            else text
        )
        for basis in _BASIS.finditer(basis_text):
            value, unit = _portion(basis)
            if not value:
                # "Per serving (30 g)" gives both basis and serving size.
                size = re.match(
                    rf"\s*\(\s*{_PORTION}\s*\)", text[basis.end() :], re.IGNORECASE
                )
                if size:
                    serving.append(_candidate(region, *_portion(size), threshold))
            bases.append(_candidate(region, value or "serving", unit, threshold))
        for key, pattern in _NUTRIENTS.items():
            match = pattern.match(text)
            if not match:
                continue
            reading = _MEASURE.fullmatch(match[1])
            allowed = {"kcal", "kJ"} if key == "energy" else {"g", "mg"}
            value, unit = "", ""
            if reading:
                units = {_UNITS[u.lower()] for u in (reading[1], reading[3]) if u}
                if len(units) == 1 and units <= allowed:
                    value, unit = reading[2].replace(",", ""), units.pop()
            found[key].append(_candidate(region, value, unit, threshold))
            break

    serving_info = _merge("Serving size", serving)
    basis_info = _merge("Printed basis", bases)
    portion = serving_info if basis_info["value"] == "serving" else basis_info
    issue = ""
    if basis_info["issue"]:
        issue = "A single clear printed basis is required."
    elif portion["issue"] or Decimal(portion["value"]) <= 0:
        issue = "The printed serving size or basis is missing, unclear or zero."
    denominator = None if issue else f"100 {portion['unit']}"
    rows = []
    for key, (label, _) in _NAMES.items():
        row = _merge(label, found[key])
        row.update(normalized=None, calculation=None)
        if not issue and not row["issue"]:
            # A basis on an unrelated photo may describe a different panel.
            images = {r["region"]["image_id"] for r in bases}
            if any(c["region"]["image_id"] not in images for c in row["candidates"]):
                row["issue"] = "Include the printed basis on the same panel."
            else:
                amount = Decimal(row["value"]) * 100 / Decimal(portion["value"])
                row["normalized"] = str(
                    amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                )
                row["calculation"] = (
                    f"{row['value']} {row['unit']} × 100 ÷ {portion['value']} "
                    f"= {row['normalized']} {row['unit']} per {denominator}"
                )
        rows.append(row)
    return {
        "serving": serving_info,
        "basis": basis_info,
        "per": denominator,
        "issue": issue,
        "nutrients": rows,
        "threshold": threshold,
        "score": None,
        "rubric": None,
        "parser_version": "single-column-v1",
    }


# Device contract. Tolerance data is only accepted from the server. Deliberately
# no default rule, no client-provided MPE and no unauthenticated device input.
MassUnit = Literal["g", "kg"]
_MAX = Decimal(1000000)


class Simulation(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    instrument: str = Field(min_length=1, max_length=80)
    calibrated_until: date | None = None
    connected: bool = True
    unit: MassUnit
    gross: Decimal = Field(gt=0, le=_MAX, decimal_places=6)
    tare: Decimal = Field(ge=0, le=_MAX, decimal_places=6)
    declared: Decimal | None = Field(default=None, gt=0, le=_MAX, decimal_places=6)
    sampling: str = Field(min_length=1, max_length=300)

    @model_validator(mode="after")
    def check_mass(self):
        if self.tare > self.gross:
            raise ValueError("Tare must be at most the gross mass.")
        return self


@dataclass(frozen=True)
class MpeRule:
    """Reviewed maximum absolute error in the indicated mass unit."""

    version: str
    reviewer: str
    source: str
    unit: MassUnit
    tolerance: Decimal


class Scale(Protocol):
    def read(self, timestamp: datetime) -> dict: ...


class SimulatedScale:
    def __init__(self, sample: Simulation):
        self.sample = sample

    def read(self, timestamp: datetime) -> dict:
        sample = self.sample
        if not sample.connected:
            raise ConnectionError(
                "Simulator disconnected. Reconnect and retry. No reading was saved."
            )
        calibration = "unknown"
        if sample.calibrated_until is not None:
            calibration = (
                "current" if sample.calibrated_until >= timestamp.date() else "expired"
            )
        return {
            **sample.model_dump(mode="json"),
            "mode": "simulator",
            "recorded_at": timestamp.isoformat(),
            "calibration": calibration,
            "net": str(sample.gross - sample.tare),
        }


def read_scale(device: Scale, rule: MpeRule | None = None) -> dict:
    reading = device.read(datetime.now(UTC))
    reading.update(comparison=None, reason="", rule_version=None)
    if reading["calibration"] != "current":
        reading["reason"] = "A current calibration is required."
    elif not reading["declared"]:
        reading["reason"] = "Enter the declared mass for comparison."
    elif not (rule and rule.source and rule.version and rule.reviewer):
        reading["reason"] = "No reviewed maximum permissible error rule is configured."
    elif (
        rule.unit != reading["unit"]
        or not rule.tolerance.is_finite()
        or rule.tolerance < 0
    ):
        reading["reason"] = "No compatible tolerance is available for this reading."
    else:
        deviation = abs(Decimal(reading["net"]) - Decimal(reading["declared"]))
        reading.update(
            comparison="within" if deviation <= rule.tolerance else "outside",
            deviation=str(deviation),
            tolerance=str(rule.tolerance),
            rule_version=rule.version,
            source=rule.source,
            reviewer=rule.reviewer,
        )
    return reading


def _inspection(s: Session, user: User, analysis_id: str) -> Analysis:
    if user.role not in {"manufacturer", "inspector"}:
        raise HTTPException(403, "An inspection account is required.")
    analysis = s.get(Analysis, analysis_id)
    if not analysis or not (
        user.id == analysis.owner_id
        or (user.role == "inspector" and user.id == analysis.assigned_id)
    ):
        raise HTTPException(404, "Inspection unavailable.")
    if analysis.status != "completed" or not analysis.snapshot:
        raise HTTPException(
            409, "Wait for screening to finish before opening this report."
        )
    return analysis


def _header(a: Analysis) -> dict:
    return {
        "analysis_id": a.id,
        "name": a.name,
        "completed_at": a.snapshot["completed_at"],
        "mode": a.snapshot["mode"],
        "version": a.version,
        "disclaimer": DISCLAIMER,
        "watermark": WATERMARK if a.snapshot["mode"] == "demo" else "",
    }


@router.get("/nutrition/{analysis_id}")
def nutrition_report(analysis_id: str, s: Session = _session, user: User = _principal):
    a = _inspection(s, user, analysis_id)
    snapshot = a.snapshot
    return {
        **_header(a),
        **nutrition(snapshot["regions"], snapshot["pack"]["threshold"]),
    }


@router.get("/scale/{analysis_id}")
def scale_history(analysis_id: str, s: Session = _session, user: User = _principal):
    a = _inspection(s, user, analysis_id)
    readings = s.scalars(
        select(Record)
        .where(Record.analysis_id == a.id, Record.kind == "simulation")
        .order_by(Record.created_at.desc())
    )
    return {**_header(a), "readings": [{"id": r.id, **r.data} for r in readings]}


@router.post("/scale/{analysis_id}", status_code=201)
def weigh(
    analysis_id: str,
    payload: Simulation,
    s: Session = _session,
    user: User = _principal,
):
    a = _inspection(s, user, analysis_id)
    try:
        result = read_scale(SimulatedScale(payload))
    except ConnectionError as exc:
        raise HTTPException(409, str(exc)) from exc
    record_id = uid()
    s.add(
        Record(
            id=record_id,
            owner_id=user.id,
            kind="simulation",
            analysis_id=a.id,
            data=result,
            created_at=now(),
        )
    )
    audit(s, user.id, "scale.simulate", record_id)
    s.commit()
    return {"id": record_id, **result}


# Complaint metadata stays outside Analysis.context and the report snapshot.
# Even the assigned officer cannot search another consumer's case history.
def _complaint_query(user: User):
    q = (
        select(Record, Analysis)
        .join(Analysis, Analysis.id == Record.analysis_id)
        .where(
            Record.kind == "complaint",
            Analysis.kind == "complaint",
            Record.owner_id == Analysis.owner_id,
        )
    )
    if user.role == "consumer":
        return q.where(Record.owner_id == user.id)
    if user.role == "inspector":
        return q.where(Analysis.assigned_id == user.id)
    raise HTTPException(403, "Consumer or assigned inspector access is required.")


def _route(s: Session, region: str, *, escalation: bool = False) -> User | None:
    """Only the operator can map state names to provisioned internal accounts."""
    key = "COMPLAINT_ESCALATIONS" if escalation else "COMPLAINT_ROUTES"
    try:
        mapping = json.loads(os.getenv(key, "").strip() or "{}")
        if not isinstance(mapping, dict) or not all(
            isinstance(v, str) and v.strip() for v in mapping.values()
        ):
            raise ValueError
    except ValueError as exc:
        raise HTTPException(
            503, "Complaint routing is unavailable. Contact the administrator."
        ) from exc
    target = mapping.get(region, mapping.get("*"))
    if mapping and not target:
        raise HTTPException(503, "No routing desk configured for this jurisdiction.")
    if escalation and not mapping:
        return None
    query = select(User).where(User.role == "inspector", User.active.is_(True))
    if target:
        query = query.where(User.email == target.strip().lower())
    officer = s.scalar(query.order_by(User.email).limit(1))
    if not officer:
        raise HTTPException(
            503, "No active inspector for this desk. Contact the administrator."
        )
    return officer


def _transitions(data: dict) -> list[str]:
    state = data["history"][-1]["status"]
    if state in {"Resolved", "Duplicate", "Closed"}:
        return []
    options = ["Investigating", "Escalated"]
    if state in {"In review", "Received"}:
        options.insert(0, "In review")
        if data.get("possible_duplicate"):
            options.append("Duplicate")
    if state == "Escalated":
        options.remove("Escalated")
    if state in {"Investigating", "Escalated"}:
        options.append("Resolved")
    options.append("Closed")
    return options


def _receipt(record: Record, analysis: Analysis, user: User) -> dict:
    data = record.data
    return {
        "id": record.id,
        "analysis_id": analysis.id,
        "created_at": record.created_at,
        "processing": analysis.status,
        "issue": data["issue"],
        "product": analysis.name,
        "status": data["history"][-1]["status"],
        "history": data["history"],
        "contact": data["contact"],
        "region": data["region"],
        "desk": data.get("desk", "General review"),
        "next_steps": _transitions(data) if user.role == "inspector" else [],
        "investigation": data.get("investigation", [])
        if user.role == "inspector"
        else [],
        # Candidate links for the same consumer only. Officers still need
        # explicit assignment to open either report.
        "possible_duplicate": data["possible_duplicate"]
        if user.role == "inspector"
        else None,
    }


@router.get("/complaints")
def complaints(
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=50),
    s: Session = _session,
    user: User = _principal,
):
    rows = s.execute(
        _complaint_query(user)
        .order_by(Record.created_at.desc())
        .offset(offset)
        .limit(limit + 1)
    ).all()
    return {
        "items": [_receipt(r, a, user) for r, a in rows[:limit]],
        "more": len(rows) > limit,
    }


@router.get("/complaints/{receipt_id}")
def receipt(receipt_id: str, s: Session = _session, user: User = _principal):
    row = s.execute(_complaint_query(user).where(Record.id == receipt_id)).first()
    if not row:
        raise HTTPException(404, "Receipt unavailable.")
    return _receipt(*row, user)


@router.post("/complaints", status_code=201)
def file_complaint(
    images: list[UploadFile] = _photos,
    product: str = Form(..., max_length=100),
    issue: str = Form(..., max_length=1000),
    request_id: str = Form(..., min_length=8, max_length=64, pattern=r"^[\w-]+$"),
    demo: bool = Form(False),
    contact: str = Form("", max_length=140),
    contact_consent: bool = Form(False),
    region: str = Form("", max_length=60),
    location_consent: bool = Form(False),
    s: Session = _session,
    user: User = _principal,
):
    if user.role != "consumer":
        raise HTTPException(
            403, "Sign in with a consumer account to submit a complaint."
        )
    if not demo:
        raise HTTPException(
            422, "Select demonstration screening to submit this private receipt."
        )
    if not 1 <= len(images) <= 6 or not product.strip() or not issue.strip():
        raise HTTPException(
            422, "Enter the product and issue, and add one to six photos."
        )
    if (contact.strip() and not contact_consent) or (
        region.strip() and not location_consent
    ):
        raise HTTPException(
            422,
            "Remove optional data or consent to sharing it with the assigned officer.",
        )
    key = f"receipt:{user.id}:{request_id}"
    predicate = _complaint_query(user).where(Record.unique_key == key)
    existing = s.execute(predicate).first()
    if existing:
        return _receipt(*existing, user)
    from .operations import REGIONS

    region = region.strip()
    if region and region not in REGIONS:
        raise HTTPException(
            422, "Select an Indian state or union territory, or omit the location."
        )
    officer = _route(s, region)
    desk = f"{region} review" if region else "General review"
    analysis = new_analysis(
        s,
        user,
        product.strip(),
        {
            "category": "Other",
            "origin": "unknown",
            "jurisdiction": "IN",
            "date": datetime.now(UTC).date().isoformat(),
            "mode": "demo",
        },
        kind="complaint",
    )
    analysis.assigned_id = officer.id
    hashes = []
    staged = []
    try:
        for i, photo in enumerate(images):
            content = photo.file.read(
                int(os.environ.get("MAX_IMAGE_BYTES", "").strip() or "10485760") + 1
            )
            hashes.append(hashlib.sha256(content).hexdigest())
            image = attach(
                s,
                analysis,
                content,
                photo.filename or "photo.jpg",
                ("front", "back")[i] if i < 2 else "other",
            )
            staged.extend([image.storage_key, image.storage_key + ".png"])
        prior = s.scalars(
            select(Record)
            .join(Analysis, Analysis.id == Record.analysis_id)
            .where(
                Record.kind == "complaint",
                Record.owner_id == user.id,
                Analysis.assigned_id == officer.id,
            )
            .order_by(Record.created_at.desc())
        )
        match = next(
            (r.id for r in prior if sorted(r.data["hashes"]) == sorted(hashes)), None
        )
        created = now()
        receipt_id = uid()
        record = Record(
            id=receipt_id,
            kind="complaint",
            owner_id=user.id,
            analysis_id=analysis.id,
            created_at=created,
            unique_key=key,
            data={
                "issue": issue.strip(),
                "contact": contact.strip(),
                "region": region,
                "desk": desk,
                "contact_consent": contact_consent,
                "location_consent": location_consent,
                "hashes": hashes,
                "possible_duplicate": match,
                "history": [
                    {
                        "status": "Received",
                        "at": created,
                        "note": "Assigned for private review.",
                    }
                ],
            },
        )
        s.add(record)
        submit(s, analysis)
        audit(s, user.id, "complaint.file", receipt_id)
        notify(
            s,
            officer.id,
            "assignment",
            "A private complaint is ready for triage.",
            f"complaint:{receipt_id}",
            analysis.id,
        )
        s.commit()
    except (HTTPException, IntegrityError) as exc:
        s.rollback()
        for object_key in staged:
            with suppress(Exception):
                storage.remove(object_key)
        if isinstance(exc, HTTPException):
            raise
        existing = s.execute(predicate).first()
        if not existing:
            raise
        return _receipt(*existing, user)
    return _receipt(record, analysis, user)


class Triage(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    status: Literal[
        "In review", "Investigating", "Escalated", "Resolved", "Duplicate", "Closed"
    ]
    investigation: str = Field(default="", max_length=1000)
    note: str = Field(min_length=1, max_length=500)
    revision: int = Field(ge=1)


@router.post("/complaints/{receipt_id}/triage")
def triage(
    receipt_id: str,
    decision: Triage,
    s: Session = _session,
    user: User = _principal,
):
    if user.role != "inspector":
        raise HTTPException(403, "An assigned inspector is required.")
    row = s.execute(
        _complaint_query(user).where(Record.id == receipt_id).with_for_update()
    ).first()
    if not row:
        raise HTTPException(404, "Receipt unavailable.")
    record, analysis = row
    history = record.data["history"]
    if len(history) != decision.revision or history[-1]["status"] in {
        "Closed",
        "Resolved",
        "Duplicate",
    }:
        raise HTTPException(
            409, "This receipt has changed or is closed. Refresh to check its status."
        )
    if decision.status == "Duplicate" and not record.data["possible_duplicate"]:
        raise HTTPException(
            422, "No earlier receipt with matching photos was found for this consumer."
        )
    if decision.status not in _transitions(record.data):
        raise HTTPException(
            422, "Start an investigation or escalate the complaint before resolving it."
        )
    if (
        decision.status in {"Investigating", "Escalated", "Resolved"}
        and not decision.investigation
    ):
        raise HTTPException(
            422,
            "Record the evidence, escalation reason or resolution in the investigation notes.",
        )
    update = {"status": decision.status, "at": now(), "note": decision.note}
    private = list(record.data.get("investigation", []))
    if decision.investigation:
        private.append(
            {
                "status": decision.status,
                "at": update["at"],
                "note": decision.investigation,
            }
        )
    data = {**record.data, "history": [*history, update], "investigation": private}
    transfer = False
    if decision.status == "Escalated":
        supervisor = _route(s, data["region"], escalation=True)
        if supervisor and supervisor.id != user.id:
            transfer = True
            analysis.assigned_id = supervisor.id
            data["possible_duplicate"] = None
            data["desk"] = "Internal escalation review"
        else:
            data["desk"] = "Escalated · awaiting internal review"
    record.data = data
    s.add(
        Record(
            id=uid(),
            owner_id=user.id,
            kind="triage",
            analysis_id=analysis.id,
            created_at=update["at"],
            unique_key=f"triage:{receipt_id}:{decision.revision}",
            data={"receipt_id": receipt_id, "status": decision.status},
        )
    )
    try:
        audit(s, user.id, "complaint.triage", receipt_id)
        if transfer:
            audit(s, user.id, "complaint.reassign", receipt_id)
            notify(
                s,
                analysis.assigned_id,
                "assignment",
                "A complaint was escalated for internal review.",
                f"escalate:{receipt_id}:{decision.revision}",
                analysis.id,
            )
        notify(
            s,
            record.owner_id,
            "review",
            f"Complaint status updated to {decision.status}.",
            f"triage:{receipt_id}:{decision.revision}",
            analysis.id,
        )
        s.commit()
    except IntegrityError as exc:
        s.rollback()
        raise HTTPException(409, "Refresh to load the current receipt.") from exc
    if transfer:
        return {"id": receipt_id, "transferred": True}
    return _receipt(record, analysis, user)
