import os

import pytest

os.environ.update(LABELSURE_DEMO="1", LABELSURE_WORKER="0", COOKIE_SECURE="false")


@pytest.fixture
def client(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from backend import core, main, storage

    monkeypatch.setattr(storage, "ROOT", tmp_path)
    monkeypatch.setattr(storage, "REMOTE", None)
    conn = core.connect(f"sqlite:///{tmp_path}/test.sqlite")
    monkeypatch.setattr(core, "database", conn)
    with TestClient(main.app, headers={"X-LabelSure": "1"}) as c:
        yield c
    conn.dispose()


@pytest.fixture
def login(client):
    def signin(role):
        r = client.post("/api/demo", json={"role": role})
        assert r.status_code == 200, r.text
        return r.json()

    return signin


@pytest.fixture
def process(client):
    from backend import worker

    def drain():
        for _ in range(150):
            if not worker.once():
                return
        raise AssertionError("Queue did not drain")

    return drain
