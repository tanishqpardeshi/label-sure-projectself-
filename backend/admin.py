"""Offline administration. Run only from an authorised operator shell."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from getpass import getpass
from pathlib import Path
from tempfile import TemporaryDirectory

from argon2 import PasswordHasher
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import core, storage
from .models import Analysis, ImageAsset, LoginSession, Record, User, now


def account(args):
    email = args.email.strip().lower()
    if len(email) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+", email):
        raise SystemExit("Supply a valid account email.")
    with Session(core.database) as session:
        user = session.scalar(select(User).filter_by(email=email))
        if args.command == "create":
            if (
                user
                or not 1 <= len(args.name.strip()) <= 70
                or email.endswith("@demo.invalid")
            ):
                raise SystemExit(
                    "Use an unused, non-demo email and a display name of 1–70 characters."
                )
            user = User(name=args.name.strip(), role=args.role, email=email)
            session.add(user)
            session.flush()
        if not user:
            raise SystemExit("No such account.")
        if args.command == "disable":
            user.active = False
        elif args.command == "create" and args.subject is not None:
            issuer = os.getenv("OIDC_ISSUER", "")
            if not issuer.startswith("https://") or not 1 <= len(args.subject) <= 255:
                raise SystemExit("Set an HTTPS issuer and a valid provider subject.")
            subject = issuer + "#" + args.subject
            if session.scalar(select(User).filter_by(external_id=subject)):
                raise SystemExit("Provider subject already provisioned.")
            user.external_id = subject
        else:
            if user.external_id or email.endswith("@demo.invalid"):
                raise SystemExit("Reset only provisioned local identities.")
            password = getpass("New password (12–1024 characters): ")
            if (
                not 12 <= len(password) <= 1024
                or getpass("Confirm password: ") != password
            ):
                raise SystemExit("Length or confirmation mismatch. No changes saved.")
            user.password_hash = PasswordHasher().hash(password)
        session.execute(delete(LoginSession).where(LoginSession.user_id == user.id))
        for token in session.scalars(
            select(Record).filter_by(owner_id=user.id, kind="op_token")
        ):
            token.data = {**token.data, "revoked": now()}
        core.audit(session, None, "operator." + args.command, user.id)
        session.commit()


def _object_paths(database: sqlite3.Connection):
    database.execute("PRAGMA trusted_schema=OFF")
    if (
        database.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
        or database.execute("PRAGMA foreign_key_check").fetchone()
    ):
        raise SystemExit("Database integrity check failed.")
    paths = set()
    for (key,) in database.execute("SELECT DISTINCT storage_key FROM image_assets"):
        if not re.fullmatch(r"[a-f0-9]{24}", key):
            raise SystemExit("Invalid storage key.")
        paths.update(("objects/" + key, "objects/" + key + ".png"))
    return sorted(paths)


def _hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _copy_local(source: Path, target: Path, *, restoring: bool):
    """Snapshot SQLite and its referenced objects. Reject overwrites and partial restores."""
    target = target.absolute()
    if target.exists() or target.is_symlink():
        raise SystemExit("Choose a new destination directory.")
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db_name = "labelsure.sqlite"
    db_path = source / db_name
    if not db_path.is_file():
        raise SystemExit("Source database is missing.")
    with TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp)
        (stage / "objects").mkdir(mode=0o700)
        dest = stage / db_name
        if restoring:
            hashes = json.loads((source / "manifest.json").read_text())
            if _hash(db_path) != hashes.get(db_name):
                raise SystemExit("Database checksum mismatch.")
            shutil.copyfile(db_path, dest)
        with closing(sqlite3.connect(dest)) as db:
            if not restoring:
                with closing(sqlite3.connect(db_path)) as live:
                    live.backup(db)
            paths = _object_paths(db)
            if restoring:
                # A restored copy should never resurrect active cookies or partner grants.
                db.execute("DELETE FROM sessions")
                db.execute("DELETE FROM records WHERE kind='op_token'")
                db.commit()
            db.execute("PRAGMA journal_mode=DELETE")
        for name in paths:
            if (source / name).is_symlink():
                raise SystemExit("Unexpected symbolic link in object store.")
            shutil.copyfile(source / name, stage / name)
            if restoring and _hash(stage / name) != hashes.get(name):
                raise SystemExit("Object checksum mismatch.")
        if not restoring:
            hashes = {name: _hash(stage / name) for name in [db_name, *paths]}
            (stage / "manifest.json").write_text(json.dumps(hashes, indent=2))
        stage.rename(target)
    print(f"Verified database and {len(paths)} objects.")


def _retire(args):
    """Offline delete with dry-run by default and protection for linked revisions."""
    with Session(core.database) as s:
        if args.command == "delete":
            if not s.get(Analysis, args.analysis_id):
                raise SystemExit("Analysis unavailable.")
            query = select(Analysis.id).filter_by(id=args.analysis_id)
        else:
            if not 1 <= args.days <= 36500:
                raise SystemExit("Choose a positive retention window up to 36500 days.")
            cutoff = (datetime.now(UTC) - timedelta(days=args.days)).isoformat()
            query = select(Analysis.id).where(Analysis.updated_at < cutoff)
        ids = set(s.scalars(query))
        protected = set(
            s.scalars(
                select(Analysis.id).where(Analysis.status.in_(["processing", "queued"]))
            )
        )
        parents = dict(s.execute(select(Analysis.id, Analysis.parent_id)).all())
        protected.update(set(parents) - ids)
        # Retain an ancestor while a surviving analysis refers to it.
        for child in list(protected):
            while (parent := parents.get(child)) and parent not in protected:
                protected.add(parent)
                child = parent
        selected = ids - protected
        print(
            f"{len(selected)} eligible. {len(ids - selected)} retained for in-flight work or linked history."
        )
        if not args.apply or not selected:
            return
        keys = set(
            s.scalars(
                select(ImageAsset.storage_key).where(
                    ImageAsset.analysis_id.in_(selected)
                )
            )
        )
        for batch in s.scalars(select(Record).filter_by(kind="op_batch")):
            rows = batch.data.get("rows", [])
            remaining = [row for row in rows if row.get("id") not in selected]
            if len(remaining) < len(rows):
                if remaining:
                    batch.data = {**batch.data, "rows": remaining}
                else:
                    s.delete(batch)
        for aid in selected:
            core.audit(s, None, "operator.erase", aid)
        s.execute(delete(Analysis).where(Analysis.id.in_(selected)))
        keys.difference_update(s.scalars(select(ImageAsset.storage_key)))
        s.commit()
        for key in keys:
            storage.remove(key)
            storage.remove(key + ".png")


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    commands = p.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    for cmd in ("create", "reset", "disable"):
        sub = commands.add_parser(cmd)
        sub.add_argument("email")
        if cmd == "create":
            sub.add_argument("role", choices=core.ROLES)
            sub.add_argument("name")
            sub.add_argument("--subject", help="Provider subject for OIDC-only access")
    commands.add_parser("backup").add_argument("target", type=Path)
    restore = commands.add_parser("restore")
    restore.add_argument("source", type=Path)
    restore.add_argument("target", type=Path)
    for cmd in ("delete", "purge"):
        sub = commands.add_parser(cmd)
        if cmd == "purge":
            sub.add_argument("--days", required=True, type=int)
        else:
            sub.add_argument("analysis_id")
        sub.add_argument("--apply", action="store_true")
    args = p.parse_args()
    if args.command == "init":
        core.bootstrap()
    elif args.command in ("create", "reset", "disable"):
        account(args)
    elif args.command == "backup":
        url = core.database.url
        if (
            storage.REMOTE
            or url.get_backend_name() != "sqlite"
            or Path(url.database).resolve() != storage.ROOT / "labelsure.sqlite"
        ):
            raise SystemExit(
                "Only the default local SQLite and filesystem store supports this backup command."
            )
        _copy_local(storage.ROOT, args.target, restoring=False)
    elif args.command == "restore":
        _copy_local(args.source, args.target, restoring=True)
    else:
        _retire(args)


if __name__ == "__main__":
    main()
