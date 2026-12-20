"""Offline administrator checks use an isolated database and local object directory."""

import sqlite3
import sys
from pathlib import Path

import pytest
from argon2 import PasswordHasher
from sqlalchemy import select
from sqlalchemy.orm import Session


@pytest.fixture
def offline(tmp_path, monkeypatch):
    from backend import admin, core, storage

    live = tmp_path / "live"
    live.mkdir()
    engine = core.connect(f"sqlite:///{live}/labelsure.sqlite")
    monkeypatch.setattr(core, "database", engine)
    monkeypatch.setattr(storage, "ROOT", live)
    monkeypatch.setattr(storage, "REMOTE", None)
    monkeypatch.setattr(core, "DEMO", False)

    def run(*args):
        import os

        mask = os.umask(0o077)
        try:
            monkeypatch.setattr(sys, "argv", ["admin", *map(str, args)])
            admin.main()
        finally:
            os.umask(mask)

    run("init")
    yield run
    engine.dispose()


def test_backup_restore_and_retention(offline, tmp_path):
    from backend import core, storage
    from backend.models import Analysis, LoginSession, User

    front = (Path(__file__).resolve().parents[1] / "samples" / "front.png").read_bytes()
    with Session(core.database) as s:
        user = User(name="Local", role="manufacturer", email="local@example.invalid")
        s.add(user)
        s.flush()
        s.add(LoginSession(user_id=user.id, expires_at="2099-01-01"))
        a = core.new_analysis(s, user, "Test pack", {})
        img = core.attach(s, a, front, "front.png", "front")
        key, aid = img.storage_key, a.id
        a.updated_at = "2001-10-10"
        s.commit()

    saved, copied = tmp_path / "saved", tmp_path / "copy"
    offline("backup", saved)
    offline("restore", saved, copied)
    with sqlite3.connect(copied / "labelsure.sqlite") as db:
        assert db.execute("SELECT id FROM analyses").fetchall() == [(aid,)]
        assert db.execute("SELECT count(*) FROM sessions").fetchone() == (0,)
    assert (copied / "objects" / key).read_bytes() == front
    assert (copied / "objects" / (key + ".png")).read_bytes() == storage.read(
        key + ".png"
    )
    with pytest.raises(SystemExit, match="new destination"):
        offline("restore", saved, copied)
    (saved / "objects" / key).write_bytes(b"changed")
    with pytest.raises(SystemExit, match="checksum"):
        offline("restore", saved, tmp_path / "bad")
    assert not (tmp_path / "bad").exists()

    offline("purge", "--days", 90)
    assert storage.read(key) == front
    offline("purge", "--days", 90, "--apply")
    assert not list(storage.keys())
    with Session(core.database) as s:
        assert not s.get(Analysis, aid)


def test_local_recovery_and_disable(offline, monkeypatch):
    from backend import admin, core
    from backend.models import LoginSession, User

    email = "user@example.invalid"
    monkeypatch.setattr(admin, "getpass", lambda _: "local fixture value")
    offline("create", email, "inspector", "Local reviewer")
    with Session(core.database) as s:
        user = s.scalar(select(User).filter_by(email=email))
        assert PasswordHasher().verify(user.password_hash, "local fixture value")
        s.add(LoginSession(user_id=user.id, expires_at="2099-01-01"))
        s.commit()
    monkeypatch.setattr(admin, "getpass", lambda _: "replacement fixture")
    offline("reset", email)
    with Session(core.database) as s:
        user = s.scalar(select(User).filter_by(email=email))
        assert PasswordHasher().verify(user.password_hash, "replacement fixture")
        assert not s.scalar(select(LoginSession))
    offline("disable", email)
    with Session(core.database) as s:
        assert not s.scalar(select(User).filter_by(email=email)).active


def test_oidc_subject_has_no_password(offline, monkeypatch):
    from backend import core
    from backend.models import User

    monkeypatch.setenv("OIDC_ISSUER", "https://identity.example.invalid")
    email = "managed@example.invalid"
    offline("create", email, "maintainer", "Rule reviewer", "--subject", "subject1")
    with Session(core.database) as s:
        user = s.scalar(select(User).filter_by(email=email))
        assert user.external_id == "https://identity.example.invalid#subject1"
        assert user.password_hash is None
    with pytest.raises(SystemExit, match="local identities"):
        offline("reset", email)
