# API contract

FastAPI exposes the runnable schema at [/openapi.json](/openapi.json) and interactive documentation at /docs. The browser client lives in frontend/src/api.ts. The release uses one origin. All browser mutations send `X-LabelSure: 1` and a matching Origin when present. A login returns the account and an HttpOnly session. Never share a cookie or sandbox token.

1. POST /api/login with email and password, or POST /api/demo with a preconfigured role on the demo server. GET /api/me returns the principal. POST /api/logout revokes the session.
2. POST /api/analyses with a name and context. POST multipart file, panel, clockwise rotation and optional JSON crop to /api/analyses/{id}/images. DELETE the image by appending /{image_id} before submit.
3. POST /api/analyses/{id}/submit with `{"mode":"demo"}`. Repeat on the same analysis to recover after a lost response. Poll GET /api/analyses/{id}. Only completed records have a report. GET /api/analyses uses q, status, review, page starting at 1 and limit up to 100. POST /retry or /rescan under the analysis as appropriate.
4. GET report.json and report.pdf under the same analysis path. GET /api/images/{image_id} returns a private display panel. POST /assign or /flags under a completed analysis, then /flags/{flag_id}/decide as an authorised inspector.
5. Maintainers use /api/rules and the versioned validate and publish operations. Fetch the latest digest before editing. Other roles receive 403.

Error detail accompanies 401 for expired sessions, 403 for insufficient privileges, 404 for inaccessible records, 409 for conflicting state, 422 for invalid submissions and 503 for recoverable PDF failure. A server failure includes a trace reference. See [sandbox contract](OPERATIONS.md) for quotas and partner headers.
