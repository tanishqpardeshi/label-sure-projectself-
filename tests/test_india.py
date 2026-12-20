from io import BytesIO

from pypdf import PdfReader


def test_preference_is_not_authority(client, login):
    login("consumer")
    url = "/api/india"
    result = client.put(
        url, json={"perspective": "Administrator", "package": "Retail", "online": True}
    )
    assert result.status_code == 200, result.text
    d = client.get(url).json()
    assert d["preferences"]["perspective"] == "Administrator"
    assert client.get("/api/me").json()["role"] == "consumer"
    assert client.get("/api/rules").status_code == 403
    assert (
        client.post(
            url + "/notes",
            json={
                "rule": d["rules"][0]["id"],
                "citation": "Rule 6",
                "start": "2026-01-01",
                "text": "Check this reference.",
            },
        ).status_code
        == 403
    )
    assert client.put(url, json={"role": "maintainer"}).status_code == 422
    assert client.put(url, json={"region": "invalid"}).status_code == 422
    login("manufacturer")
    assert client.get(url).json()["preferences"]["perspective"] == "Manufacturer"


def test_pinned_references_and_notes(client, login, process):
    login("maintainer")
    rules = client.get("/api/india").json()["rules"]
    assert len(rules) >= 35
    data = {
        "rule": rules[0]["id"],
        "citation": "Example for review",
        "text": "Confirm the latest edition.",
        "start": "2001-01-01",
    }
    assert client.post("/api/india/notes", json=data).status_code == 200
    assert (
        client.post("/api/demo", json={"role": "manufacturer", "msme": True}).json()[
            "role"
        ]
        == "manufacturer"
    )
    client.put("/api/india", json={"package": "Retail"})
    job = client.post("/api/sample").json()
    client.put("/api/india", json={"perspective": "Packer"})
    login("maintainer")
    client.post("/api/india/notes", json=data)
    process()
    login("manufacturer")
    path = "/api/analyses/" + job["id"] + "/report."
    report = client.get(path + "json").json()
    assert report["context"]["perspective"] == "MSME"
    assert len(report["context"]["reference_notes"]) == 1
    assert report["counts"]["Pass"] == 3
    assert any(r["region_ids"] for r in report["india"])
    pdf = client.get(path + "pdf")
    assert pdf.status_code == 200, pdf.text[:100]
    assert "India reference checklist" in " ".join(
        page.extract_text() for page in PdfReader(BytesIO(pdf.content)).pages
    )


def test_role_order_does_not_waive_rules(client, login):
    login("manufacturer")

    def select(view):
        return client.put(
            "/api/india", json={"perspective": view, "package": "Retail"}
        ).json()["rules"]

    manufacturer, msme, consumer = map(select, ["Manufacturer", "MSME", "Consumer"])
    assert len({rules[0]["id"] for rules in [manufacturer, msme, consumer]}) == 3
    for rules in [msme, consumer]:
        assert {r["id"]: r["status"] for r in rules} == {
            r["id"]: r["status"] for r in manufacturer
        }
