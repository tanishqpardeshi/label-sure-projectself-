"""Specialist safety boundaries. API cases exercise actual local OCR jobs."""

import secrets
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import core
from backend.account import hasher
from backend.special import MpeRule, SimulatedScale, Simulation, nutrition, read_scale


def lines(*text):
    return [
        {
            "id": str(i),
            "image_id": "panel",
            "text": line,
            "confidence": 0.95,
            "box": [0, 0, 0.8, 0.2],
        }
        for i, line in enumerate(text)
    ]


def test_nutrition_readings_and_rounding():
    result = nutrition(
        lines(
            "Serving Size 32 mL",
            "Per serving",
            "Energy 160 kcal",
            "Protein (g) 0.04",
            "Total sugars 0 g",
            "Fat 3.2 g",
            "Saturated fat 2 g",
            "Sodium 12 mg",
        )
    )
    assert result["per"] == "100 mL"
    assert [row["normalized"] for row in result["nutrients"]] == [
        "500.00",
        "0.13",
        "0.00",
        "10.00",
        "6.25",
        "37.50",
    ]
    assert (
        result["nutrients"][1]["calculation"] == "0.04 g × 100 ÷ 32 = 0.13 g per 100 mL"
    )
    assert result["nutrients"][5]["candidates"][0]["region"]["text"] == "Sodium 12 mg"
    assert result["score"] is None


@pytest.mark.parametrize(
    "label",
    [
        ["Per serving"],
        ["Serving size: 25 g"],
        ["Per 100 g", "Per 100 mL"],
        ["Per serving (0 g)"],
        ["MRP ₹10 per 100 g"],
        ["Per serving", "Serving size: 2 cups"],
    ],
)
def test_missing_or_uncertain_basis(label):
    report = nutrition(lines(*label, "Protein: 1 g"))
    assert report["issue"] and report["per"] is None
    assert report["nutrients"][1]["value"] == "1"
    assert report["nutrients"][1]["normalized"] is None
    assert report["nutrients"][0]["value"] is None


def test_nutrition_uncertain_values():
    source = lines(
        "Per 100 g",
        "Protein 2 g",
        "Sodium 45 mg",
        "Total fat 1 g",
        "Fat 2 g",
        "Energy 300 kcal 60 kcal",
        "Sugars 1g",
        "Saturated fat 4",
    )
    source[1]["confidence"] = 0.849
    source[2]["confidence"] = None
    source[-2]["image_id"] = "other"
    rows = nutrition(source)["nutrients"]
    assert all(r["issue"] and r["normalized"] is None for r in rows)
    assert len(rows[3]["candidates"]) == 2


sample = {
    "instrument": "sim-test",
    "unit": "g",
    "calibrated_until": "2099-12-31",
    "gross": "125",
    "tare": "6",
    "declared": "120",
    "sampling": "Synthetic sample 1",
}


def scale(**fields):
    return SimulatedScale(Simulation.model_validate({**sample, **fields}))


def test_scale_comparison_guards():
    test_rule = MpeRule("fixture-only", "test", "synthetic fixture", "g", Decimal(1))
    assert read_scale(scale(), test_rule)["comparison"] == "within"
    assert read_scale(scale(gross="124.99"), test_rule)["comparison"] == "outside"
    assert read_scale(scale(unit="kg"), test_rule)["comparison"] is None
    assert read_scale(scale(declared=None), test_rule)["comparison"] is None
    assert (
        read_scale(scale(calibrated_until="2000-01-01"), test_rule)["comparison"]
        is None
    )
    assert read_scale(scale(calibrated_until=None), test_rule)["comparison"] is None
    assert read_scale(scale())["comparison"] is None
    with pytest.raises(ConnectionError):
        read_scale(scale(connected=False))
    for invalid in (
        {"tare": "-1"},
        {"tare": "126"},
        {"unit": "mL"},
        {"gross": "nan"},
        {"rule": {}},
    ):
        with pytest.raises(ValidationError):
            scale(**invalid)


def complaint(client, key="receipt123", **more):
    data = {
        "request_id": key,
        "product": "Sample chips",
        "issue": "Small print",
        "demo": "true",
        **more,
    }
    return client.post(
        "/api/complaints",
        data=data,
        files={
            "images": ("front.png", Path("samples/front.png").read_bytes(), "image/png")
        },
    )


def test_complaint_privacy_processing_and_triage(client, login, process):
    login("consumer")
    assert complaint(client, region="Pune").status_code == 422
    assert complaint(client, contact="Private").status_code == 422
    assert complaint(client, demo="false").status_code == 422
    response = complaint(client, contact="Private", contact_consent="true")
    assert response.status_code == 201, response.text
    receipt = response.json()
    assert complaint(client).json()["id"] == receipt["id"]
    process()
    path = "/api/complaints/" + receipt["id"]
    analysis_path = "/api/analyses/" + receipt["analysis_id"]
    assert client.get(path).json()["processing"] == "completed"
    snapshot = client.get(analysis_path).json()["snapshot"]
    assert "Private" not in str(snapshot)
    image = "/api/images/" + snapshot["images"][0]["id"]
    decision = {"status": "In review", "note": "Checking the print.", "revision": 1}
    assert client.post(path + "/triage", json=decision).status_code == 403
    user = {
        "email": "other-consumer@example.invalid",
        "password": secrets.token_urlsafe(20),
    }
    with Session(core.database) as db:
        db.add(
            core.User(
                role="consumer",
                name="Other",
                email=user["email"],
                password_hash=hasher.hash(user["password"]),
            )
        )
        db.commit()
    assert client.post("/api/login", json=user).status_code == 200
    assert client.get("/api/complaints").json()["items"] == []
    for target in (path, analysis_path, image, analysis_path + "/report.pdf"):
        assert client.get(target).status_code == 404
    login("manufacturer")
    assert client.get(path).status_code == 403
    assert client.get(analysis_path).status_code == 404
    login("consumer")
    second = complaint(client, key="receipt456").json()
    assert second["id"] != receipt["id"]
    login("inspector")
    assert client.get(path).json()["contact"] == "Private"
    assert client.post(path + "/triage", json=decision).json()["status"] == "In review"
    assert client.post(path + "/triage", json=decision).status_code == 409
    second_path = "/api/complaints/" + second["id"]
    assert client.get(second_path).json()["possible_duplicate"] == receipt["id"]
    assert (
        client.post(
            second_path + "/triage", json={**decision, "status": "Duplicate"}
        ).status_code
        == 200
    )
    login("consumer")
    assert client.get(second_path).json()["status"] == "Duplicate"
    assert client.get(path).json()["history"][-1]["note"] == decision["note"]


def test_separate_nutrition_and_simulator(client, login, process):
    login("manufacturer")
    draft = client.post(
        "/api/analyses",
        json={
            "name": "Nutrition pack",
            "context": {"category": "Food", "origin": "unknown"},
        },
    ).json()
    aid = draft["id"]
    path = "/api/analyses/" + aid
    source = Path("samples/nutrition.png")
    response = client.post(
        path + "/images",
        data={"panel": "back"},
        files={"file": (source.name, source.read_bytes(), "image/png")},
    )
    assert response.is_success, response.text
    assert client.post(path + "/submit", json={"mode": "demo"}).is_success
    process()
    before = client.get(path).json()["snapshot"]
    report_path = "/api/nutrition/" + aid
    history_path = "/api/scale/" + aid
    report = client.get(report_path).json()
    assert report["per"] == "100 g"
    assert [r["value"] for r in report["nutrients"]] == [
        "530",
        "7",
        "5",
        "25",
        "10",
        "500",
    ]
    assert report["watermark"] == "DEMO RULES — illustrative checks only"
    assert (
        client.post(history_path, json={**sample, "connected": False}).status_code
        == 409
    )
    assert client.get(history_path).json()["readings"] == []
    reading = client.post(history_path, json=sample).json()
    assert reading["net"] == "119" and reading["mode"] == "simulator"
    assert client.get(history_path).json()["readings"] == [reading]
    assert client.get(path).json()["snapshot"] == before
    login("inspector")
    for url in (report_path, history_path):
        assert client.get(url).status_code == 404
    login("maintainer")
    assert client.get(history_path).status_code == 403


def test_session_revocation_preferences_and_alerts(client, login):
    me = login("inspector")
    token = client.cookies["ls_session"]
    assert client.patch("/api/me", json={"role": "maintainer"}).status_code == 422
    edited = client.patch(
        "/api/me", json={"prefs": {"rules": False}, "name": "Inspector"}
    ).json()
    assert edited["name"] == "Inspector" and not edited["prefs"]["rules"]
    with Session(core.database) as db:
        core.notify(db, me["id"], "rules", "Suppressed", "rules-key")
        for _ in range(2):
            core.notify(db, me["id"], "assignment", "Assignment", "case-key")
        db.commit()
    alerts = client.get("/api/notifications").json()
    assert [a["message"] for a in alerts] == ["Assignment"]
    read_path = "/api/notifications/" + alerts[0]["id"] + "/read"
    assert client.post(read_path).json()["read"]
    assert client.post("/api/feedback", json={"rating": 6}).status_code == 422
    assert client.post("/api/feedback", json={"rating": 4}).status_code == 200
    login("consumer")
    assert client.post(read_path).status_code == 404
    assert client.post("/api/logout").is_success
    with Session(core.database) as db:
        assert not db.scalar(select(core.LoginSession).filter_by(id=core.digest(token)))
    assert client.get("/api/me").status_code == 401


def test_invalid_second_photo_removes_private_objects(client, login):
    from backend import storage

    login("consumer")
    valid = ("front.png", Path("samples/front.png").read_bytes(), "image/png")
    invalid = ("other.png", b"bad photo", "image/png")
    response = client.post(
        "/api/complaints",
        data={
            "request_id": "receipt-test",
            "product": "Chips",
            "issue": "Test",
            "demo": "true",
        },
        files=[("images", valid), ("images", invalid)],
    )
    assert response.status_code == 422
    assert client.get("/api/complaints").json()["items"] == []
    assert list(storage.keys()) == []


def test_state_assignment_internal_investigation_and_escalation(
    client, login, monkeypatch
):
    local = {
        "email": "state-inspector@example.invalid",
        "password": secrets.token_urlsafe(20),
    }
    with Session(core.database) as db:
        db.add(
            core.User(
                name="State desk",
                role="inspector",
                email=local["email"],
                password_hash=hasher.hash(local["password"]),
            )
        )
        db.commit()
    monkeypatch.setenv(
        "COMPLAINT_ROUTES",
        '{"Delhi":"state-inspector@example.invalid","*":"inspector@demo.invalid"}',
    )
    monkeypatch.setenv("COMPLAINT_ESCALATIONS", '{"*":"inspector@demo.invalid"}')
    login("consumer")
    assert (
        complaint(client, region="nonexistent", location_consent="true").status_code
        == 422
    )
    filed = complaint(client, region="Delhi", location_consent="true").json()
    assert filed["desk"] == "Delhi review" and filed["next_steps"] == []
    path = "/api/complaints/" + filed["id"]
    login("inspector")
    assert client.get(path).status_code == 404
    assert client.post("/api/login", json=local).is_success

    def change(status, rev, internal="Evidence note"):
        return client.post(
            path + "/triage",
            json={
                "status": status,
                "revision": rev,
                "investigation": internal,
                "note": "Visible progress",
            },
        )

    assert change("Resolved", 1).status_code == 422
    assert change("Investigating", 1, "").status_code == 422
    assert change("Investigating", 1).json()["status"] == "Investigating"
    assert change("Escalated", 2).json()["transferred"] is True
    assert client.get(path).status_code == 404
    assert client.get("/api/analyses/" + filed["analysis_id"]).status_code == 404
    login("inspector")
    assert len(client.get(path).json()["investigation"]) == 2
    assert change("Resolved", 3).json()["status"] == "Resolved"
    assert change("In review", 4).status_code == 409
    login("consumer")
    receipt = client.get(path)
    assert receipt.json()["status"] == "Resolved"
    assert len(receipt.json()["history"]) == 4
    assert "Evidence note" not in receipt.text and "Visible progress" in receipt.text


def test_no_unapproved_fallback_when_officer_is_unavailable(client, login, monkeypatch):
    login("consumer")
    monkeypatch.setenv("COMPLAINT_ROUTES", '{"Delhi":"manufacturer@demo.invalid"}')
    assert complaint(client, region="Delhi", location_consent="true").status_code == 503
    assert (
        complaint(client, region="Kerala", location_consent="true").status_code == 503
    )
    assert not client.get("/api/complaints").json()["items"]
