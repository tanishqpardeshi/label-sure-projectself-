"""Maintainer-only FastAPI parity endpoints for /api/users, /api/audit, and /api/privacy.

Matches the Express contract in server/admin.ts and frontend/src/Admin.tsx while
reusing existing SQLAlchemy models, Argon2 hashing, audit logging, and storage helpers.
"""

from __future__ import annotations

import re
import threading
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StrictBool, StrictInt
from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.orm import Session

from . import core, storage
from .account import hasher
from .models import (
    Analysis,
    AuditEvent,
    ImageAsset,
    LoginSession,
    Record,
    User,
    now,
)

router = APIRouter(prefix="/api", tags=["Administration"])
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_RETENTION_KEY = "privacy:retention"
_CLEANUP_PREFIX = "cleanup:"
_STORAGE_KEY_RE = re.compile(r"^[a-f0-9]{24}$")
# Process-local lock pairs with the PostgreSQL transaction-scoped advisory lock below
# so concurrent cleanup/deletion calls serialize on both SQLite and multi-worker PostgreSQL.
_CLEANUP_LOCK = threading.RLock()
_CLEANUP_ADVISORY_KEY = 7326034
RoleName = Literal["manufacturer", "inspector", "maintainer", "consumer"]


def _maintainer(user: Annotated[User, Depends(core.current)]) -> User:
    core.allow(user, "maintainer")
    return user


DB = Annotated[Session, Depends(core.db)]
AdminUser = Annotated[User, Depends(_maintainer)]


class CreateUserBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    role: RoleName
    password: SecretStr = Field(min_length=12, max_length=256)


class PatchUserBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: RoleName | None = None
    active: StrictBool | None = None


class RetentionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    days: StrictInt = Field(ge=1, le=3650)


class DeleteRecordBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: str = Field(min_length=1, max_length=128)
    count: StrictInt = Field(ge=1)


def _account(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "role": user.role,
        "active": bool(user.active),
    }


def _family(s: Session, root_id: str) -> set[str]:
    """Return root analysis ID plus all descendant revision analysis IDs."""
    ids = {root_id}
    frontier = [root_id]
    rows = s.execute(
        select(Analysis.id, Analysis.parent_id).where(Analysis.kind == "revision")
    ).all()
    children: dict[str, list[str]] = {}
    for aid, parent_id in rows:
        if parent_id:
            children.setdefault(parent_id, []).append(aid)
    while frontier:
        current_id = frontier.pop()
        for child_id in children.get(current_id, ()):
            if child_id not in ids:
                ids.add(child_id)
                frontier.append(child_id)
    return ids


def _retention_days(s: Session) -> int | None:
    rec = s.scalar(
        select(Record).filter_by(kind="privacy_settings", unique_key=_RETENTION_KEY)
    )
    if not rec:
        return None
    days = rec.data.get("days")
    return days if isinstance(days, int) and not isinstance(days, bool) else None


def _acquire_cleanup_lock(s: Session) -> None:
    bind = s.get_bind()
    if bind.dialect.name == "postgresql":
        s.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _CLEANUP_ADVISORY_KEY})


def _pending_cleanup_records(s: Session, *, for_update: bool = False) -> list[Record]:
    q = select(Record).filter_by(kind="pending_cleanup").order_by(Record.id.asc())
    if for_update:
        q = q.with_for_update()
    return list(s.scalars(q))


def _is_storage_key_referenced(s: Session, key: str) -> bool:
    if not key:
        return False
    row = s.scalar(
        select(ImageAsset.id).where(ImageAsset.storage_key == key).limit(1).with_for_update()
    )
    return row is not None


def _queue_pending_cleanup(s: Session, actor_id: str, keys: list[str]) -> None:
    stamp = now()
    for key in keys:
        if not _STORAGE_KEY_RE.fullmatch(key):
            continue
        uk = _CLEANUP_PREFIX + key
        existing = s.scalar(
            select(Record).filter_by(unique_key=uk).with_for_update()
        )
        if not existing:
            s.add(
                Record(
                    owner_id=actor_id,
                    kind="pending_cleanup",
                    unique_key=uk,
                    data={"storage_key": key, "queued_at": stamp, "attempts": 0},
                )
            )


def _process_pending_cleanup(
    s: Session,
    actor_id: str,
    *,
    only_keys: set[str] | None = None,
) -> tuple[int, int]:
    """Delete unreferenced pending keys and drop stale entries whose keys were reused.

    Must be called while holding _CLEANUP_LOCK. Returns (remaining_failed, skipped_referenced).
    """
    _acquire_cleanup_lock(s)
    pending = _pending_cleanup_records(s, for_update=True)
    remaining = 0
    skipped = 0
    stamp = now()
    for rec in pending:
        key = str(rec.data.get("storage_key") or "")
        if only_keys is not None and key not in only_keys:
            continue
        if not _STORAGE_KEY_RE.fullmatch(key):
            attempts = int(rec.data.get("attempts") or 0) + 1
            rec.data = {**rec.data, "attempts": attempts, "last_attempt_at": stamp}
            remaining += 1
            continue
        # Always re-check live ImageAsset references immediately before removing bytes
        # so reused or concurrently attached assets are never deleted.
        if _is_storage_key_referenced(s, key):
            s.delete(rec)
            core.audit(s, actor_id, "privacy.cleanup.skipped_referenced", key)
            skipped += 1
            continue
        if _remove_storage_pair(key):
            s.delete(rec)
        else:
            attempts = int(rec.data.get("attempts") or 0) + 1
            rec.data = {**rec.data, "attempts": attempts, "last_attempt_at": stamp}
            remaining += 1
    return remaining, skipped


def _remove_storage_pair(key: str) -> bool:
    if not _STORAGE_KEY_RE.fullmatch(key):
        return False
    try:
        storage.remove(key)
        storage.remove(key + ".png")
        return True
    except Exception:
        return False


def _parse_iso(stamp: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


@router.get("/audit")
def list_audit(
    response: Response,
    s: DB,
    _actor: AdminUser,
    q: str = "",
    offset: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=500),
):
    """Return newest-first audit events matching optional search term (array parity)."""
    query = select(AuditEvent)
    term = q.strip()
    if term:
        query = query.where(
            or_(
                AuditEvent.action.icontains(term, autoescape=True),
                AuditEvent.target_id.icontains(term, autoescape=True),
                AuditEvent.actor_id.icontains(term, autoescape=True),
                AuditEvent.created_at.icontains(term, autoescape=True),
            )
        )
    total = s.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = s.scalars(
        query.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    response.headers["X-Total-Count"] = str(total)
    return [
        {
            "id": e.id,
            "actor_id": e.actor_id,
            "action": e.action,
            "target_id": e.target_id,
            "created_at": e.created_at,
            "outcome": e.outcome,
        }
        for e in rows
    ]


@router.get("/users")
def list_users(
    response: Response,
    s: DB,
    _actor: AdminUser,
    offset: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=500),
):
    """List provisioned user accounts without password hashes or provider secrets."""
    total = s.scalar(select(func.count()).select_from(User)) or 0
    rows = s.scalars(
        select(User).order_by(User.created_at.asc(), User.id.asc()).offset(offset).limit(limit)
    ).all()
    response.headers["X-Total-Count"] = str(total)
    return [_account(u) for u in rows]


@router.post("/users", status_code=201)
def create_user(body: CreateUserBody, s: DB, actor: AdminUser):
    """Provision a new non-demo account with Argon2 password hashing and audit logging."""
    name = body.name.strip()
    email = body.email.strip().lower()
    password = body.password.get_secret_value()
    if (
        not name
        or len(name) > 100
        or len(email) > 254
        or not _EMAIL_RE.fullmatch(email)
        or email.endswith("@demo.invalid")
        or not 12 <= len(password) <= 256
    ):
        raise HTTPException(
            422, "Check name, email, role and password (12–256 characters)."
        )
    if s.scalar(select(User).filter_by(email=email)):
        raise HTTPException(409, "Email already in use.")
    user = User(
        name=name,
        email=email,
        role=body.role,
        password_hash=hasher.hash(password),
        active=True,
        prefs=dict.fromkeys(["assignment", "batch", "review", "rules"], True),
    )
    s.add(user)
    s.flush()
    core.audit(s, actor.id, "user.provision." + body.role, user.id)
    s.commit()
    return _account(user)


@router.patch("/users/{user_id}")
def update_user(user_id: str, body: PatchUserBody, s: DB, actor: AdminUser):
    """Update a user's role or active status, revoking all sessions and partner tokens."""
    user = s.get(User, user_id)
    if not user:
        raise HTTPException(404, "Not found.")
    if user.id == actor.id or user.email.endswith("@demo.invalid"):
        raise HTTPException(409, "Your own access and demo identities are protected.")
    new_role = body.role if body.role is not None else user.role
    new_active = body.active if body.active is not None else bool(user.active)
    if new_role != user.role:
        core.audit(s, actor.id, f"user.role.{user.role}.{new_role}", user.id)
    if new_active != bool(user.active):
        core.audit(
            s,
            actor.id,
            "user.reactivate" if new_active else "user.suspend",
            user.id,
        )
    user.role = new_role
    user.active = new_active
    s.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
    for token in s.scalars(select(Record).filter_by(owner_id=user.id, kind="op_token")):
        token.data = {**token.data, "revoked": now()}
    s.commit()
    return _account(user)


@router.get("/privacy")
def get_privacy(s: DB, _actor: AdminUser):
    """Return retention window, pending unconfirmed deletions, and root analysis inventory."""
    days = _retention_days(s)
    cutoff = datetime.now(UTC) - timedelta(days=days) if days is not None else None
    roots = s.scalars(
        select(Analysis)
        .where(Analysis.kind != "revision")
        .order_by(Analysis.created_at.desc(), Analysis.id.desc())
    ).all()
    records = []
    for a in roots:
        created_dt = _parse_iso(a.created_at)
        expired = bool(cutoff is not None and created_dt is not None and created_dt <= cutoff)
        records.append(
            {
                "id": a.id,
                "created_at": a.created_at,
                "kind": a.kind,
                "status": a.status,
                "count": len(_family(s, a.id)),
                "expired": expired,
            }
        )
    return {
        "days": days,
        "records": records,
        "pending": len(_pending_cleanup_records(s)),
    }


@router.put("/privacy")
def set_retention(body: RetentionBody, s: DB, actor: AdminUser):
    """Persist the manual-review retention window in days (1–3650)."""
    rec = s.scalar(
        select(Record)
        .filter_by(kind="privacy_settings", unique_key=_RETENTION_KEY)
        .with_for_update()
    )
    if rec:
        rec.data = {"days": int(body.days)}
    else:
        s.add(
            Record(
                owner_id=actor.id,
                kind="privacy_settings",
                unique_key=_RETENTION_KEY,
                data={"days": int(body.days)},
            )
        )
    core.audit(s, actor.id, "privacy.retention", str(body.days))
    s.commit()
    return {"days": int(body.days)}


@router.post("/privacy/cleanup")
def retry_cleanup(s: DB, actor: AdminUser):
    """Retry pending unconfirmed object deletions with live reference re-checks."""
    with _CLEANUP_LOCK:
        remaining, _skipped = _process_pending_cleanup(s, actor.id)
        core.audit(s, actor.id, "privacy.cleanup.retry", str(remaining))
        s.commit()
    if remaining:
        raise HTTPException(
            503, f"{remaining} object deletion(s) could not be confirmed. Retry cleanup."
        )
    return {"cleanup": "confirmed", "pending": 0}


@router.delete("/privacy/{analysis_id}")
def delete_privacy_record(
    analysis_id: str,
    body: DeleteRecordBody,
    s: DB,
    actor: AdminUser,
):
    """Delete a root analysis family, queueing durable cleanup before removing object bytes."""
    with _CLEANUP_LOCK:
        _acquire_cleanup_lock(s)
        root = s.scalar(
            select(Analysis).where(Analysis.id == analysis_id).with_for_update()
        )
        if not root or root.kind == "revision":
            raise HTTPException(404, "Not found.")
        ids = _family(s, root.id)
        locked_rows = s.scalars(
            select(Analysis).where(Analysis.id.in_(ids)).with_for_update()
        ).all()
        statuses = {row.status for row in locked_rows}
        if (
            body.confirm != root.id
            or body.count != len(ids)
            or bool(statuses & {"processing", "queued"})
        ):
            raise HTTPException(
                409,
                "Check the record and revision count. Running scans cannot be deleted.",
            )
        candidate_keys = set(
            s.scalars(
                select(ImageAsset.storage_key)
                .where(ImageAsset.analysis_id.in_(ids))
                .with_for_update()
            ).all()
        )
        # Remove deleted analysis IDs from batch manifests before erasing rows.
        for batch in s.scalars(
            select(Record).filter_by(kind="op_batch").with_for_update()
        ):
            rows = batch.data.get("rows", [])
            remaining_rows = [row for row in rows if row.get("id") not in ids]
            if len(remaining_rows) < len(rows):
                batch.data = {**batch.data, "rows": remaining_rows}
        for aid in sorted(ids):
            core.audit(s, actor.id, "record.delete", aid)
        # Delete child revisions before root so FK constraints stay clean across backends.
        s.execute(delete(Analysis).where(Analysis.id.in_(ids - {root.id})))
        s.execute(delete(Analysis).where(Analysis.id == root.id))
        s.flush()
        still_referenced = (
            set(
                s.scalars(
                    select(ImageAsset.storage_key).where(
                        ImageAsset.storage_key.in_(candidate_keys)
                    )
                ).all()
            )
            if candidate_keys
            else set()
        )
        unshared_keys = sorted(candidate_keys - still_referenced)
        # Persist pending_cleanup entries inside the SAME transaction as row deletion so
        # an interruption after commit never orphans object keys silently.
        _queue_pending_cleanup(s, actor.id, unshared_keys)
        s.commit()

        if not unshared_keys:
            return {"deleted": len(ids), "cleanup": "confirmed"}

        remaining, _skipped = _process_pending_cleanup(
            s, actor.id, only_keys=set(unshared_keys)
        )
        s.commit()
        if remaining:
            raise HTTPException(
                503,
                f"Records deleted, but {remaining} object deletion(s) could not be confirmed. Retry cleanup.",
            )
        return {"deleted": len(ids), "cleanup": "confirmed"}
