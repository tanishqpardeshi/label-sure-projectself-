"""Personalised reference guidance. No role grants or decision-engine overrides."""

from datetime import date as CalendarDate
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import core
from .models import Record, User

router = APIRouter(prefix="/api/india")
S = Depends(core.db)
U = Depends(core.current)
DEFAULT = {
    "manufacturer": "Manufacturer",
    "consumer": "Consumer",
    "inspector": "Legal Metrology Inspector",
    "maintainer": "Administrator",
}
VIEWS = [
    *DEFAULT.values(),
    "MSME",
    "Packer",
    "Importer",
    "E-commerce seller",
    "Grievance officer",
]
PACKS = ["Unknown", "Retail", "Wholesale", "Industrial", "Institutional"]


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    perspective: str | None = None
    package: str | None = None
    online: bool | None = None
    category: (
        Literal[
            "Food",
            "Beverages",
            "Cosmetics",
            "Electronics",
            "Personal care",
            "Household",
            "Other",
            "Unknown",
        ]
        | None
    ) = None
    origin: Literal["domestic", "imported", "unknown"] | None = None
    region: str | None = None
    date: CalendarDate | None = None
    exception: str | None = Field(default=None, max_length=300)


def preferences(s, user):
    row = s.scalar(select(Record).filter_by(owner_id=user.id, kind="india_preferences"))
    return dict(
        perspective=DEFAULT[user.role],
        package="Unknown",
        online=False,
        category="Unknown",
        origin="unknown",
        region="",
        date=CalendarDate.today().isoformat(),
        exception="",
    ) | (row.data if row else {})


def change(s, user, body):
    from .operations import REGIONS

    edits = body.model_dump(mode="json", exclude_none=True)
    if (
        body.perspective is not None
        and body.perspective not in VIEWS
        or body.package is not None
        and body.package not in PACKS
        or body.region
        and body.region not in REGIONS
    ):
        raise HTTPException(422, "Select a listed perspective, state and package type.")
    row = s.scalar(select(Record).filter_by(owner_id=user.id, kind="india_preferences"))
    if not row:
        row = Record(
            owner_id=user.id,
            kind="india_preferences",
            unique_key="india:" + user.id,
            data={},
        )
        s.add(row)
    row.data = {**row.data, **edits}
    core.audit(s, user.id, "india.preferences", user.id)
    s.flush()


def history(s):
    return [
        dict(r.data, id=r.id, created_at=r.created_at)
        for r in s.scalars(
            select(Record)
            .filter_by(kind="india_notice")
            .order_by(Record.created_at.desc())
        )
    ]


def pin(s, a):
    prefs = preferences(s, s.get(User, a.owner_id))
    c = dict(a.context)
    c["perspective"] = prefs["perspective"]
    c["package"] = c.get("package") or prefs["package"]
    if c.get("online") is None:
        c["online"] = prefs["online"] or c.get("source") == "partner sandbox"
    c["guidance_version"] = "IN-1"
    c["reference_notes"] = [
        n
        for n in history(s)
        if n["start"] <= c["date"]
        and (not n["end"] or n["end"] >= c["date"])
        and (not n["region"] or n["region"] == c.get("region"))
    ]
    a.context = c


def guide(context, fields=None):
    from .catalog import checklist

    # Focus affects order only. Never hide a requirement based on occupation.
    order = {
        "Manufacturer": "PC-02 PC-05 PC-06 PC-07 PC-08 PC-13 PC-15",
        "MSME": "PC-01 PC-15 PC-02 PC-06 PC-08 PC-10",
        "Consumer": "PC-08 PC-10 CP-01 CP-03 EC-01 PC-06",
        "Legal Metrology Inspector": "PC-01 PC-13 PC-14 LM-03 GR-01 ST-01",
        "Administrator": "ST-01 PC-01 CP-03 BIS-01 GR-01",
        "Importer": "PC-03 PC-04 PC-15 FS-10",
        "Packer": "PC-02 PC-06 PC-07 PC-13 PC-15",
        "E-commerce seller": "PC-11 EC-03 EC-02 EC-01",
        "Grievance officer": "EC-01 CP-03 CP-02 PC-10 ST-01",
    }.get(context.get("perspective"), "").split()
    rows = checklist(context, fields)
    for row in rows:
        row["focus"] = row["id"] in order and row["status"] != "Excluded"
    return sorted(
        rows, key=lambda row: order.index(row["id"]) if row["focus"] else len(order)
    )


@router.get("")
def read(s: Session = S, user: User = U):
    p = preferences(s, user)
    return dict(
        preferences=p, views=VIEWS, packages=PACKS, rules=guide(p), history=history(s)
    )


@router.put("")
def update(body: Preferences, s: Session = S, user: User = U):
    change(s, user, body)
    s.commit()
    return read(s, user)


class Notice(BaseModel):
    rule: str
    citation: str = Field(min_length=5, max_length=260)
    text: str = Field(min_length=12, max_length=600)
    region: str = ""
    start: CalendarDate
    end: CalendarDate | None = None


@router.post("/notes")
def note(body: Notice, s: Session = S, user: User = U):
    from .operations import REGIONS

    core.allow(user, "maintainer")
    if (
        body.region
        and body.region not in REGIONS
        or body.end
        and body.end < body.start
        or body.rule not in {r["id"] for r in guide(preferences(s, user))}
        or len(body.citation.strip()) < 5
        or len(body.text.strip()) < 12
    ):
        raise HTTPException(422, "Check the reference, scope and effective dates.")
    row = Record(
        owner_id=user.id,
        kind="india_notice",
        data=dict(body.model_dump(mode="json"), administrator=user.name),
    )
    s.add(row)
    s.flush()
    core.audit(s, user.id, "india.note", row.id)
    for target in s.scalars(select(User).filter_by(active=True)):
        core.notify(
            s,
            target.id,
            "rules",
            f"New reference note for {body.rule}. See India rules.",
            row.id,
        )
    s.commit()
    return read(s, user)
