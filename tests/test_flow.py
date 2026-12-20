from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

import pypdf
from sqlalchemy.orm import Session

from backend import core, pdf, vision


def post(c, url, **kw):
    response = c.post("/api/" + url, **kw)
    assert response.status_code == 200, response.text
    return response.json()


def test_real_upload(client, login, process, monkeypatch):
    login("manufacturer")
    a = post(
        client, "analyses", json={"name": "चिप्स ₹40", "context": {"category": "Food"}}
    )
    path = "analyses/" + a["id"]
    assert (
        client.post("/api/" + path + "/submit", json={"mode": "demo"}).status_code
        == 422
    )
    assert (
        client.post(
            "/api/" + path + "/images", files={"file": ("invalid.png", b"bad")}
        ).status_code
        == 422
    )
    for name in ("front", "back"):
        image = post(
            client,
            path + "/images",
            data={"panel": name},
            files={
                "file": (name + ".png", Path("samples/" + name + ".png").read_bytes())
            },
        )
    for _ in range(2):
        assert (
            post(client, path + "/submit", json={"mode": "demo"})["status"] == "queued"
        )
    process()
    url = "/api/" + path
    a = client.get(url).json()
    assert a["outcome"] == "Pass", a
    snapshot = client.get(url + "/report.json").json()
    assert snapshot == a["snapshot"]
    assert snapshot["counts"]["Pass"] == 3
    assert snapshot["disclaimer"]
    data = client.get(url + "/report.pdf")
    assert data.status_code == 200
    assert a["id"] in "".join(
        p.extract_text() for p in pypdf.PdfReader(BytesIO(data.content)).pages
    )
    monkeypatch.setattr(pdf, "render", lambda *args: 1 / 0)
    assert client.get(url + "/report.pdf").status_code == 503
    assert client.get(url).json()["snapshot"] == snapshot
    for role in ["maintainer", "consumer", "inspector"]:
        login(role)
        for private in (
            url,
            url + "/report.pdf",
            url + "/report.json",
            "/api/images/" + image["id"],
        ):
            assert client.get(private).status_code == 404


def test_outage(client, login, process, monkeypatch):
    login("manufacturer")
    a = post(client, "sample")
    with monkeypatch.context() as m:
        m.setattr(vision, "recognize", lambda *args: 1 / 0)
        process()
    path = "analyses/" + a["id"]
    assert client.get("/api/" + path).json()["status"] == "failed"
    post(client, path + "/retry")
    process()
    assert client.get("/api/" + path).json()["outcome"] == "Pass"


def test_concurrent(client, login, process):
    login("inspector")

    def send(i):
        p = "analyses/" + post(client, "analyses", json={"name": str(i)})["id"]
        post(
            client,
            p + "/images",
            files={"file": ("blank.png", Path("samples/blank.png").read_bytes())},
        )
        return post(client, p + "/submit", json={"mode": "demo"})["id"]

    with ThreadPoolExecutor(5) as pool:
        ids = list(pool.map(send, range(5)))
    assert len(set(ids)) == 5
    process()
    for i, key in enumerate(ids):
        d = client.get("/api/analyses/" + key).json()
        assert d["name"] == str(i) and d["outcome"] == "Unverified"
        assert d["snapshot"]["notices"]


def test_missing_pack(client, login):
    login("manufacturer")
    with Session(core.database) as s:
        core.active(s).state = "archived"
        s.commit()
    a = post(client, "sample")
    assert a["status"] == "failed" and not a["outcome"]


def test_session(client, login):
    login("inspector")
    old = client.cookies["ls_session"]
    assert client.post("/api/logout", headers={"X-LabelSure": ""}).status_code == 403
    post(client, "logout")
    assert (
        client.get("/api/me", headers={"Cookie": "ls_session=" + old}).status_code
        == 401
    )


def test_parser_failure_keeps_regions(client, login, process, monkeypatch):
    login("manufacturer")
    a = post(client, "sample")

    def broken_parser(results):
        raise RuntimeError("parser unavailable")

    monkeypatch.setattr(vision, "extract", broken_parser)
    process()
    saved = client.get("/api/analyses/" + a["id"]).json()
    snap = saved["snapshot"]
    assert saved["outcome"] == "Unverified" and saved["needs_review"]
    assert snap["regions"] and not snap["fields"]
    assert snap["counts"]["Unverified"] == 3
    assert any("Field extraction failed" in text for text in snap["notices"])


def test_abandoned_lease_is_reclaimed(client, login, process):
    from backend import worker

    login("manufacturer")
    a = post(client, "sample")
    with Session(core.database) as s:
        aid, old_token = worker.claim(s)
        assert aid == a["id"]
        job = s.get(core.Analysis, aid)
        job.updated_at = "2001-01-01T00:00:00+00:00"
        s.commit()
    process()
    with Session(core.database) as s:
        job = s.get(core.Analysis, aid)
        assert job.attempts == 2 and job.status == "completed"
        assert job.lease != old_token
    assert client.get("/api/analyses/" + aid).json()["outcome"] == "Pass"
