# Local verification report

| Command or check | Evidence |
|---|---|
| `python -m pytest -q --tb=short` | 145 passed, 0 failed, 0 skipped. Two dependency deprecation warnings. Tests include real OCR, deterministic rules, role isolation, publication during a queued job, accepted correction history, duplicate submission, outage, PDF failure, concurrent jobs, batches, partners, complaints, simulator and backup recovery |
| `alembic upgrade head` and `alembic check` | Initial SQLite migration applied. No new upgrade operations detected |
| `ruff check backend tests` | Passed |
| `npm run build` and `npm run lint` in frontend | TypeScript, Vite and ESLint passed |
| `python tests/browser.py` | Chromium passed keyboard login, sample and reload, selected evidence and zoom, PDF download, two synthetic camera panels and fallback after denied permission. No horizontal overflow detected at 360, 768 and 1440 px on login, workspace, report and intake |
| `python benchmark.py` | 30/30 synthetic runs completed. See [raw timings](docs/benchmark.json) and [per-field results](docs/VISION.md) |
| `docker compose config --quiet` and fresh two-container smoke | Local port 3311 override. Web plus separate worker, SQLite volume, Tesseract 5.3. Three demo passes, reopened matching JSON and PDF with the same identifier via `BASE_URL=http://127.0.0.1:3311 python tests/smoke.py` |

The first build encountered certificate trust and disk capacity limits. The Cloud build used a temporary Dockerfile mounting the system CA bundle as a BuildKit secret for npm and pip. Updated the project Dockerfile to copy the application in one layer. The browser's initial denial simulation returned a rejected promise while registering the stub. Wrapping the assignment in a function allowed testing the actual fallback.

## Benchmark interpretation

AMD EPYC 7763 with two CPU quota, Python 3.12.14, local FastAPI TestClient, SQLite, local files and Tesseract 5.5. Six synthetic cases repeated five times. The 95th percentile was 95.65 ms for 60 uploads, 1,782.69 ms for submission through synchronous worker completion and 38.21 ms for saved detail including the report. These exclude external transfer, production queue delay and browser rendering. Among 33 distinct labelled fields, 32 matched. The missed quantity on crackers.jpg remained unresolved. The sample is development data and cannot estimate field accuracy. No reviewed-rule fixtures, real phone, calibrated instrument, enterprise identity or live partner was tested. See [open risks](docs/KNOWN_ISSUES.md).

Both Compose services became healthy and passed a second smoke test after fixing the internal worker probe. The subsequent field parser fallback and stale-lease recovery tests passed in the local Python suite. The updated cloud app passed tests/smoke.py. The container image predates the final parser fallback. Rebuild it from source before reuse.
