"""Exercise the real local API, storage, queue, OCR and saved report 30 times.

Run from the project directory with python benchmark.py. This standalone process
never connects to a configured production database or storage bucket.
"""

import json
import math
import os
import platform
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

SAMPLES = Path(__file__).resolve().parent / "samples"
CASES = [
    ("front.png", "back.png"),
    ("zero.png", "back.png"),
    ("front.png", "warning.png"),
    ("front.png", "back.png", "conflict.png"),
    ("mixed.png", "mixed_line.png"),
    ("crackers.jpg",),
]


def latency(values):
    if not values:
        return {"n": 0}
    return {
        "n": len(values),
        "p95_ms": round(sorted(values)[math.ceil(0.95 * len(values)) - 1] * 1000, 2),
        "max_ms": round(max(values) * 1000, 2),
    }


def tallies(results):
    by_field = {}
    for (_filename, key), matched in sorted(results.items()):
        stats = by_field.setdefault(key, {"matches": 0, "total": 0})
        stats["total"] += 1
        stats["matches"] += int(matched)
    return by_field


def measured(client, once):
    labels = json.loads((SAMPLES / "ground_truth.json").read_text())
    images = {name: (SAMPLES / name).read_bytes() for group in CASES for name in group}
    upload, processing, load = [], [], []
    outcomes = Counter()
    errors = Counter()
    readings = {}
    models = set()
    client.post("/api/demo", json={"role": "manufacturer"}).raise_for_status()
    for index, group in enumerate(CASES * 5):
        response = client.post(
            "/api/analyses",
            json={
                "name": f"Bench {index + 1}",
                "context": {
                    "category": "Food",
                    "origin": "domestic",
                    "date": "2026-01-01",
                    "jurisdiction": "IN",
                    "exception": "",
                    "region": "",
                },
            },
        )
        url = "/api/analyses/" + response.raise_for_status().json()["id"]
        for n, name in enumerate(group):
            start = perf_counter()
            file = client.post(
                url + "/images",
                files={
                    "file": (
                        name,
                        images[name],
                        "image/jpeg" if name.endswith(".jpg") else "image/png",
                    )
                },
                data={"panel": ["Front", "Back", "Other"][n]},
            )
            upload.append(perf_counter() - start)
            file.raise_for_status()
        start = perf_counter()
        client.post(url + "/submit", json={"mode": "demo"}).raise_for_status()
        # No background worker in this isolated process. Consume the single
        # analysis and any retries before requesting its durable snapshot.
        for _ in range(3):
            if not once():
                break
        processing.append(perf_counter() - start)
        start = perf_counter()
        record = client.get(url).raise_for_status().json()
        load.append(perf_counter() - start)
        if record["status"] != "completed":
            outcomes["processing incomplete"] += 1
            errors[" ".join(group)] += 1
            continue
        report = record["snapshot"]
        if report["id"] != record["id"] or not report["engines"]:
            raise RuntimeError("Invalid snapshot")
        outcomes[report["outcome"]] += 1
        models.update(report["engines"])
        names = {img["id"]: img["filename"] for img in report["images"]}
        linked = {r["id"]: names[r["image_id"]] for r in report["regions"]}
        for name in group:
            for key, expected in labels[name].items():
                observed = [
                    [f["value"], f["unit"]]
                    for f in report["fields"]
                    if f["key"] == key
                    and any(linked[r] == name for r in f["region_ids"])
                ]
                hit = observed == [expected]
                readings[name, key] = readings.get((name, key), True) and hit
                if not hit:
                    errors[f"{name} {key}, observed {observed}"] += 1
    cpu = Path("/proc/cpuinfo")
    quota = Path("/sys/fs/cgroup/cpu.max")
    return {
        "cpu": next(
            (
                s.split(":", 1)[1].strip()
                for s in cpu.read_text().splitlines()
                if s.startswith("model name")
            ),
            "Unknown",
        )
        if cpu.exists()
        else platform.processor(),
        "cpu_max": quota.read_text().strip() if quota.exists() else None,
        "engines": sorted(models),
        "python": platform.python_version(),
        "cases": len(CASES) * 5,
        "completed": len(CASES) * 5 - outcomes["processing incomplete"],
        "outcomes": outcomes,
        "upload": latency(upload),
        "submit_to_worker_completion": latency(processing),
        "saved_detail_including_report": latency(load),
        "unique_image_fields": tallies(readings),
        "matched": sum(readings.values()),
        "n": len(readings),
        "errors_across_all_runs": errors,
    }


def main():
    from fastapi.testclient import TestClient

    with TemporaryDirectory(prefix="bench-", dir=".") as data:
        for key in ("DATABASE_URL", "MINIO_ENDPOINT", "OIDC_ISSUER"):
            os.environ.pop(key, None)
        os.environ.update(
            LABELSURE_DEMO="1",
            LABELSURE_WORKER="0",
            LABELSURE_DATA=data,
            COOKIE_SECURE="false",
            OCR_ENGINE="tesseract",
        )
        from backend.core import database
        from backend.main import app
        from backend.worker import once

        try:
            with TestClient(app, headers={"X-LabelSure": "1"}) as client:
                report = measured(client, once)
                print(json.dumps(report, indent=2, ensure_ascii=False))
        finally:
            database.dispose()


if __name__ == "__main__":
    main()
