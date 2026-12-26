"""Run with Python Playwright and Chromium after npm run build."""
import json
import os
import secrets
import socket
import subprocess
import tempfile

from playwright.sync_api import sync_playwright

with tempfile.TemporaryDirectory() as directory, socket.socket() as sock:
    sock.bind(("127.0.0.1", 0))
    port = str(sock.getsockname()[1])
    sock.close()
    base = "http://127.0.0.1:" + port
    env = dict(os.environ, PORT=port, LABELSURE_NODE_DATA=directory,
               LABELSURE_DEMO="0", LABELSURE_STORAGE="local", NODE_ENV="test")
    accounts = []
    for name in ("author", "reviewer"):
        account = dict(email=name+"@test.invalid", password=secrets.token_hex(16), role="maintainer")
        subprocess.run(["node", "scripts/node-account.ts"], env=env, check=True,
                       input=json.dumps(account), text=True)
        accounts.append(account)
    server = subprocess.Popen(["node", "server.ts"], env=env, stdout=subprocess.PIPE)
    try:
        assert server.stdout.readline()
        with sync_playwright() as pw:
            exec_path = os.getenv("CHROMIUM_PATH") or None
            browser = pw.chromium.launch(executable_path=exec_path)
            author, reviewer = [browser.new_page() for _ in accounts]
            for page, account in zip((author, reviewer), accounts, strict=True):
                page.set_default_timeout(5000)
                assert page.request.post(base+"/api/login", data=account,
                                         headers={"X-LabelSure": "1"}).ok
            author.goto(base+"/#/india")
            author.locator("summary", has_text="add a reference note").click()
            author.fill("[name=citation]", "Sample source")
            author.fill("[name=text]", "Browser review fixture")
            author.fill("[name=start]", "2025-01-01")
            author.get_by_text("Record signed note").click()
            author.locator("summary", has_text="Reference history").click()
            assert author.locator("[name=state]").count() == 0
            reviewer.goto(base+"/#/india")
            reviewer.locator("summary", has_text="Reference history").click()
            reviewer.select_option("[name=state]", "accepted")
            reviewer.fill("[name=reason]", "Reviewed fixture")
            reviewer.get_by_text("Record decision").click()
            reviewer.get_by_text("Decision recorded for guidance only.").wait_for()
            author.reload()
            author.locator("summary", has_text="add a reference note").click()
            author.select_option("[name=action]", "replace")
            assert "Sample source" in author.locator("[name=target]").inner_text()
    finally:
        server.terminate()
        server.wait()
