"""FastAPI admin parity tests for /api/users, /api/audit, and /api/privacy."""

from __future__ import annotations

import secrets
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import core, storage
from backend.models import Analysis, AuditEvent, ImageAsset, LoginSession, Record


def _pw() -> str:
    return secrets.token_urlsafe(18)


def test_admin_routes_require_maintainer(client, login):
    for method, url, payload in (
        ("GET", "/api/users", None),
        ("POST", "/api/users", {"name": "X", "email": "x@example.invalid", "role": "consumer", "password": _pw()}),
        ("PATCH", "/api/users/nope", {"active": False}),
        ("GET", "/api/audit", None),
        ("GET", "/api/privacy", None),
        ("PUT", "/api/privacy", {"days": 30}),
        ("POST", "/api/privacy/cleanup", {}),
        ("DELETE", "/api/privacy/nope", {"confirm": "nope", "count": 1}),
    ):
        resp = client.request(method, url, json=payload)
        assert resp.status_code == 401, (method, url, resp.status_code)

    for role in ("manufacturer", "inspector", "consumer"):
        login(role)
        assert client.get("/api/users").status_code == 403
        assert client.get("/api/audit").status_code == 403
        assert client.get("/api/privacy").status_code == 403
        assert client.put("/api/privacy", json={"days": 30}).status_code == 403


def test_users_provision_update_protection_and_session_revocation(client, login):
    admin = login("maintainer")
    pw = _pw()

    # Reject demo emails, short passwords, invalid emails, extra fields.
    assert client.post("/api/users", json={"name": "Bad", "email": "x@demo.invalid", "role": "consumer", "password": pw}).status_code == 422
    assert client.post("/api/users", json={"name": "Bad", "email": "not-an-email", "role": "consumer", "password": pw}).status_code == 422
    assert client.post("/api/users", json={"name": "Bad", "email": "ok@test.invalid", "role": "consumer", "password": "short"}).status_code == 422
    assert client.post("/api/users", json={"name": "Bad", "email": "ok@test.invalid", "role": "consumer", "password": pw, "extra": 1}).status_code == 422

    created = client.post("/api/users", json={"name": "Ops User", "email": "  OPS@test.invalid ", "role": "manufacturer", "password": pw})
    assert created.status_code == 201, created.text
    user = created.json()
    assert user["email"] == "ops@test.invalid"
    assert user["role"] == "manufacturer"
    assert user["active"] is True
    assert "password_hash" not in user
    assert "external_id" not in user

    # Duplicate email conflict.
    assert client.post("/api/users", json={"name": "Dup", "email": "ops@test.invalid", "role": "consumer", "password": pw}).status_code == 409

    # Self and demo accounts are protected.
    assert client.patch(f"/api/users/{admin['id']}", json={"active": False}).status_code == 409
    users_resp = client.get("/api/users?offset=0&limit=50")
    assert users_resp.status_code == 200
    assert int(users_resp.headers["X-Total-Count"]) >= 5
    users = users_resp.json()
    demo_maker = next(u for u in users if u["email"] == "manufacturer@demo.invalid")
    assert client.patch(f"/api/users/{demo_maker['id']}", json={"role": "inspector"}).status_code == 409
    assert client.patch("/api/users/missing-id", json={"active": False}).status_code == 404
    assert all("password_hash" not in u for u in users)

    # Seed an active session and an op_token for the new user, then change role + suspend.
    with Session(core.database) as s:
        s.add(LoginSession(id="sess-test-1", user_id=user["id"], expires_at="2099-01-01T00:00:00+00:00"))
        s.add(Record(owner_id=user["id"], kind="op_token", data={"name": "partner-key"}))
        s.commit()

    patched = client.patch(f"/api/users/{user['id']}", json={"role": "inspector", "active": False})
    assert patched.status_code == 200, patched.text
    assert patched.json()["role"] == "inspector"
    assert patched.json()["active"] is False

    with Session(core.database) as s:
        assert s.get(LoginSession, "sess-test-1") is None
        tok = s.scalar(select(Record).filter_by(owner_id=user["id"], kind="op_token"))
        assert tok is not None and tok.data.get("revoked")

    # Reactivate and verify audit trail records provision, role change, suspend, reactivate.
    assert client.patch(f"/api/users/{user['id']}", json={"active": True}).status_code == 200
    audit_resp = client.get("/api/audit?q=user.&limit=50")
    assert audit_resp.status_code == 200
    assert int(audit_resp.headers["X-Total-Count"]) >= 4
    actions = {e["action"] for e in audit_resp.json()}
    assert {
        "user.provision.manufacturer",
        "user.role.manufacturer.inspector",
        "user.suspend",
        "user.reactivate",
    }.issubset(actions)


def test_audit_search_pagination_and_ordering(client, login):
    login("maintainer")
    with Session(core.database) as s:
        for i in range(5):
            s.add(AuditEvent(action=f"custom.event.{i}", target_id=f"tgt-{i}", outcome="success"))
        s.commit()

    page1 = client.get("/api/audit?q=custom.event&offset=0&limit=2")
    page2 = client.get("/api/audit?q=custom.event&offset=2&limit=2")
    assert page1.status_code == 200 and page2.status_code == 200
    assert int(page1.headers["X-Total-Count"]) == 5
    assert len(page1.json()) == 2 and len(page2.json()) == 2
    assert {e["target_id"] for e in page1.json()}.isdisjoint({e["target_id"] for e in page2.json()})
    assert page1.json()[0]["created_at"] >= page1.json()[1]["created_at"]


def test_privacy_retention_shared_image_preservation_and_cleanup_retry(client, login, process, monkeypatch):
    login("manufacturer")
    sample = client.post("/api/sample").json()
    process()
    sample_id = sample["id"]

    # Create a second analysis referencing the exact same storage_key to verify shared-byte preservation.
    with Session(core.database) as s:
        orig_img = s.scalar(select(ImageAsset).filter_by(analysis_id=sample_id))
        assert orig_img is not None
        shared_key = orig_img.storage_key
        other_owner = orig_img.analysis_id
        assert other_owner == sample_id
        dup = Analysis(owner_id=sample["owner_id"], kind="standard", name="Shared bytes", context={"category": "Food"})
        s.add(dup)
        s.flush()
        dup_id = dup.id
        s.add(
            ImageAsset(
                analysis_id=dup_id,
                filename="copy.png",
                panel="Front",
                size_bytes=orig_img.size_bytes,
                media_type=orig_img.media_type,
                info=orig_img.info,
                storage_key=shared_key,
            )
        )
        # Add a child revision under sample_id so family count == 2.
        rev = Analysis(
            owner_id=sample["owner_id"],
            kind="revision",
            parent_id=sample_id,
            name="Revision",
            context={"category": "Food"},
            status="completed",
        )
        s.add(rev)
        s.flush()
        rev_id = rev.id
        # Add a queued analysis that must refuse deletion (409).
        running = Analysis(
            owner_id=sample["owner_id"],
            kind="standard",
            name="Queued",
            context={"category": "Food"},
            status="queued",
        )
        s.add(running)
        s.flush()
        running_id = running.id
        s.commit()

    login("maintainer")
    # Invalid retention values rejected.
    assert client.put("/api/privacy", json={"days": 0}).status_code == 422
    assert client.put("/api/privacy", json={"days": 3651}).status_code == 422
    assert client.put("/api/privacy", json={"days": "30"}).status_code == 422
    assert client.put("/api/privacy", json={"days": 30}).json() == {"days": 30}

    inv = client.get("/api/privacy").json()
    assert inv["days"] == 30
    assert inv["pending"] == 0
    by_id = {r["id"]: r for r in inv["records"]}
    assert rev_id not in by_id
    assert by_id[sample_id]["count"] == 2
    assert by_id[dup_id]["count"] == 1
    assert by_id[sample_id]["expired"] is False

    # Cannot delete a revision directly, mismatch confirm/count, or running scan.
    assert client.request("DELETE", f"/api/privacy/{rev_id}", json={"confirm": rev_id, "count": 1}).status_code == 404
    assert client.request("DELETE", f"/api/privacy/{sample_id}", json={"confirm": sample_id, "count": 1}).status_code == 409
    assert client.request("DELETE", f"/api/privacy/{sample_id}", json={"confirm": "wrong", "count": 2}).status_code == 409
    assert client.request("DELETE", f"/api/privacy/{running_id}", json={"confirm": running_id, "count": 1}).status_code == 409

    # Deleting sample_id (with shared key still used by dup_id) MUST preserve object bytes.
    deleted = client.request("DELETE", f"/api/privacy/{sample_id}", json={"confirm": sample_id, "count": 2})
    assert deleted.status_code == 200, deleted.text
    assert deleted.json() == {"deleted": 2, "cleanup": "confirmed"}
    assert (Path(storage.ROOT) / "objects" / (shared_key + ".png")).exists()

    # Audit events for deleted records remain intact.
    audit_actions = [e["target_id"] for e in client.get("/api/audit?q=record.delete").json()]
    assert sample_id in audit_actions and rev_id in audit_actions

    # Simulate transient storage failure on deleting dup_id (last reference).
    real_remove = storage.remove
    monkeypatch.setattr(storage, "remove", lambda _key: (_ for _ in ()).throw(OSError("disk offline")))
    failed = client.request("DELETE", f"/api/privacy/{dup_id}", json={"confirm": dup_id, "count": 1})
    assert failed.status_code == 503
    assert client.get("/api/privacy").json()["pending"] == 1
    assert client.post("/api/privacy/cleanup").status_code == 503

    # Restore storage and retry cleanup -> confirmed, pending 0, bytes gone.
    monkeypatch.setattr(storage, "remove", real_remove)
    ok = client.post("/api/privacy/cleanup")
    assert ok.status_code == 200
    assert ok.json() == {"cleanup": "confirmed", "pending": 0}
    assert client.get("/api/privacy").json()["pending"] == 0
    assert not (Path(storage.ROOT) / "objects" / (shared_key + ".png")).exists()


def test_cleanup_retry_skips_reused_storage_key_and_preserves_bytes(client, login, process, monkeypatch):
    maker = login("manufacturer")
    sample = client.post("/api/sample").json()
    process()
    sample_id = sample["id"]

    with Session(core.database) as s:
        imgs = list(s.scalars(select(ImageAsset).filter_by(analysis_id=sample_id)))
        assert len(imgs) == 2
        img = imgs[0]
        key = img.storage_key
        other_key = imgs[1].storage_key
        img_meta = (img.filename, img.panel, img.size_bytes, img.media_type, img.info)

    login("maintainer")
    real_remove = storage.remove
    monkeypatch.setattr(storage, "remove", lambda _key: (_ for _ in ()).throw(OSError("offline")))
    failed = client.request("DELETE", f"/api/privacy/{sample_id}", json={"confirm": sample_id, "count": 1})
    assert failed.status_code == 503
    assert client.get("/api/privacy").json()["pending"] == 2
    obj_path = Path(storage.ROOT) / "objects" / (key + ".png")
    other_path = Path(storage.ROOT) / "objects" / (other_key + ".png")
    assert obj_path.exists() and other_path.exists()

    # Before retry runs, another analysis reuses `key` (leaving `other_key` unreferenced).
    with Session(core.database) as s:
        reused = Analysis(owner_id=maker["id"], kind="standard", name="Reused key", context={"category": "Food"})
        s.add(reused)
        s.flush()
        s.add(
            ImageAsset(
                analysis_id=reused.id,
                filename=img_meta[0],
                panel=img_meta[1],
                size_bytes=img_meta[2],
                media_type=img_meta[3],
                info=img_meta[4],
                storage_key=key,
            )
        )
        s.commit()

    removed_calls = []

    def tracking_remove(k):
        removed_calls.append(k)
        return real_remove(k)

    monkeypatch.setattr(storage, "remove", tracking_remove)
    resp = client.post("/api/privacy/cleanup")
    assert resp.status_code == 200
    assert resp.json() == {"cleanup": "confirmed", "pending": 0}
    # Reused key MUST never be removed and its bytes stay intact; unreferenced other_key IS removed.
    assert removed_calls == [other_key, other_key + ".png"]
    assert obj_path.exists()
    assert not other_path.exists()
    audit_actions = [e["action"] for e in client.get("/api/audit?q=privacy.cleanup.skipped_referenced").json()]
    assert "privacy.cleanup.skipped_referenced" in audit_actions

    # Repeated cleanup calls are safe and idempotent.
    again = client.post("/api/privacy/cleanup")
    assert again.status_code == 200
    assert again.json() == {"cleanup": "confirmed", "pending": 0}


def test_cleanup_persists_before_removal_for_interruption_recovery_and_concurrent_calls(
    client, login, process, monkeypatch
):
    import threading

    from backend import admin_api

    maker = login("manufacturer")
    sample = client.post("/api/sample").json()
    process()
    sample_id = sample["id"]

    with Session(core.database) as s:
        imgs = list(s.scalars(select(ImageAsset).filter_by(analysis_id=sample_id)))
        assert len(imgs) == 2
        keys = sorted(img.storage_key for img in imgs)

    # Verify pending_cleanup rows are ALREADY durably committed BEFORE _process_pending_cleanup runs
    # (simulating a hard process crash immediately after the deletion transaction commits).
    crash_seen = {"queued_before_remove": False}
    real_process = admin_api._process_pending_cleanup

    def crash_after_commit(s_arg, actor_id, *, only_keys=None):
        with Session(core.database) as check_s:
            found = {
                rec.data.get("storage_key")
                for rec in check_s.scalars(select(Record).filter_by(kind="pending_cleanup"))
            }
            crash_seen["queued_before_remove"] = set(keys).issubset(found)
        raise RuntimeError("simulated worker interruption")

    login("maintainer")
    monkeypatch.setattr(admin_api, "_process_pending_cleanup", crash_after_commit)
    try:
        client.request("DELETE", f"/api/privacy/{sample_id}", json={"confirm": sample_id, "count": 1})
    except RuntimeError:
        pass
    assert crash_seen["queued_before_remove"] is True
    assert client.get("/api/privacy").json()["pending"] == 2

    # Restore cleanup processor and fire two concurrent retry calls against the same queued keys.
    monkeypatch.setattr(admin_api, "_process_pending_cleanup", real_process)
    real_remove = storage.remove
    calls = []
    calls_lock = threading.Lock()

    def tracking_remove(k):
        with calls_lock:
            calls.append(k)
        return real_remove(k)

    monkeypatch.setattr(storage, "remove", tracking_remove)
    results = []

    def run_retry():
        with Session(core.database) as worker_s:
            with admin_api._CLEANUP_LOCK:
                rem, skip = admin_api._process_pending_cleanup(worker_s, maker["id"])
                worker_s.commit()
            results.append((rem, skip))

    t1 = threading.Thread(target=run_retry)
    t2 = threading.Thread(target=run_retry)
    t1.start()
    t2.start()
    t1.join(timeout=10)
    t2.join(timeout=10)
    assert results == [(0, 0), (0, 0)]
    # Serialized lock guarantees each storage pair is removed only once.
    expected_calls = sorted([k for key in keys for k in (key, key + ".png")])
    assert sorted(calls) == expected_calls
    assert client.get("/api/privacy").json()["pending"] == 0
    assert all(not (Path(storage.ROOT) / "objects" / (key + ".png")).exists() for key in keys)


def test_cleanup_attempts_increment_and_unauthorized_attempts_rejected(client, login, monkeypatch):
    login("maintainer")
    bad_key = "a" * 24
    with Session(core.database) as s:
        s.add(
            Record(
                owner_id=client.get("/api/me").json()["id"],
                kind="pending_cleanup",
                unique_key="cleanup:" + bad_key,
                data={"storage_key": bad_key, "attempts": 0},
            )
        )
        s.commit()

    monkeypatch.setattr(storage, "remove", lambda _k: (_ for _ in ()).throw(OSError("transient")))
    assert client.post("/api/privacy/cleanup").status_code == 503
    assert client.post("/api/privacy/cleanup").status_code == 503
    with Session(core.database) as s:
        rec = s.scalar(select(Record).filter_by(kind="pending_cleanup", unique_key="cleanup:" + bad_key))
        assert rec is not None and rec.data["attempts"] == 2 and rec.data.get("last_attempt_at")

    # Unauthorized roles must be blocked from cleanup retry and deletion.
    for role in ("manufacturer", "inspector", "consumer"):
        login(role)
        assert client.post("/api/privacy/cleanup").status_code == 403
        assert client.request("DELETE", "/api/privacy/any-id", json={"confirm": "any-id", "count": 1}).status_code == 403

