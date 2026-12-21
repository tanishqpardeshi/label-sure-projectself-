"""Run against the built Node UI with Python Playwright and Chromium."""
import json
import os
import socket
import subprocess
import tempfile

from playwright.sync_api import expect, sync_playwright


def stall_once(page, suffix):
    # Shorten only the next deadline, then wait for the actual abort signal.
    page.evaluate("""suffix => {
      const fetch = window.fetch, timeout = AbortSignal.timeout.bind(AbortSignal)
      AbortSignal.timeout = ms => {
        AbortSignal.timeout = timeout
        return timeout(Math.min(ms, 400))
      }
      window.fetch = (url, options) => {
        if (!String(url).endsWith(suffix)) return fetch(url, options)
        window.fetch = fetch
        return new Promise((_, reject) => options.signal.addEventListener(
          'abort', () => reject(options.signal.reason), {once:true}))
      }
    }""", suffix)


def exercise(browser, base):
    page = browser.new_page()
    page.set_default_timeout(7000)
    page.goto(base + "/#complaints")
    page.get_by_role("button", name="Sign in", exact=True).click()
    expect(page.locator("#login-error")).to_contain_text("valid email")
    page.fill("[name=email]", "unknown@example.invalid")
    page.fill("[name=password]", "invalid")
    page.locator("[name=password]").press("Enter")
    expect(page.locator("#login-error")).to_have_text("Email or password is incorrect.")
    page.get_by_text("Demo mode is active.", exact=False).wait_for()
    page.locator(".role-card", has_text="Consumer").click()
    page.locator("[name=product]").wait_for()
    assert page.url.endswith("#complaints")
    page.locator("input[type=file]").first.set_input_files("samples/front.png")
    page.fill("[name=product]", "Package")
    page.fill("[name=issue]", "Check the label")
    page.get_by_text("Package details (optional)").click()
    for name, value in dict(package_type="Retail", category="Food", origin="imported",
                            sales_channel="online").items():
        page.select_option(f"[name={name}]", value)
    page.fill("[name=claimed_exception]", "Check exemption")
    page.check("[name=demo]")
    with page.expect_response(lambda r: r.url.endswith("/api/complaints") and r.request.method == "POST") as receipt:
        page.get_by_text("Scan label & submit").click()
    analysis = receipt.value.json()["analysis_id"]
    ctx = page.request.get(base + "/api/analyses/" + analysis).json()["snapshot"]["context"]
    assert [ctx[k] for k in ("package", "category", "origin", "online", "exception")] == [
        "Retail", "Food", "imported", True, "Check exemption"]
    stall_once(page, "/api/india")
    page.locator("footer a[href='#profile']").click()
    retry = page.get_by_role("button", name="Retry", exact=True)
    page.get_by_text("Loading preferences…").wait_for()
    page.get_by_text("Request timed out.", exact=False).wait_for()
    retry.wait_for()
    page.route("**/api/india", lambda route: route.fulfill(status=204), times=1)
    retry.click()
    page.get_by_text("No preference saved.", exact=False).wait_for()
    page.reload()
    page.get_by_label("Guidance perspective").wait_for()
    page.go_back()
    page.locator("[name=product]").wait_for()
    page.go_forward()
    page.get_by_label("Guidance perspective").wait_for()
    assert page.url.endswith("#profile")
    cookie = page.context.cookies()[0]
    page.get_by_label("Account menu").click()
    page.get_by_text("Sign out", exact=True).click()
    page.locator(".signin-card").wait_for()
    assert page.request.get(base + "/api/me", headers={
        "Cookie": cookie["name"] + "=" + cookie["value"]}).status == 401
    page.locator(".role-card", has_text="MSME").click()
    page.get_by_text("Try sample", exact=True).click()
    page.locator(".rv-hero-card").wait_for()
    assert "#analysis/" in page.url
    assert page.request.get(base + "/api/me").json()["role"] == "msme"
    page.reload()
    page.locator(".rv-box").first.wait_for()
    page.locator(".rv-viewer").evaluate("el => el.scrollIntoView()")
    page.locator('.rv-box[title="Sunfield"]').first.click()
    for _ in range(6):
        page.get_by_label("Zoom in").click()
    page.locator(".rv-viewport").evaluate("el => el.scrollTo(300, 250)")
    page.evaluate("window.scrollTo(0,0)")
    pdf = page.get_by_role("button", name="Download PDF")
    stall_once(page, "/report.pdf")
    pdf.click()
    with page.expect_download() as download:
        page.get_by_text("Retry PDF", exact=True).click()
    assert download.value.path().read_bytes().startswith(b"%PDF-")
    with page.expect_download() as download:
        page.get_by_role("button", name="JSON", exact=True).click()
    report = json.loads(download.value.path().read_bytes())
    assert page.url.endswith("#analysis/" + report["id"])
    assert pdf.evaluate("""el => {
      const b=el.getBoundingClientRect()
      return el.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2))
    }""")
    maker = browser.new_page()
    login = maker.request.post(base+"/api/demo", headers={"X-LabelSure": "1"}, data={"role": "manufacturer"})
    assert login.json()["name"] == "Aarav Mehta"
    assert maker.request.get(base+"/api/analyses/"+report["id"]).status == 404


with tempfile.TemporaryDirectory() as directory, socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = str(sock.getsockname()[1])
    sock.close()
    env = dict(os.environ, PORT=port, LABELSURE_STORAGE="local", NODE_ENV="test",
               LABELSURE_NODE_DATA=directory, ENABLE_DEMO_ACCOUNTS="true", LABELSURE_DEMO="0")
    server = subprocess.Popen(["node", "server.ts"], env=env, stdout=subprocess.PIPE)
    try:
        assert server.stdout.readline()
        with sync_playwright() as pw:
            exercise(pw.chromium.launch(executable_path="/usr/bin/chromium"), "http://127.0.0.1:"+port)
    finally:
        server.terminate()
        server.wait()
