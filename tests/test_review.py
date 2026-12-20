"""Contract tests across real submitted reports, assignments and immutable revisions."""

from copy import deepcopy

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import core
from backend.models import AuditEvent


def post(client, url, status=200, **payload):
    r = client.post(url, json=payload)
    assert r.status_code == status, r.text
    return r.json()


def test_approval_gates_and_submission_pin(client, login, process):
    login("manufacturer")
    sample_id = post(client, "/api/sample")["id"]
    original = "/api/analyses/" + sample_id
    for role in ("inspector", "manufacturer", "consumer"):
        login(role)
        assert client.get("/api/rules").status_code == 403
        post(client, "/api/rules", 403)
    reviewer = login("maintainer")
    draft = post(client, "/api/rules")
    post(client, "/api/rules", 409)
    pack = draft["pack"]
    pack["threshold"] = 0.90
    rule = "/api/rules/2"
    for invalid in ("mode", "operator", "threshold", "version"):
        bad = deepcopy(pack)
        if invalid == "operator":
            bad["rules"][0]["operator"] = "unregistered"
        else:
            bad[invalid] = {"mode": "reviewed", "threshold": -0.5, "version": 1}[
                invalid
            ]
        result = post(client, rule + "/validate", pack=bad)
        assert not result["valid"] and result["errors"]
        assert client.put(rule, json={"pack": bad}).status_code == 422
    result = post(client, rule + "/validate", pack=pack)
    assert result["valid"] and all(f["passed"] for f in result["fixtures"])
    response = client.put(rule, json={"pack": pack, "expected_digest": draft["digest"]})
    assert response.status_code == 200, response.text
    approve = rule + "/publish"
    post(client, approve, 422, reviewer_note="   ")
    post(
        client, approve, 409, reviewer_note="Outdated", expected_digest=draft["digest"]
    )
    version = post(
        client,
        approve,
        reviewer_note="Synthetic thresholds checked",
        expected_digest=response.json()["digest"],
    )
    assert version["reviewer"] == reviewer["name"] and version["published_at"]
    post(client, approve, 409, reviewer_note="Duplicate publication")
    assert client.put(rule, json={"pack": pack}).status_code == 409
    assert [v["state"] for v in client.get("/api/rules").json()] == [
        "published",
        "archived",
    ]
    assert client.get(original).status_code == 404
    login("manufacturer")
    assert post(client, "/api/sample")["version"] == 2
    process()
    assert client.get(original + "/report.json").json()["pack"]["version"] == 1
    assert client.get(original + "/report.json").json()["pack"]["threshold"] == 0.85
    assert (
        len(
            [n for n in client.get("/api/notifications").json() if "v2" in n["message"]]
        )
        == 1
    )
    with Session(core.database) as session:
        assert (
            len(
                list(
                    session.scalars(
                        select(AuditEvent).filter_by(action="rules.publish")
                    )
                )
            )
            == 1
        )


def test_assignment_correction_history_and_revocation(client, login, process):
    owner = login("manufacturer")
    url = "/api/analyses/" + post(client, "/api/sample")["id"]
    post(client, url + "/flags", 409, note="No report yet")
    process()
    snapshot = client.get(url + "/report.json").json()
    price = next(f for f in snapshot["fields"] if f["key"] == "mrp")
    photo = "/api/images/" + snapshot["images"][0]["id"]
    inspector_id = client.get("/api/inspectors").json()[0]["id"]
    login("inspector")
    assert client.get(url).status_code == 404
    post(client, url + "/flags", 404, note="Not assigned")
    login("manufacturer")
    post(client, url + "/assign", 422, inspector_id=owner["id"])
    post(client, url + "/assign", inspector_id=inspector_id)
    proposal = dict(
        note="Deliberate test correction",
        field_key="mrp",
        value="0",
        unit="INR",
        region_ids=price["region_ids"],
    )
    for invalid in (
        dict(value="bad"),
        dict(unit="g"),
        dict(region_ids=["unrelated"]),
        dict(region_ids=[]),
        dict(field_key="raw"),
    ):
        post(client, url + "/flags", 422, **(proposal | invalid))
    row = post(client, url + "/flags", **proposal)
    assert row["needs_review"]
    decision = url + "/flags/" + row["flags"][0]["id"] + "/decide"
    post(client, decision, 403, decision="accept", reason="Owner forbidden")
    login("inspector")
    assert client.get(photo).status_code == 200
    assert client.get("/api/analyses?review=true&status=completed").json()["total"] == 1
    post(client, url + "/assign", 403, inspector_id="")
    post(
        client,
        decision,
        422,
        decision="resolve",
        reason="A proposal requires a decision",
    )
    result = post(client, decision, decision="accept", reason="Synthetic review")
    post(client, decision, 409, decision="accept", reason="Duplicate")
    assert result["snapshot"] == snapshot
    assert result["flags"][0]["status"] == "accepted"
    linked = "/api/analyses/" + result["flags"][0]["revision_id"]
    revised = client.get(linked + "/report.json").json()
    assert revised["parent_id"] == snapshot["id"]
    assert revised["revision"]["before"] == [price]
    assert revised["revision"]["after"]["confidence"] is None
    assert revised["revision"]["after"]["region_ids"] == price["region_ids"]
    assert revised["outcome"] == "Fail" and snapshot["outcome"] == "Pass"
    assert revised["pack"] == snapshot["pack"]
    assert client.get(linked + "/report.pdf").status_code == 200
    assert client.get(url + "/report.json").json() == snapshot
    login("manufacturer")
    post(client, linked + "/assign", 409, inspector_id="")
    post(client, url + "/assign", inspector_id="")
    login("inspector")
    for resource in (linked, url, photo, linked + "/report.pdf"):
        assert client.get(resource).status_code == 404


def test_note_resolution_and_rejection(client, login, process):
    login("inspector")
    url = "/api/analyses/" + post(client, "/api/sample")["id"]
    process()
    data = post(client, url + "/flags", note="Check glare")
    decide = url + "/flags/" + data["flags"][0]["id"] + "/decide"
    post(client, decide, 422, decision="accept", reason="This is a note")
    updated = post(client, decide, decision="resolve", reason="No issue")
    assert not updated["needs_review"]
    r = data["snapshot"]["regions"][0]["id"]
    post(
        client,
        url + "/flags",
        422,
        note="Bad date",
        field_key="use_by",
        value="2025-02-29",
        region_ids=[r],
    )
    data = post(
        client,
        url + "/flags",
        note="Check date",
        field_key="use_by",
        value="2024-02-29",
        region_ids=[r],
    )
    fid = next(f["id"] for f in data["flags"] if f["status"] == "open")
    updated = post(
        client,
        url + "/flags/" + fid + "/decide",
        decision="reject",
        reason="No supporting date",
    )
    assert not updated["children"] and updated["snapshot"] == data["snapshot"]
