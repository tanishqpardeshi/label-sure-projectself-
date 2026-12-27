"""Run against a fresh local demo after installing Playwright and Chromium."""

import json
import os
import secrets
import subprocess
from pathlib import Path
from shutil import which

from playwright.sync_api import sync_playwright

base = os.getenv("BASE_URL", "http://127.0.0.1:3000")
out = Path(os.getenv("CAPTURES", ".local/browser"))
out.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(
        executable_path=os.getenv("CHROMIUM_PATH") or which("chromium"),
        args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
    )
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.set_default_timeout(12000)

    def button(title):
        return page.get_by_role("button", name=title, exact=True).first

    def check(name):
        page.wait_for_timeout(300)
        for w in [1440, 768, 360]:
            page.set_viewport_size({"width": w, "height": 900})
            page.wait_for_timeout(120)
            page.screenshot(path=out / f"{name}-{w}.png")
            assert page.evaluate(
                "document.documentElement.scrollWidth<=window.innerWidth+1"
            ), (name, w)
        print(name, "OK", flush=True)
        page.set_viewport_size({"width": 1440, "height": 900})

    page.goto(base)
    manufacturer = page.locator(".role-card", has_text="Manufacturer").first
    manufacturer.wait_for()
    check("login")
    manufacturer.focus()
    page.keyboard.press("Enter")
    button("Try sample").wait_for()
    check("workspace")
    button("Try sample").click()
    button("Download PDF").wait_for(timeout=60000)
    page.reload()
    button("Download PDF").wait_for()
    check("report")
    button("Walk through findings").click()
    tour = page.get_by_role("region", name="Guided inspection")
    tour.get_by_role("heading", name="Check 1 of", exact=False).wait_for()
    assert button("Previous check").is_disabled()
    opened = page.locator(".rv-list details[open]")
    opened.first.wait_for()
    assert opened.first.get_by_text("Source", exact=True).count() == 1
    button("Next check").click()
    tour.get_by_role("heading", name="Check 2 of", exact=False).wait_for()
    check("walkthrough")
    button("Previous check").click()
    button("Exit walkthrough").click()
    page.get_by_role("heading", name="All checkpoints").wait_for()
    gallery = page.get_by_role("region", name="Grouped findings")
    gallery.locator(".rv-crop").first.click()
    page.get_by_label("Zoom in").click()
    page.locator(".rv-box[aria-pressed=true]").first.wait_for()
    with page.expect_download() as download:
        button("Download PDF").click()
    download.value.save_as(out / "sample.pdf")

    def saved_report(scan_id):
        response = page.request.get(f"{base}/api/analyses/{scan_id}/report.json", headers={"X-LabelSure": "1"})
        assert response.ok, response.status
        return response.json()

    original_id = page.url.rsplit("/", 1)[-1]
    original = saved_report(original_id)
    button("Retake / rescan").click()
    page.get_by_role("heading", name="Retake / linked rescan").wait_for()
    page.get_by_label("Upload package photos").set_input_files(
        ["samples/front.png", "samples/back.png"]
    )
    button("Scan label").click()
    button("Download PDF").wait_for(timeout=60000)
    page.reload()
    button("Download PDF").wait_for()
    child_id = page.url.rsplit("/", 1)[-1]
    assert child_id != original_id
    child = saved_report(child_id)
    assert child["parent_id"] == original_id
    assert child["mode"] == "demo" and "draft_simulation_findings" not in child
    assert saved_report(original_id) == original
    panels = {im["id"] for im in child["images"]}
    assert len(panels) == 2
    assert {r["image_id"] for r in child["regions"]} == panels
    for region in child["regions"]:
        x, y, width, height = region["box"]
        assert x >= 0 and y >= 0 and width > 0 and height > 0
        assert x + width <= 1.001 and y + height <= 1.001
    with page.expect_download() as rescan_pdf:
        button("Download PDF").click()
    export_dir = Path(os.getenv("LABELSURE_TEST_PDF_DIR", str(out)))
    linked_pdf = export_dir / "linked-rescan.pdf"
    rescan_pdf.value.save_as(linked_pdf)
    subprocess.run(
        [".venv/bin/python", "tests/node/check_export.py", str(linked_pdf)],
        input=json.dumps(child), text=True, check=True,
    )
    headers = {"X-LabelSure": "1"}
    admin = p.request.new_context(base_url=base, extra_http_headers=headers)
    peer = p.request.new_context(base_url=base, extra_http_headers=headers)
    try:
        assert admin.post("/api/demo", data={"role": "maintainer"}).ok
        credentials = dict(email="report-peer@test.invalid", password=secrets.token_hex(20))
        assert admin.post("/api/users", data=dict(**credentials, role="manufacturer", name="Peer")).ok
        assert peer.post("/api/login", data=credentials).ok
        for record in (original, child):
            for fmt in ("pdf", "json"):
                url = f"/api/analyses/{record['id']}/report.{fmt}"
                assert peer.get(url).status == 404
            for image in record["images"]:
                assert peer.get("/api/images/" + image["id"]).status == 404
    finally:
        peer.dispose()
        admin.dispose()
    print("Linked PDF parity and peer export denials OK")
    print("Linked two-panel rescan, evidence geometry and original snapshot OK")
    page.goto(base + "/#new")
    button("Take photo").wait_for()
    check("intake")
    for _ in range(2):
        button("Take photo").click()
        button("Capture").click()
        button("Use photo").click()
    button("Scan label").click()
    button("Download PDF").wait_for(timeout=60000)
    print("Simulated camera panels completed")
    page.goto(base + "/#new")
    button("Take photo").wait_for()
    page.evaluate(
        "() => { navigator.mediaDevices.getUserMedia=()=>Promise.reject(new DOMException('Denied','NotAllowedError')) }"
    )
    button("Take photo").click()
    page.get_by_text("Camera unavailable", exact=False).wait_for()
    button("Close camera").click()
    page.get_by_label("Upload package photos").set_input_files(
        ["samples/front.png", "samples/back.png"]
    )
    button("Scan label").click()
    button("Download PDF").wait_for(timeout=60000)
    print("Denied camera and upload fallback OK")
    assert not errors, errors
    browser.close()
