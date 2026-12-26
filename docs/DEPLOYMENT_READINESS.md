# LabelSure Deployment Readiness

## Verdict: **NOT READY FOR PRODUCTION**

Phase 5.6 verified the complete **isolated local Docker Compose stack** (FastAPI with `/api/users`, `/api/audit`, `/api/privacy` parity, React SPA, dedicated worker, PostgreSQL 16 at `a9f3e2c1b4d8`, private Chainguard MinIO, Tesseract 5.3.0 `eng+hin`, ReportLab PDF, and draft compliance registry/sandbox) on top of merged `main` (`e2efa6d`, PR #4). Do **not** deploy for live regulatory enforcement, public uploads, or commercial compliance certification until every remaining gate below passes.

## Readiness Checklist

| Gate | Current State | Evidence / Blocker |
|---|---|---|
| React UI build, TypeScript checks & ESLint | **PASS (Phase 5.6)** | `npm run check`, `npm run lint`, `npm run build` (`5.13s`) all green; `#users`/`#audit`/`#privacy` verified on FastAPI desktop & `360px` mobile. |
| Node test suite (`http`, `ocr`, `persistence`, `production`, `resilience`, `screening`, `vision`) | **PASS (Phase 5.6)** | **24 / 24 passed** (`screening.test.ts` `33/33`, `0/8` guessed values). |
| Python test suites (`ruff`, `unittest`, `pytest`) | **PASS (Phase 5.6)** | `ruff check backend tests benchmarks` clean, `unittest` **4/4**, `pytest` **243/243** (host `.venv` and Docker `labelsure:test`). |
| Browser E2E suites (`browser_suite`, `pilot_browser`, `review_browser`) & Node `benchmark.py` | **PASS (Phase 5.6)** | All 3 Chromium suites pass; `benchmark.py` `30/30` (`6x5` concurrent, `120/120` peer denials). |
| Confidentiality & secret scan (`tests/node/confidentiality.py`) | **PASS (HEADs)** | **0 matches** in `244` tracked files, `39` built UI files, `1` exported PDF, and `23` raster images (historical commits retain pre-cleanup files; no history rewrite performed). |
| Docker Compose stack & lean production image | **PASS (Phase 5.6)** | `db`, `objects`, `web`, `worker` healthy; `TZ=Asia/Kolkata`; `labelsure:local` copies `docs/LEGAL_REVIEW.csv` only for seeding, omits `tests/`. |
| PostgreSQL 16 migrations & restart persistence | **PASS (local Compose)** | `alembic current` = `a9f3e2c1b4d8 (head)`; reversible `upgrade → downgrade 755cb25bbd57 → upgrade` verified; live privacy deletion confirmed. |
| MinIO private bucket storage & streaming isolation | **PASS (local Compose)** | Chainguard MinIO (`wget` probe) verified via live Prompt 5 E2E, `DELETE /api/privacy/{id}` cleanup, and cross-user `401`/`404` checks. |
| Tesseract `eng+hin` OCR (fixtures & synthetic datasets) | **PASS (synthetic only)** | `samples/` `33/33`, `LabelSure_Synthetic_v1` `269/288 (93.40%, MRP 91.30%, 0 FP)`, independent `LabelSure_Challenge_v2b` `168/175 (96.00%, MRP 92.59%, 0 FP)`, Prompt 5 `Rs. 0.50/g` full E2E pass (literal `₹ 0.50/g` safely `Unverified`). **Real commercial photo corpus (`0/50`) unverified.** |
| ReportLab PDF parity (embedded crops, `₹`, Devanagari) | **PASS (Phase 5.6)** | Prompt 5 PDF (`65,784` B, 5 pages) verified with `pypdf` (`40.00`, `120`, `0.50` present; draft-only `0.33` excluded); Phase 5 mixed PDF (`73,836` B) previously verified. |
| PaddleOCR opt-in runtime (`OCR_ENGINE=paddle` / `hybrid`) | **VERIFIED (CPU synthetic only)** | PP-OCRv4 `en`, `devanagari`, and rec-only `hybrid` (`521–928 MB` RSS, `167/175 = 95.43%` on `Challenge v2b`). Kept opt-in pending real photos. |
| Qualified legal approval of active rule pack | **BLOCKED** | **0 of 45** provisions in `docs/LEGAL_REVIEW.csv` approved (`43` `SOURCE_VERIFIED`, `2` `SOURCE_IDENTIFIED`: `PC-04`, `KL-01`); `13/13` drafts `active=False` in sandbox only; only `DEMO RULES` active. |
| Security hardening (HTTPS ingress, OIDC, TLS DB/MinIO, pen-test) | **PARTIAL** | CSRF/cookie/ownership/RBAC/fail-closed config verified; external TLS, OIDC, rate gateway & audit pending. |
| Monitoring & alerting (OpenTelemetry + SigNoz export) | **NOT VERIFIED** | `opentelemetry-api` installed; collector/exporter unconfigured. |
| Backup & restore rehearsal (PostgreSQL + MinIO) | **NOT VERIFIED** | Must rehearse `pg_dump`/`pg_restore` + bucket snapshot restore before real user data. |
| Physical mobile camera & HTTPS field capture | **NOT VERIFIED** | Headless Chromium / desktop tests only. |
| Dependency deprecation cleanup (`httpx` → `httpx2`) | **PENDING (P3)** | 2 deprecation warnings from `TestClient` and `Authlib`. |

## Safe Demo Boundaries

- `LABELSURE_DEMO=1` enables synthetic demo roles (`manufacturer`, `inspector`, `maintainer`, `consumer`) for isolated local dev/demo only.
- Production mode (`APP_ENV=production`) fails closed at startup if `LABELSURE_DEMO=1`, `COOKIE_SECURE=false`, non-PostgreSQL `DATABASE_URL`, missing `MINIO_ENDPOINT`, short `SESSION_SECRET`, or non-HTTPS origins.
- `DEMO RULES — illustrative checks only` watermark and preliminary screening disclaimer remain permanently displayed.
- Zero external paid services, Gemini keys, Firebase, or Supabase dependencies are required.
