"""Authenticated inspection decisions and a separate, synthetic rule library."""

import hashlib
import json
import re
from copy import deepcopy
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import engine
from .core import accessible, active, allow, audit, current, db, definitions, notify
from .models import Analysis, ReviewFlag, RuleSetVersion, User, now, uid
from .views import detail
from .worker import complete

router = APIRouter(prefix="/api")
DB = Annotated[Session, Depends(db)]
Actor = Annotated[User, Depends(current)]
Reason = Annotated[str, Field(min_length=1, max_length=1000)]
LABELS = {
    "net_quantity": "Net quantity",
    "mrp": "MRP",
    "manufacture_date": "Manufacture date",
    "use_by": "Use by",
    "best_before": "Best before",
    "packing_date": "Packing date",
    "import_date": "Import date",
    "product_name": "Product name",
    "batch": "Batch or lot",
}


class RequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Assignment(RequestBody):
    inspector_id: str


class Flag(RequestBody):
    note: Reason
    field_key: str = ""
    value: str = Field(default="", max_length=200)
    unit: str = Field(default="", max_length=16)
    region_ids: list[str] = Field(default_factory=list, max_length=32)


class Decision(RequestBody):
    decision: Literal["accept", "reject", "resolve"]
    reason: Reason


def _completed(s: Session, actor: User, aid: str) -> Analysis:
    allow(actor, "manufacturer", "inspector")
    a = accessible(s, actor, aid, standard=True, lock=True)
    if a.status != "completed" or not a.snapshot:
        raise HTTPException(409, "Finish processing before starting review.")
    return a


@router.get("/inspectors")
def inspectors(s: DB, user: Actor):
    allow(user, "manufacturer", "inspector")
    q = select(User).filter_by(role="inspector", active=True).order_by(User.name)
    return [{"id": u.id, "name": u.name} for u in s.scalars(q)]


@router.post("/analyses/{aid}/assign")
def assign(aid: str, body: Assignment, s: DB, user: Actor):
    a = _completed(s, user, aid)
    if a.owner_id != user.id:
        raise HTTPException(403, "Only the owner can assign this case.")
    if a.snapshot.get("revision"):
        raise HTTPException(409, "Change the assignment on the source analysis.")
    target = s.get(User, body.inspector_id) if body.inspector_id else None
    if body.inspector_id and (
        not target or not target.active or target.role != "inspector"
    ):
        raise HTTPException(422, "Select an active inspector.")
    target_id = target.id if target else None
    if a.assigned_id == target_id:
        return detail(s, a)
    # Revisions reference the same original photos, so change access together.
    stack = [a]
    while stack:
        case = stack.pop()
        case.assigned_id = target_id
        related = (
            select(Analysis)
            .filter_by(parent_id=case.id, owner_id=user.id)
            .with_for_update()
        )
        stack.extend(
            r for r in s.scalars(related) if r.snapshot and r.snapshot.get("revision")
        )
    audit(s, user.id, "assign:" + (target_id or "none"), aid)
    if target:
        notify(
            s,
            target_id,
            "assignment",
            "A label inspection was assigned to you.",
            uid(),
            aid,
        )
    s.commit()
    return detail(s, a)


def _field(body: Flag, snapshot: dict):
    key, val, unit = body.field_key, body.value, body.unit
    index = {r["id"]: r for r in snapshot["regions"]}
    if len(set(body.region_ids)) != len(body.region_ids) or any(
        r not in index for r in body.region_ids
    ):
        raise HTTPException(422, "Select evidence from this report.")
    if not key and not val and not unit:
        return
    if key not in LABELS or not val or not body.region_ids:
        raise HTTPException(
            422, "Choose a supported field, a corrected value and its evidence."
        )
    if key in ("net_quantity", "mrp"):
        units = {"INR"} if key == "mrp" else engine.UNITS
        if unit not in units or not re.fullmatch(
            r"-?[0-9]{1,18}(?:\.[0-9]{1,9})?", val
        ):
            raise HTTPException(
                422, "Use a decimal value and the unit printed on the label."
            )
    elif unit:
        raise HTTPException(422, "This field has no unit.")
    elif key not in ("batch", "product_name"):
        try:
            if date.fromisoformat(val).isoformat() != val:
                raise ValueError
        except ValueError as exc:
            raise HTTPException(
                422, "Use a valid calendar date in YYYY-MM-DD format."
            ) from exc
    return dict(
        key=key,
        label=LABELS[key],
        value=val,
        unit=unit,
        raw="\n".join(index[r]["text"] for r in body.region_ids),
        region_ids=body.region_ids,
        confidence=None,
        issue="",
        source="reviewer",
    )


@router.post("/analyses/{aid}/flags")
def flag(aid: str, body: Flag, s: DB, user: Actor):
    a = _completed(s, user, aid)
    _field(body, a.snapshot)
    row = ReviewFlag(
        analysis_id=aid,
        actor_id=user.id,
        data={**body.model_dump(), "actor": user.name, "decision": ""},
    )
    s.add(row)
    a.needs_review = True
    a.updated_at = now()
    s.flush()
    audit(s, user.id, "review.open", row.id)
    for person in {a.owner_id, a.assigned_id} - {None, user.id}:
        notify(s, person, "review", "A new review flag needs attention.", row.id, aid)
    s.commit()
    return detail(s, a)


def _revise(s, a, flag, user, reason):
    snapshot = deepcopy(a.snapshot)
    body = Flag(**{k: flag.data[k] for k in Flag.model_fields})
    after = _field(body, snapshot)
    before = [f for f in snapshot["fields"] if f["key"] == body.field_key]
    fields = [f for f in snapshot["fields"] if f["key"] != body.field_key] + [after]
    revision = Analysis(
        owner_id=a.owner_id,
        assigned_id=a.assigned_id,
        name=a.name,
        context=a.context,
        version=a.version,
        parent_id=a.id,
        kind="revision",
    )
    s.add(revision)
    s.flush()
    # A correction replays the original rule context and evidence, never today's pack.
    outcome = engine.evaluate(
        snapshot["pack"], fields, snapshot["context"], snapshot["regions"]
    )
    snapshot.update(outcome)
    snapshot.update(
        id=revision.id,
        parent_id=a.id,
        created_at=revision.created_at,
        completed_at=now(),
        fields=fields,
        revision=dict(
            field_key=body.field_key,
            before=before,
            after=after,
            actor=user.name,
            reason=reason,
            proposal=flag.data["note"],
            proposed_by=flag.data["actor"],
            flag_id=flag.id,
        ),
    )
    if snapshot.get("codes") and body.field_key in ("net_quantity", "product_name"):
        snapshot["notices"].append(
            "Code comparisons refer to the original printed readings."
        )
    if "india" in snapshot:
        from .india import guide

        snapshot["india"] = guide(a.context, fields)
    complete(s, revision, snapshot)
    return revision.id


@router.post("/analyses/{aid}/flags/{fid}/decide")
def decide(aid: str, fid: str, body: Decision, s: DB, user: Actor):
    allow(user, "inspector")
    a = _completed(s, user, aid)
    row = s.scalar(
        select(ReviewFlag).filter_by(id=fid, analysis_id=aid).with_for_update()
    )
    if not row:
        raise HTTPException(404, "Flag unavailable.")
    if row.status != "open":
        raise HTTPException(409, "A decision has already been recorded.")
    proposal = bool(row.data["field_key"])
    if proposal == (body.decision == "resolve"):
        raise HTTPException(
            422, "Accept or reject a proposed correction. Resolve a note."
        )
    if body.decision == "accept":
        row.revision_id = _revise(s, a, row, user, body.reason)
    row.status = {"accept": "accepted", "reject": "rejected", "resolve": "resolved"}[
        body.decision
    ]
    row.data = {**row.data, "decision": body.reason, "reviewer": user.name}
    row.reviewer_id = user.id
    row.decided_at = now()
    a.updated_at = now()
    s.flush()
    open_flag = s.scalar(
        select(ReviewFlag.id).filter_by(analysis_id=aid, status="open").limit(1)
    )
    a.needs_review = bool(
        open_flag or (a.snapshot["needs_review"] and not row.revision_id)
    )
    audit(s, user.id, "review." + row.status, fid)
    for person in {a.owner_id, a.assigned_id} - {None, user.id}:
        notify(
            s,
            person,
            "review",
            "Review flag " + row.status + ".",
            "decision-" + fid,
            aid,
        )
    s.commit()
    return detail(s, a)


class Draft(RequestBody):
    pack: dict
    expected_digest: str = ""


class Approval(RequestBody):
    reviewer_note: Reason
    expected_digest: str = ""


def _digest(pack):
    return hashlib.sha256(json.dumps(pack, sort_keys=True).encode()).hexdigest()


def _version(r):
    return {
        "version": r.version,
        "pack": r.pack,
        "state": r.state,
        "created_at": r.created_at,
        "reviewer": r.reviewer,
        "reviewer_note": r.reviewer_note,
        "published_at": r.published_at,
        "digest": _digest(r.pack),
    }


def _draft(s, version, expected=""):
    if s.bind.dialect.name == "sqlite":
        s.execute(
            update(RuleSetVersion)
            .where(RuleSetVersion.version == version)
            .values(state=RuleSetVersion.state)
        )
    row = s.get(RuleSetVersion, version, with_for_update=True)
    if not row:
        raise HTTPException(404, "Version unavailable.")
    if row.state != "draft":
        raise HTTPException(409, "Published versions are immutable. Create a draft.")
    if expected and expected != _digest(row.pack):
        raise HTTPException(
            409, "The draft has changed. Reload it and review the differences."
        )
    return row


@router.get("/rules")
def versions(s: DB, user: Actor):
    allow(user, "maintainer")
    return [
        _version(r)
        for r in s.scalars(
            select(RuleSetVersion).order_by(RuleSetVersion.version.desc())
        )
    ]


@router.post("/rules")
def create(s: DB, user: Actor):
    allow(user, "maintainer")
    if s.scalar(select(RuleSetVersion).filter_by(state="draft")):
        raise HTTPException(409, "A draft already exists. Resume editing it.")
    current_pack = active(s)
    version = (s.scalar(select(func.max(RuleSetVersion.version))) or 0) + 1
    pack = deepcopy(current_pack.pack) if current_pack else engine.demo_pack()
    pack["version"] = version
    row = RuleSetVersion(version=version, state="draft", pack=pack)
    s.add(row)
    audit(s, user.id, "rules.create", str(version))
    try:
        s.commit()
    except IntegrityError as exc:
        raise HTTPException(409, "A new version exists. Reload the library.") from exc
    return _version(row)


def _validate(pack, version):
    result = engine.validate(pack)
    if pack.get("version") != version:
        result["valid"] = False
        result["errors"].append("The pack must match the selected version.")
    return result


@router.post("/rules/{version}/validate")
def validate(version: int, body: Draft, s: DB, user: Actor):
    allow(user, "maintainer")
    if not s.get(RuleSetVersion, version):
        raise HTTPException(404, "Version unavailable.")
    return _validate(body.pack, version)


@router.put("/rules/{version}")
def save(version: int, body: Draft, s: DB, user: Actor):
    allow(user, "maintainer")
    row = _draft(s, version, body.expected_digest)
    result = _validate(body.pack, version)
    if not result["valid"]:
        raise HTTPException(422, " ".join(result["errors"]))
    row.pack = engine.Pack.model_validate(body.pack).model_dump()
    audit(s, user.id, "rules.save", str(version))
    s.commit()
    return _version(row)


@router.post("/rules/{version}/publish")
def publish(version: int, body: Approval, s: DB, user: Actor):
    allow(user, "maintainer")
    row = _draft(s, version, body.expected_digest)
    result = _validate(row.pack, version)
    if not result["valid"] or not result["fixtures"]:
        raise HTTPException(422, "Run and pass all required fixtures first.")
    previous = active(s)
    if previous:
        previous.state = "archived"
        s.flush()
    row.state = "published"
    row.reviewer_id = user.id
    row.reviewer = user.name
    row.reviewer_note = body.reviewer_note
    row.published_at = now()
    definitions(s, row.pack)
    audit(s, user.id, "rules.publish", str(version))
    for person in s.scalars(
        select(User.id).where(User.active, User.role != "consumer")
    ):
        notify(
            s,
            person,
            "rules",
            f"Demo rules v{version} now apply to new submissions.",
            str(version),
        )
    try:
        s.commit()
    except IntegrityError as exc:
        raise HTTPException(
            409, "The active version changed. Reload the library."
        ) from exc
    return _version(row)
