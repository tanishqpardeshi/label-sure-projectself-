"""Operations contract checks against the regular application and local worker."""

import csv
import io
import json
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend import core, operations
from backend.models import Analysis, Record

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def test_parse():
    paths = ["a/front.png", "b/front.png"]
    csv_data = (
        b"product_key,images\na,a/front.png\nb,b/front.png\nmissing,missing.png\n"
    )
    rows = operations.parse_manifest(csv_data, paths)
    assert [r["indices"] for r in rows] == [[0], [1], []]
    assert "Missing" in rows[-1]["error"]
    with pytest.raises(HTTPException):
        operations.parse_manifest(csv_data, ["../front.png"])
    with pytest.raises(HTTPException):
        operations.parse_manifest(b"foo,bar", paths)
    assert operations.parse_manifest(csv_data, paths * 2)[0]["error"].startswith(
        "Ambiguous"
    )
    assert operations.parse_manifest(
        b"product_key,images\na,a.png\na,b.png", ["a.png", "b.png"]
    )[0]["error"].startswith("Duplicate")
    assert operations._csv_safe("  =1+1").startswith("'")


def _batch(client):
    manifest = b"product_key,name,images\na,Chips,a/p.png|a/back.png\nb,Other,b/p.png\nc,=1+1,d.png\nd,Damaged,bad.png"
    inputs = [
        ("a/p.png", "front"),
        ("a/back.png", "back"),
        ("b/p.png", "zero"),
        ("bad.png", None),
    ]
    files = [("manifest", ("items.csv", manifest, "text/csv"))]
    paths = []
    for path, sample in inputs:
        content = (SAMPLES / f"{sample}.png").read_bytes() if sample else b"invalid"
        files.append(("images", (path.split("/")[-1], content, "image/png")))
        paths.append(path)
    preview = client.post(
        "/api/batches/validate", files=files[:1], data={"paths": paths}
    )
    assert preview.status_code == 200, preview.text
    assert [r["indices"] for r in preview.json()["rows"]] == [[0, 1], [2], [], [3]]
    args = dict(
        files=files,
        data={"paths": paths, "mode": "demo"},
        headers={"Idempotency-Key": "batch-test"},
    )
    result = client.post("/api/batches", **args)
    assert result.status_code == 200, result.text
    assert client.post("/api/batches", **args).json()["id"] == result.json()["id"]
    return result.json()


def test_partial_batch_and_isolation(client, login, process):
    login("manufacturer")
    batch = _batch(client)
    assert batch["counts"] == {"queued": 2, "rejected": 2}, batch
    assert len(client.get("/api/batches").json()["items"]) == 1
    a, b = batch["rows"][:2]
    url = "/api/batches/" + batch["id"]
    assert a["id"] and b["id"] and a["id"] != b["id"]
    assert client.post(f"{url}/rows/{a['id']}/retry").status_code == 409
    process()
    result = client.get(url).json()
    assert result["done"] == 4 and result["counts"]["completed"] == 2
    assert [row["outcome"] for row in result["rows"][:2]] == ["Pass", "Fail"]
    assert (
        len(
            [
                item
                for item in client.get("/api/notifications").json()
                if "Batch" in item["message"]
            ]
        )
        == 1
    )
    export = client.get(url + "/summary.csv")
    table = list(csv.DictReader(io.StringIO(export.content.decode("utf-8-sig"))))
    assert table[0]["id"] == a["id"] and table[2]["name"] == "'=1+1"
    assert table[0]["mode"].startswith("DEMO RULES")
    assert client.get("/api/analytics").json()["volume"]["total"] == 2
    login("inspector")
    assert client.get(url).status_code == 404
    assert client.get(url + "/summary.csv").status_code == 404
    assert client.get("/api/analytics").json()["items"] == []


def test_batch_cancel_retry_dedup(client, login, process):
    login("inspector")
    batch = _batch(client)
    first, second = batch["rows"][:2]
    url = "/api/batches/" + batch["id"] + "/rows/"
    assert client.post(url + first["id"] + "/cancel").json()["status"] == "cancelled"
    assert client.post(url + first["id"] + "/cancel").status_code == 409
    with Session(core.database) as s:
        failed = s.get(Analysis, second["id"])
        failed.status = "failed"
        operations.batch_finished(s, failed)
        s.commit()
    assert client.post(url + second["id"] + "/retry").json()["status"] == "queued"
    process()
    assert (
        len(
            [
                item
                for item in client.get("/api/notifications").json()
                if "Batch" in item["message"]
            ]
        )
        == 1
    )


def _key(client, scopes):
    created = client.post(
        "/api/partner-keys", json={"label": "Demo contract", "scopes": scopes}
    )
    assert created.status_code == 200, created.text
    return created.json()


def _partner_args(token):
    return dict(
        headers={
            "Authorization": "Bearer " + token,
            "Idempotency-Key": "partner-sample",
        },
        data={
            "listing": json.dumps(
                {"name": "Chips", "quantity": "0.13", "unit": "kg", "mrp": "40"}
            ),
            "mode": "demo",
            "permitted": "yes",
        },
        files=[
            ("images", (p, (SAMPLES / p).read_bytes(), "image/png"))
            for p in ["front.png", "back.png"]
        ],
    )


def test_partner_contract(client, login, process):
    login("manufacturer")
    issued = _key(client, ["submit", "status", "report", "prelisting"])
    other = _key(client, ["status"])
    assert "token" not in client.get("/api/partner-keys").json()[0]
    url = "/api/v1/prelisting"
    assert client.post(url, **_partner_args("invalid")).status_code == 401
    assert client.post(url, **_partner_args(other["token"])).status_code == 403
    args = _partner_args(issued["token"])
    assert (
        client.post(
            url, **{**args, "data": {**args["data"], "permitted": "no"}}
        ).status_code
        == 422
    )
    response = client.post(url, **args)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "queued"
    status = "/api/v1/submissions/" + response.json()["id"]
    assert client.post(url, **args).json()["replayed"]
    assert (
        client.post(
            url, **{**args, "data": {**args["data"], "listing": '{"name":"changed"}'}}
        ).status_code
        == 409
    )
    assert client.get(status).status_code == 401
    assert (
        client.get(
            status, headers={"Authorization": "Bearer " + other["token"]}
        ).status_code
        == 404
    )
    assert client.get(status + "/report", headers=args["headers"]).status_code == 409
    process()
    assert client.get(status, headers=args["headers"]).json()["status"] == "completed"
    details = client.get(status + "/report", headers=args["headers"]).json()
    assert details["report"]["id"] == response.json()["id"]
    assert [i["status"] for i in details["comparison"][-2:]] == ["Mismatch", "Match"]
    with Session(core.database) as s:
        key = s.get(Record, issued["id"])
        assert key.data["used"] == 1
        key.data = {**key.data, "used": operations.PARTNER_QUOTA}
        s.commit()
    assert client.post(url, **args).json()["replayed"]
    args["headers"]["Idempotency-Key"] = "another-request"
    args["data"]["listing"] = '{"name":"New item"}'
    assert client.post("/api/v1/submissions", **args).status_code == 429
    assert client.delete("/api/partner-keys/" + issued["id"]).status_code == 200
    assert client.get(status, headers=args["headers"]).status_code == 401


def test_standard_partner(client, login):
    login("inspector")
    issued = _key(client, ["submit"])
    args = _partner_args(issued["token"])
    args["data"]["listing"] = '{"name":"Sandbox submission"}'
    response = client.post("/api/v1/submissions", **args)
    assert response.status_code == 200, response.text
    assert (
        client.get(
            "/api/v1/submissions/" + response.json()["id"], headers=args["headers"]
        ).status_code
        == 403
    )


def test_analytics_thresholds_and_roles(client, login, monkeypatch):
    monkeypatch.setenv("REGION_MIN_COUNT", "3")
    user = login("manufacturer")
    with Session(core.database) as s:
        for i in range(8):
            s.add(
                Analysis(
                    owner_id=user["id"],
                    name="Private name",
                    context={
                        "category": "Food",
                        "region": "Goa" if i < 5 else "Kerala",
                    },
                    version=1,
                    status="completed",
                    outcome="Fail",
                    needs_review=i == 0,
                    kind="revision" if i < 2 else "standard",
                    snapshot={
                        "mode": "demo" if i != 6 else "reviewed",
                        "revision": {"field_key": "mrp"} if i < 2 else None,
                        "checks": [
                            {"id": "demo", "title": "Quantity", "outcome": "Fail"}
                        ],
                    },
                )
            )
        s.add(
            Analysis(
                owner_id=user["id"],
                name="Private complaint",
                kind="complaint",
                context={},
                version=1,
                status="completed",
                snapshot={"mode": "demo", "checks": []},
            )
        )
        s.commit()
    dashboard = client.get("/api/analytics").json()
    assert dashboard["volume"]["total"] == 7
    assert dashboard["volume"]["reviewed"] == 1
    assert dashboard["rules"][0]["Fail"] == 7
    assert [t["name"] for t in dashboard["map"] if t.get("total")] == ["Goa"]
    assert (
        client.get("/api/analytics?state=pending&version=1&category=Food").json()[
            "volume"
        ]["total"]
        == 1
    )
    assert client.get("/api/analytics?region=Kerala").json()["suppressed"]
    assert (
        client.get("/api/analytics?start=2010-01-01&end=2000-01-01").status_code == 422
    )
    assert client.get("/api/analytics?mode=reviewed").status_code == 422
    assert client.get("/api/analytics?region=0,0").status_code == 422
    login("maintainer")
    private = client.get("/api/analytics")
    assert private.json()["items"] == [] and "Private name" not in private.text
    assert client.get("/api/analytics?state=pending").json()["suppressed"]
    assert client.get("/api/partner-keys").status_code == 403
    login("consumer")
    for path in ("analytics", "partner-keys", "batches"):
        assert client.get("/api/" + path).status_code == 403
