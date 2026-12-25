# LabelSure · From Package Label to Proof

Packaged-commodity label verification and evidence-linked screening prototype.

LabelSure reads multiple photos of one package, links declarations to printed regions, and saves an inspection report. The bundled checks are synthetic. **Use sample data only in the shared demo.** Anyone with access to that demo can switch among its four pre-provisioned identities.

## Run locally

From this directory run `docker compose up --build` with Docker Compose 2.20+ and open http://127.0.0.1:3000. See [deployment](docs/DEPLOYMENT.md) for service profiles, operator accounts, password recovery and backup. For a fresh database stop with `docker compose down` and run `docker compose -p labelsure-fresh up --build`. This preserves existing volumes.

Alternatively use Linux, Python 3.12 with venv and pip, Node 24 with npm, Tesseract 5 and fonts-noto-core. Run `bash demo.sh`. First launch downloads locked packages. English and Hindi OCR models are included. The script stores data in .local/demo. Stop with Ctrl+C. To reset, move that directory to a private backup location before relaunching.

## Two-minute walkthrough

1. Select **Manufacturer** and **Run sample analysis**. The worker reads the two included chips panels. Open Positive net quantity and choose Show evidence to locate 120 g. Open Positive MRP to inspect ₹40.00 on the other panel.
2. Download PDF and JSON. Check the same ID, demo version and three outcomes. Refresh to reopen the saved result.
3. Choose New analysis. Upload samples/zero.png alone. A clear zero fails the demo quantity check. Missing evidence keeps the review flag visible. Add samples/conflict.png alongside front.png and back.png in a separate scan to see competing prices.
4. Assign a report to the demo inspector and propose a correction with an evidence region. Switch to Inspector and decide the proposal in Review. Compare the linked revision with its original export.
5. Switch to Maintainer. Create a draft, edit a threshold, validate the fixtures and publish with a note. Return as Manufacturer. The saved report keeps its version. A new scan uses the new version.

## Engineering checks

With the project's Python environment activated, run these commands from the root. The browser suite needs a running demo, Chromium and Playwright for Python. It writes synthetic inspections, so use a disposable demo.

```sh
python -m pip install -r requirements.txt
alembic upgrade head
alembic check
python -m pytest -q
ruff check backend tests
(cd frontend && npm ci && npm run lint && npm run build)
python benchmark.py
python tests/smoke.py
python tests/browser.py
```

See [test report](TEST_REPORT.md), [tracker](docs/FEATURE_TRACKER.md), [handoff](docs/HANDOFF.md), [architecture](docs/ARCHITECTURE.md), [decisions](DECISIONS.md) and [known issues](docs/KNOWN_ISSUES.md).

Preliminary screening of selected label declarations only. This report does not certify compliance, provide legal advice, impose penalties or replace an authorised review.

## India rules and complaints

Open **India rules** from any stakeholder workspace to select a perspective, package type, category, jurisdiction and sales channel. The 45 draft definitions include citations, evidence and review prompts. See [catalogue verification](docs/CATALOG.md), [UI screenshots](docs/screens/) and [complaint routing](docs/SPECIAL.md).

For the five-day pilot, follow [release milestones](docs/FIVE_DAY_RELEASE.md). From a provisioned development checkout, activate the Python environment and run `scripts/check-release.sh` to verify a clean local database, Python tests, frontend lint and build.

## Updated Node/Express application

The root npm entry point serves the newer UI with the Node API. See [Node runtime setup and verified limits](docs/NODE_RUNTIME.md). Install root dependencies with `npm ci`, provision Python dependencies in `.venv`, then `npm run build`. `LABELSURE_DEMO=1 NODE_ENV=production npm start` enables synthetic demo accounts explicitly. Normal startup disables demo role switching and requires operator-provisioned password accounts. Node and Python deployments have separate storage; the older Python test results above do not certify Node behavior.
