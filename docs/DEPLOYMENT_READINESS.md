# LabelSure Deployment Readiness

## Verdict: **NOT READY FOR PRODUCTION**

Phase 3 verified the complete **isolated local Docker Compose stack** (FastAPI, React SPA, dedicated worker, PostgreSQL 16, private Chainguard MinIO, Tesseract 5.3.0 `eng+hin`, ReportLab PDF). Do **not** deploy for live regulatory enforcement, public uploads, or commercial compliance certification until every remaining gate below passes.

## Readiness Checklist

| Gate | Current State | Evidence / Blocker |
|---|---|---|
| React UI build, TypeScript checks & ESLint | **PASS (Phase 3)** | `npm ci`, `npm run check`, `npm run lint`, `npm run build` all green. |
| Node test suite (`http`, `ocr`, `persistence`, `production`, `resilience`, `screening`, `vision`) | **PASS (Phase 3)** | **24 / 24 passed**. |
| Python test suites (`ruff`, `unittest`, `pytest`) | **PASS (Phase 3)** | `ruff` clean, `unittest` **4/4**, `pytest` **161/161** (host `.venv` and Docker `labelsure:test`). |
| Docker Compose stack & lean production image | **PASS (Phase 3)** | `db`, `objects`, `web`, `worker` healthy; `labelsure:local` omits `tests/`; isolated `test` profile runs suites. |
| PostgreSQL 16 migrations & restart persistence | **PASS (local Compose)** | `alembic check` clean (`755cb25bbd57`); verified across `web` and `db`/`objects` restarts. |
| MinIO private bucket storage & streaming isolation | **PASS (local Compose)** | Chainguard MinIO (`wget` probe) verified via `tests/service_profile.py`, restart test, and cross-user `401`/`404` checks. |
| Tesseract `eng+hin` OCR (fixtures & unseen synthetic labels) | **PASS (synthetic only)** | `32/33` fixture suite, `21/23` 5-product unseen synthetic suite (0 false Pass). **Real commercial photo corpus unverified.** |
| ReportLab PDF parity (embedded crops, `₹`, Devanagari) | **PASS (Phase 3)** | `73,449` bytes, 5 pages, 4 crops, `₹` + Devanagari verified with `pypdf`; no internal Docker hostnames. |
| Desktop (`1440×900`) & mobile (`360×800`) Playwright UI | **PASS (Phase 3)** | Zero console errors, zero horizontal overflow, healthy readiness badges green. |
| PaddleOCR opt-in runtime (`OCR_ENGINE=paddle`) | **NOT VERIFIED** | `numpy<2` wheel dry-run OK; `PADDLE_MODEL_DIR` models not staged and `protobuf` runtime untested. |
| Qualified legal approval of active rule pack | **BLOCKED** | **0 of 45** provisions in `docs/LEGAL_REVIEW.csv` approved; only `DEMO RULES` active. |
| Security hardening (HTTPS ingress, OIDC, TLS DB/MinIO, pen-test) | **PARTIAL** | CSRF/cookie/ownership/fail-closed config verified; external TLS, OIDC, rate gateway & audit pending. |
| Monitoring & alerting (OpenTelemetry + SigNoz export) | **NOT VERIFIED** | `opentelemetry-api` installed; collector/exporter unconfigured. |
| Backup & restore rehearsal (PostgreSQL + MinIO) | **NOT VERIFIED** | Must rehearse `pg_dump`/`pg_restore` + bucket snapshot restore before real user data. |
| Physical mobile camera & HTTPS field capture | **NOT VERIFIED** | Headless Chromium / desktop tests only. |
| Dependency deprecation cleanup (`httpx` → `httpx2`) | **PENDING (P3)** | 2 deprecation warnings from `TestClient` and `Authlib`. |

## Safe Demo Boundaries

- `LABELSURE_DEMO=1` enables synthetic demo roles (`manufacturer`, `inspector`, `maintainer`, `consumer`) for isolated local dev/demo only.
- Production mode (`APP_ENV=production`) fails closed at startup if `LABELSURE_DEMO=1`, `COOKIE_SECURE=false`, non-PostgreSQL `DATABASE_URL`, missing `MINIO_ENDPOINT`, short `SESSION_SECRET`, or non-HTTPS origins.
- `DEMO RULES — illustrative checks only` watermark and preliminary screening disclaimer remain permanently displayed.
- Zero external paid services, Gemini keys, Firebase, or Supabase dependencies are required.
