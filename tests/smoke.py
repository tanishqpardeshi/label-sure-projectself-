"""Run against an explicitly enabled, disposable demo server."""

import os
import time
from io import BytesIO

import httpx
from pypdf import PdfReader

with httpx.Client(
    base_url=os.getenv("BASE_URL", "http://127.0.0.1:3000"),
    headers={"X-LabelSure": "1"},
    timeout=20,
) as c:
    assert c.get("/health").raise_for_status().json()["worker"] == "online"
    c.post("/api/demo", json={"role": "manufacturer"}).raise_for_status()
    a = c.post("/api/sample").raise_for_status().json()
    path = "/api/analyses/" + a["id"]
    for _ in range(120):
        a = c.get(path).raise_for_status().json()
        if a["status"] in ("completed", "failed"):
            break
        time.sleep(0.5)
    assert a["status"] == "completed", a["stage"]
    snapshot = c.get(path + "/report.json").raise_for_status().json()
    assert snapshot == a["snapshot"]
    print(a["outcome"], snapshot["counts"], snapshot["engines"])
    pdf = PdfReader(BytesIO(c.get(path + "/report.pdf").raise_for_status().content))
    content = " ".join(p.extract_text() for p in pdf.pages)
    assert a["id"] in content and a["outcome"] in content
    assert snapshot["counts"]["Pass"] == 3
    print("Snapshot and PDF checked", len(pdf.pages), "pages")
