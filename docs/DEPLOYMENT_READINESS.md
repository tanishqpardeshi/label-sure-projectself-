# LabelSure Deployment Readiness

## Verdict: **NOT READY FOR PRODUCTION**

This repository is suitable for **isolated local development, architecture evaluation, and clearly labelled demo previews** only. Do **not** deploy for live regulatory enforcement, public uploads, or commercial compliance certification until every gate below passes.

## Readiness Checklist

| Gate | Current State | Evidence / Blocker |
|---|---|---|
| React UI build, TypeScript checks & ESLint | **PASS (local preview)** | Verified in `docs/TEST_RESULTS.md`. |
| Centralized runtime config & fail-closed prod validation | **PASS (unit-tested)** | `backend/config.py` + `tests/test_engine_candidates.py`. |
| Honest OCR unavailable state (no silent sample fallback) | **PASS (code + unit test)** | `server/ocr.ts` rejects normal uploads when real OCR is absent. |
| Real OCR execution (Tesseract / PaddleOCR) on unseen photos | **NOT VERIFIED** | Blocked by missing Python/OCR binaries in AI Studio preview. |
| PostgreSQL persistence, Alembic migrations & restart test | **NOT VERIFIED** | Run `docker compose up --build` + `tests/smoke.py`. |
| MinIO private bucket storage & presigned access test | **NOT VERIFIED** | Live MinIO acceptance pending. |
| ReportLab PDF parity (embedded crops + Devanagari glyphs) | **NOT VERIFIED** | Preview uses ASCII pure-Node PDF 1.4 fallback only. |
| Qualified legal approval of active rule pack | **BLOCKED** | 0 of 45 provisions in `docs/LEGAL_REVIEW.csv` approved; only `DEMO RULES` active. |
| Security hardening (HTTPS ingress, OIDC, rate limits, pen-test) | **PARTIAL** | CSRF/cookie/ownership checks exist; external security audit pending. |
| Monitoring & alerting (OpenTelemetry + SigNoz export) | **NOT VERIFIED** | `opentelemetry-api` listed in `requirements.txt`; collector/exporter unconfigured. |
| Backup & restore rehearsal (PostgreSQL + MinIO) | **NOT VERIFIED** | Must rehearse recovery before storing real user records. |
| Physical mobile camera & HTTPS capture test | **NOT VERIFIED** | Headless/desktop tests only. |

## Safe Demo Boundaries (Current Preview)

- `LABELSURE_DEMO=1` enables synthetic demo roles (`manufacturer`, `inspector`, `maintainer`, `consumer`) on sample fixtures only.
- `POST /api/sample` is explicitly labelled demo-only and adds a visible notice when sample fixture recognition runs.
- `DEMO RULES — illustrative checks only` watermark and preliminary screening disclaimer remain permanently displayed.
- Zero external paid services, Gemini keys, Firebase, or Supabase dependencies are required.
