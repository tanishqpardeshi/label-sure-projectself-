"""Thirty real Express/Tesseract scans, six waves of five isolated accounts."""
import math
import os
import platform
import secrets
import socket
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from time import perf_counter

import httpx

CASES = ["front.png", "back.png", "zero.png", "warning.png", "crackers.jpg", "mixed.png"]
HEADERS = {"X-LabelSure": "1"}


def measure(client, index, gate):
    filename = CASES[index % len(CASES)]
    name = f"Product {index}"
    data = client.post("/api/analyses", json={"name": name, "context": {"category": "Food"}})
    draft = data.raise_for_status().json()
    path = "/api/analyses/" + draft["id"]
    payload = (Path("samples") / filename).read_bytes()
    start = perf_counter()
    panel = client.post(path + "/images", files={"file": (filename, payload)}).raise_for_status().json()
    upload = perf_counter() - start
    gate.wait(timeout=30)
    start = perf_counter()
    result = client.post(path + "/submit", json={}).raise_for_status().json()
    processing = perf_counter() - start
    start = perf_counter()
    saved = client.get(path).raise_for_status().json()
    load = perf_counter() - start
    assert saved["status"] == "completed", (filename, saved["stage"])
    report = saved["snapshot"]
    assert result["snapshot"] == report and report["id"] == draft["id"]
    assert report["name"] == name and report["images"][0]["filename"] == filename
    assert {line["image_id"] for line in report["regions"]} == {panel["id"]}
    assert all("tesseract" in engine.lower() for engine in report["engines"])
    return draft["id"], upload, processing, load


def run(base):
    with httpx.Client(base_url=base, headers=HEADERS, timeout=90) as admin:
        admin.post("/api/demo", json={"role": "maintainer"}).raise_for_status()
        clients = []
        for i in range(5):
            credentials = dict(email=f"scan{i}@test.invalid", password=secrets.token_hex(20))
            admin.post("/api/users", json=dict(**credentials, role="manufacturer", name=f"User {i}")).raise_for_status()
            client = httpx.Client(base_url=base, headers=HEADERS, timeout=90)
            client.post("/api/login", json=credentials).raise_for_status()
            clients.append(client)
    results = []
    try:
        with ThreadPoolExecutor(max_workers=5) as pool:
            for offset in range(0, 30, 5):
                gate = Barrier(5)
                jobs = [pool.submit(measure, c, offset + i, gate) for i, c in enumerate(clients)]
                wave = [job.result() for job in jobs]
                for i, c in enumerate(clients):
                    for j, (record, *_) in enumerate(wave):
                        if i != j:
                            assert c.get("/api/analyses/" + record).status_code == 404
                results.extend(wave)
        assert len({row[0] for row in results}) == 30
        assert all(c.get("/api/analyses").json()["total"] == 6 for c in clients)
    finally:
        for c in clients:
            c.close()
    print(platform.machine(), "30/30 completed, 6 x 5 concurrent, 120/120 peer denials")
    for column, (label, limit) in enumerate([("upload", 5), ("processing", 60), ("report", 3)], 1):
        values = sorted(row[column] for row in results)
        p95 = values[math.ceil(len(values) * 0.95) - 1]
        print(f"{label} p95={p95:.3f}s max={max(values):.3f}s")
        assert p95 <= limit
        if label != "processing":
            assert max(values) <= limit


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
        sock.close()
        env = dict(os.environ, NODE_ENV="test", PORT=port, LABELSURE_STORAGE="local",
                   LABELSURE_NODE_DATA=directory, ENABLE_DEMO_ACCOUNTS="true", OCR_ENGINE="tesseract")
        server = subprocess.Popen(["node", "server.ts"], env=env, stdout=subprocess.PIPE)
        try:
            assert server.stdout.readline()
            run("http://127.0.0.1:" + port)
        finally:
            server.terminate()
            server.wait()
