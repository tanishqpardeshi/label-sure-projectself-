# Operating LabelSure

## Private demo

Docker Compose v2.20+ and a working Docker daemon are required for this path. Run `docker compose up --build` from the project root. Open http://127.0.0.1:3000. Compose starts one web process and one worker with a private SQLite database and image store in the shared `data` volume. The web container runs Alembic migrations before accepting jobs. `docker compose down` retains the volume. For a fresh demo use a new project name such as `docker compose -p labelsure-clean up --build` after stopping the old service. Keep demo accounts on an isolated machine with synthetic data. Anyone who can reach this mode can enter any demo role.

The app's Python modules read process environment variables. Compose takes substitutions from `.env`. Shell users must export their own settings. Keep secrets off the command line and outside the source directory. Use `.env.example` only as a guide.

### PostgreSQL and object storage

For an isolated test with external services, copy `.env.example` to a private `.env`. Uncomment the services section and supply independent random values for the database password, object-store user and password. For example, generate each value separately with `openssl rand -hex 16`. Preserve the variable references for the URL and access keys. Validate using `docker compose --profile services config --quiet`, then run `docker compose --profile services up --build`. Verify that the readiness page reports MinIO and that the database contains the migration revision. The profile uses a separate database and bucket and does not import SQLite data. Bindings for PostgreSQL and MinIO stay inside Docker. The sample uses a trusted private test network, cleartext internal transport and MinIO bootstrap credentials. Do not reuse these settings for a shared installation.

## Provisioning and recovery

Run the following in an authorised shell with the correct storage environment. Inside Compose, prefix the Python command with `docker compose exec web`. System account auditing should identify the operator. Application audit entries record the action and target.

```sh
python -m backend.admin init
python -m backend.admin create owner@example.org manufacturer 'Local owner'
python -m backend.admin reset owner@example.org
python -m backend.admin disable owner@example.org
```

Supported roles are manufacturer, inspector, maintainer and consumer. The local password prompt accepts 12–1024 characters. Verify identity out-of-band before recovery. Reset and disable revoke sessions and partner keys. Reset leaves a disabled account disabled. OIDC-only accounts require `create EMAIL ROLE NAME --subject PROVIDER_SUB` and the exact HTTPS `OIDC_ISSUER`. Use the issuer's recovery workflow. OIDC requires a registered HTTPS redirect ending in `/api/oidc/callback`, client ID, client secret, and a random `SESSION_SECRET` at least 32 characters long. Confirm subject binding, expiration, denial and logout against an authorised provider before enabling.

## Offline backup and retention

Stop writers and wait for the worker to exit. On a host using the default SQLite database and filesystem objects, activate the project environment, set `LABELSURE_DATA` to the data directory and run the following against trusted paths.

```sh
python -m backend.admin backup backups/checkpoint-01
python -m backend.admin restore backups/checkpoint-01 recovered-01
LABELSURE_DATA=recovered-01 python -m backend.admin init
python -m pytest -q tests/test_engine_admin.py
```

The destination must be new. The backup includes SQLite, referenced originals, display panels and a SHA-256 checksum manifest. Protect and encrypt the entire directory, including the manifest. Checksums detect corruption and do not authenticate backup provenance. Restore checks the database, foreign keys and files, then clears sessions and partner credentials. Recheck a saved report, its PDF and the worker before switching over. Retain the previous directory until recovery is verified. Use a separate encrypted volume or a controlled volume snapshot for a container installation.

For PostgreSQL and MinIO, freeze writes and capture a matching `pg_dump --format=custom` and private versioned object snapshot. Restore with `pg_restore` to an empty database plus a new bucket. Invalidate all sessions and partner grants, validate image references and test exports before cutover. This procedure requires an infrastructure recovery drill.

```sh
python -m backend.admin purge --days 90
python -m backend.admin delete ANALYSIS_ID
```

Both commands preview eligible records. Append `--apply` only after confirming legal holds, retention policy and the selected store. The age is an example based on last update. The tool protects active jobs and ancestors of retained revisions. It deletes selected analyses with their dependent records, prunes batch rows and removes unreferenced originals and display panels after commit. Audit history remains. If storage deletion fails, reconcile remaining private objects against database keys before retrying disposal. Expire backups, unrelated feedback, unlinked objects and account records under a separate approved policy.

## Shared deployment requirements

Use fresh private volumes, `LABELSURE_DEMO=0`, `COOKIE_SECURE=true`, an exact HTTPS `APP_ORIGIN`, a controlled TLS gateway with request limits and rate limiting, and an authenticated managed database URL using `sslmode=verify-full`. Use TLS for object storage, a dedicated private bucket, least-privilege credentials, encryption at rest and lifecycle controls. Store secrets with your deployment's secret manager. Prevent the proxy from logging query strings, label data, cookies and tokens. Run migrations as one release step before scaling. Container image security review and integration tests remain necessary.

Probe `/health` for a successful database response and worker status `online`. Configure the service monitor to alert on repeated failures or a missing heartbeat. Compose health checks surface these conditions locally. Track request failures using `X-Trace-Id` and the worker's technical references. An external alert receiver, remote identity provider, public dashboards, live telemetry, reviewed legal pack and live hardware remain unverified or disabled. This prototype provides no certification.

### Profile acceptance check

After starting the isolated services demo, run the following from the project root. It streams the checked-in probe into the web container, which already has the required private environment and dependencies. It creates one synthetic two-panel analysis, waits for the separate worker, checks the PostgreSQL migration revision, compares both MinIO display objects with their authorised downloads, and checks the saved JSON and PDF.

```sh
docker compose --profile services exec -T web python - < tests/service_profile.py
```
