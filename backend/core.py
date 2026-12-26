"""Core transaction boundaries shared by browser, operator and partner workflows."""

import hashlib
import os
from datetime import date
from pathlib import Path

from fastapi import Depends, HTTPException, Request
from sqlalchemy import create_engine, event, func, or_, select, update
from sqlalchemy.orm import Session

from . import config, engine, storage
from .models import (
    Analysis,
    AuditEvent,
    ImageAsset,
    LoginSession,
    Record,
    RuleDefinition,
    RuleSetVersion,
    User,
    now,
    uid,
)

_SETTINGS = config.load_settings()
DEMO = _SETTINGS.demo_enabled
SECURE = _SETTINGS.cookie_secure
ROLES = ("manufacturer", "inspector", "maintainer", "consumer")
NAMES = ("Aarav Mehta", "Mira Rao", "Dev Shah", "Asha Nair")
MAX_IMAGES = _SETTINGS.max_images


def connect(url):
    is_sqlite = url.startswith("sqlite")
    conn = create_engine(
        url,
        pool_pre_ping=True,
        connect_args={"check_same_thread": False, "timeout": 30} if is_sqlite else {},
    )
    if is_sqlite:

        @event.listens_for(conn, "connect")
        def configure(c, _):
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA journal_mode=WAL")

    return conn


if _SETTINGS.is_production and not _SETTINGS.uses_postgres:
    raise RuntimeError(
        "DATABASE_URL must point to PostgreSQL when APP_ENV=production."
    )

database = connect(
    os.getenv("DATABASE_URL", "").strip()
    or f"sqlite:///{storage.ROOT}/labelsure.sqlite"
)


def bootstrap():
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config("alembic.ini"), "head")
    with Session(database) as s:
        if not s.scalar(select(RuleSetVersion)):
            pack = engine.demo_pack()
            assert engine.validate(pack)["valid"]
            s.add(
                RuleSetVersion(
                    version=1,
                    pack=pack,
                    state="published",
                    reviewer="Synthetic fixture suite",
                    published_at=now(),
                )
            )
            s.flush()
            definitions(s, pack)
        if DEMO:
            for role, name in zip(ROLES, NAMES, strict=True):
                email = role + "@demo.invalid"
                if not s.scalar(select(User).filter_by(email=email)):
                    s.add(User(role=role, email=email, name=name))
        s.commit()
        from .compliance_api import seed_regulatory_registry

        seed_regulatory_registry(s)


def definitions(s, pack):
    for rule in pack["rules"]:
        s.add(RuleDefinition(version=pack["version"], code=rule["id"], data=rule))


def db():
    with Session(database, expire_on_commit=False) as s:
        yield s


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def current(request: Request, s: Session = Depends(db)):
    row = s.get(LoginSession, digest(request.cookies.get("ls_session", "")))
    u = s.get(User, row.user_id) if row and row.expires_at > now() else None
    if not u or not u.active:
        raise HTTPException(401, "Sign in to continue.")
    return u


def allow(user, *roles):
    if user.role not in roles:
        raise HTTPException(403, "This operation is unavailable for your account.")


def scoped(user):
    return (
        or_(Analysis.owner_id == user.id, Analysis.assigned_id == user.id)
        if user.role == "inspector"
        else Analysis.owner_id == user.id
    )


def accessible(s, user, aid, standard=False, lock=False):
    q = select(Analysis).where(Analysis.id == aid, scoped(user))
    if standard:
        q = q.where(Analysis.kind != "complaint")
    if lock:
        # SQLite takes a write lock before reading mutable state.
        if s.bind.dialect.name == "sqlite":
            s.execute(
                update(Analysis)
                .where(Analysis.id == aid, scoped(user))
                .values(updated_at=Analysis.updated_at)
            )
        q = q.with_for_update()
    a = s.scalar(q)
    if not a or user.role == "maintainer":
        raise HTTPException(404, "Record unavailable.")
    return a


def audit(s, user_id, action, target_id):
    s.add(AuditEvent(actor_id=user_id, action=action, target_id=target_id))


def notify(s, user_id, topic, message, key, analysis_id=None):
    user = s.get(User, user_id)
    token = f"alert-{user_id}-{key}"
    if not user or not user.active or not user.prefs.get(topic, True):
        return
    from sqlalchemy.dialects.postgresql import insert as pg_insert
    from sqlalchemy.dialects.sqlite import insert as sqlite_insert

    insert = sqlite_insert if s.bind.dialect.name == "sqlite" else pg_insert
    s.execute(
        insert(Record)
        .values(
            owner_id=user_id,
            kind="notification",
            unique_key=token,
            analysis_id=analysis_id,
            data=dict(message=message, topic=topic, read=False),
        )
        .on_conflict_do_nothing(index_elements=["unique_key"])
    )


def new_analysis(s, user, name, context, kind="standard"):
    defaults = dict(
        category="Unknown", origin="unknown", jurisdiction="IN", exception="", region=""
    )
    defaults.update(context)
    defaults["date"] = defaults.get("date") or date.today().isoformat()
    a = Analysis(
        owner_id=user.id,
        name=name.strip() or "Untitled package",
        context=defaults,
        kind=kind,
    )
    s.add(a)
    s.flush()
    return a


def assets(s, a):
    return list(
        s.scalars(
            select(ImageAsset)
            .filter_by(analysis_id=a.id)
            .order_by(ImageAsset.created_at)
        )
    )


def image_data(image):
    return dict(
        id=image.id,
        panel=image.panel,
        filename=image.filename,
        status=image.status,
        metadata=image.info,
    )


def attach(s, a, data, filename, panel, rotation=0, crop=None):
    from . import vision

    if a.status != "draft":
        raise HTTPException(409, "Create a rescan to change submitted photos.")
    if len(assets(s, a)) >= MAX_IMAGES:
        raise HTTPException(422, f"Use up to {MAX_IMAGES} images per product.")
    filename = Path((filename or "").replace(chr(92), "/")).name
    if not filename or len(filename) > 240 or len(panel) > 64:
        raise HTTPException(422, "Use a shorter filename and panel label.")
    try:
        png, metadata = vision.prepare(data, filename, rotation, crop)
    except (ValueError, TypeError, OverflowError) as exc:
        raise HTTPException(
            422, str(exc) if isinstance(exc, ValueError) else "Invalid image or crop."
        ) from exc
    key = uid()
    storage.put(key, data)
    storage.put(key + ".png", png)
    img = ImageAsset(
        analysis_id=a.id,
        panel=panel or "Other",
        filename=filename,
        size_bytes=len(data),
        media_type="image/png" if data.startswith(b"\x89PNG") else "image/jpeg",
        info=metadata,
        storage_key=key,
    )
    s.add(img)
    a.updated_at = now()
    s.flush()
    return img


def active(s):
    return s.scalar(select(RuleSetVersion).filter_by(state="published"))


def submit(s, a):
    if a.status != "draft":
        return
    if not s.scalar(
        select(func.count()).select_from(ImageAsset).filter_by(analysis_id=a.id)
    ):
        raise HTTPException(422, "Add at least one readable image before submitting.")
    pack = active(s)
    if not pack:
        a.status = "failed"
        a.stage = "Rules unavailable"
        a.error = "No active rule pack. Retry after a maintainer publishes one."
    else:
        from .india import pin

        pin(s, a)
        a.version = pack.version
        a.status = "queued"
        a.stage = "Waiting for OCR"
        a.error = ""
    s.flush()


def retry(s, a):
    if a.status != "failed":
        raise HTTPException(409, "Only failed analyses can be retried.")
    a.attempts = 0
    if a.version is None:
        a.status = "draft"
        submit(s, a)
    else:
        a.status = "queued"
        a.stage = "Waiting for OCR"
        a.error = ""
    s.flush()
