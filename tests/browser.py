"""Run against a fresh local demo after installing Playwright and Chromium."""

import os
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
    manufacturer = page.locator(".role-card", has_text="Manufacturer")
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
    page.locator(".rv-crop").first.click()
    button("Zoom in").click()
    page.locator(".rv-box[aria-pressed=true]").first.wait_for()
    with page.expect_download() as download:
        button("Download PDF").click()
    download.value.save_as(out / "sample.pdf")
    page.goto(base + "/#new")
    button("Take photo").wait_for()
    check("intake")
    for _ in range(2):
        button("Take photo").click()
        button("Capture").click()
        button("Use photo").click()
    button("Scan label").click()
    # The synthetic camera shows a test pattern with no package declarations.
    page.get_by_text("Unverified", exact=True).first.wait_for(timeout=60000)
    print("Simulated camera panels remained unverified")
    page.goto(base + "/#new")
    button("Take photo").wait_for()
    page.evaluate(
        "() => { navigator.mediaDevices.getUserMedia=()=>Promise.reject(new DOMException('Denied','NotAllowedError')) }"
    )
    button("Take photo").click()
    page.get_by_text("Camera permission was denied.", exact=False).wait_for()
    button("Close camera").click()
    page.get_by_label("Upload package photos").set_input_files(
        ["samples/front.png", "samples/back.png"]
    )
    button("Scan label").click()
    button("Download PDF").wait_for(timeout=60000)
    print("Denied camera and upload fallback OK")
    page.goto(base + "/#new")
    assert button("Scan label").is_disabled()
    page.get_by_label("Upload package photos").set_input_files("samples/blank.png")
    button("Scan label").click()
    page.get_by_text("No readable text", exact=True).wait_for()
    page.get_by_text("Unverified", exact=True).wait_for()
    assert not button("Download PDF").count()
    print("Empty submit and blank scan OK")
    assert not errors, errors
    browser.close()
