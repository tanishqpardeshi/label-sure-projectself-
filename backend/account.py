"""Provisioned local accounts, private sessions and user preferences."""

from __future__ import annotations

import secrets
import time
from collections import deque
from datetime import UTC, datetime, timedelta
from threading import Lock
from typing import Annotated, Literal

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from . import core
from .core import LoginSession, Record, User, audit, current, db, digest, now

router = APIRouter(prefix="/api", tags=["Accounts"])
SessionDB = Annotated[Session, Depends(db)]
Principal = Annotated[User, Depends(current)]
hasher = PasswordHasher()
_dummy = hasher.hash(secrets.token_urlsafe(32))
_lifetime = 12 * 3600


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=254)
    password: SecretStr = Field(max_length=1024)


class Demo(BaseModel):
    msme: bool | None = None
    model_config = ConfigDict(extra="forbid")
    role: Literal["manufacturer", "consumer", "inspector", "maintainer"]


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    assignment: bool | None = None
    review: bool | None = None
    batch: bool | None = None
    rules: bool | None = None


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=1, max_length=70)
    prefs: Preferences | None = None


class Account(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    name: str
    role: str
    prefs: Preferences


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    rating: int = Field(strict=True, ge=1, le=5)
    comment: str = Field(default="", max_length=500)


class Notice(BaseModel):
    id: str
    message: str
    created_at: str
    read: bool
    analysis_id: str | None


# Per-process protection for the local app. A shared gateway must rate-limit
# across replicas. Never treat a client-supplied Forwarded header as identity.
_attempts: deque[tuple[str, float]] = deque(maxlen=4096)
_lock = Lock()


def _admit(host: str):
    with _lock:
        timestamp = time.monotonic()
        while _attempts and _attempts[0][1] <= timestamp - 60:
            _attempts.popleft()
        if sum(address == host for address, _ in _attempts) >= 12:
            raise HTTPException(
                429,
                "Too many attempts. Retry in one minute.",
                headers={"Retry-After": "60"},
            )
        attempt = host, timestamp
        _attempts.append(attempt)
        return attempt


def issue_session(
    s: Session, user: User, request: Request, response: Response
) -> Account:
    """Rotate the current browser session after an authenticated sign-in."""
    if not user.active or user.role not in core.ROLES:
        raise HTTPException(401, "Unable to sign in.")
    token = secrets.token_urlsafe(32)
    old = digest(request.cookies.get("ls_session", ""))
    s.execute(
        delete(LoginSession).where(
            or_(LoginSession.id == old, LoginSession.expires_at <= now())
        )
    )
    expiry = datetime.now(UTC) + timedelta(seconds=_lifetime)
    s.add(
        LoginSession(
            id=digest(token),
            user_id=user.id,
            expires_at=expiry.isoformat(timespec="microseconds"),
        )
    )
    audit(s, user.id, "session.login", user.id)
    s.commit()
    response.set_cookie(
        "ls_session",
        token,
        max_age=_lifetime,
        httponly=True,
        secure=core.SECURE,
        samesite="lax",
        path="/",
    )
    return Account.model_validate(user)


@router.get("/demo")
def demo_available():
    from .identity import enabled

    return {"enabled": core.DEMO, "oidc": enabled()}


@router.post("/demo")
def demonstration(
    payload: Demo, request: Request, response: Response, s: SessionDB
) -> Account:
    if not core.DEMO:
        raise HTTPException(404, "Demo sign-in is disabled.")
    # Never select an arbitrary user by role. Only the bootstrapped accounts
    # without credentials may be entered via this explicitly local shortcut.
    user = s.scalar(
        select(User).filter_by(
            role=payload.role,
            email=payload.role + "@demo.invalid",
            active=True,
            password_hash=None,
            external_id=None,
        )
    )
    if not user:
        raise HTTPException(403, "This demonstration identity is unavailable.")
    if payload.role == "manufacturer" and payload.msme is not None:
        from .india import Preferences as Guidance
        from .india import change

        change(
            s, user, Guidance(perspective="MSME" if payload.msme else "Manufacturer")
        )
    return issue_session(s, user, request, response)


@router.post("/login")
def login(
    payload: Credentials, request: Request, response: Response, s: SessionDB
) -> Account:
    attempt = _admit(request.client.host if request.client else "local")
    user = s.scalar(select(User).filter_by(email=payload.email.strip().lower()))
    encoded = (
        user.password_hash if user and user.active and user.password_hash else _dummy
    )
    password = payload.password.get_secret_value()
    try:
        valid = hasher.verify(encoded, password)
    except (InvalidHashError, VerificationError):
        valid = False
    if not valid or not user or not user.active or not user.password_hash:
        raise HTTPException(401, "Invalid email or password.")
    with _lock:
        if attempt in _attempts:
            _attempts.remove(attempt)
    if hasher.check_needs_rehash(encoded):
        user.password_hash = hasher.hash(password)
    return issue_session(s, user, request, response)


@router.post("/logout")
def logout(request: Request, response: Response, s: SessionDB):
    key = digest(request.cookies.get("ls_session", ""))
    session = s.get(LoginSession, key)
    if session:
        audit(s, session.user_id, "session.logout", session.user_id)
        s.delete(session)
        s.commit()
    response.delete_cookie(
        "ls_session", httponly=True, secure=core.SECURE, samesite="lax", path="/"
    )
    return {"ok": True}


@router.get("/me")
def me(user: Principal) -> Account:
    return Account.model_validate(user)


@router.patch("/me")
def settings(payload: Profile, s: SessionDB, user: Principal) -> Account:
    if payload.name is not None:
        user.name = payload.name
    if payload.prefs is not None:
        user.prefs = {**user.prefs, **payload.prefs.model_dump(exclude_none=True)}
    audit(s, user.id, "account.preferences", user.id)
    s.commit()
    return Account.model_validate(user)


def _notice(row: Record) -> Notice:
    return Notice(
        id=row.id,
        message=row.data["message"],
        created_at=row.created_at,
        read=row.data["read"],
        analysis_id=row.analysis_id,
    )


@router.get("/notifications")
def notices(s: SessionDB, user: Principal) -> list[Notice]:
    rows = s.scalars(
        select(Record)
        .filter_by(owner_id=user.id, kind="notification")
        .order_by(Record.created_at.desc())
    )
    return [_notice(row) for row in rows]


@router.post("/notifications/{notice_id}/read")
def read_notice(notice_id: str, s: SessionDB, user: Principal) -> Notice:
    row = s.scalar(
        select(Record).filter_by(id=notice_id, owner_id=user.id, kind="notification")
    )
    if not row:
        raise HTTPException(404, "Notification unavailable.")
    row.data = {**row.data, "read": True}
    s.commit()
    return _notice(row)


@router.post("/feedback")
def feedback(payload: Feedback, s: SessionDB, user: Principal):
    s.add(Record(owner_id=user.id, kind="feedback", data=payload.model_dump()))
    s.commit()
    return {"ok": True}
