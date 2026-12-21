# Application boundaries

Vite builds the React TypeScript app served by FastAPI on one origin. The browser carries an opaque HttpOnly session cookie. Each protected route checks role and record scope. Demo sign-in is explicitly enabled only for disposable data. See [deployment](DEPLOYMENT.md) for local credentials and optional managed login.

Intake creates a draft, then validates each image. Private storage keeps the original and a normalized display PNG. Submit pins a published synthetic pack. The analysis row doubles as the durable job. The worker claims it by conditional update, checkpoints each panel and fences later writes with a lease token. After five minutes without progress another worker can reclaim the job. Three failed attempts produce a retryable failure. The local launch runs a worker thread. Compose runs a separate process.

[Vision](VISION.md) produces lines and candidate fields. The [engine](ENGINE.md) evaluates only the pinned pack. All findings and evidence references are saved in the same transaction as the completed status. The viewer, JSON and PDF use that snapshot. Accepting a correction creates a new revision referencing the same private images. A linked rescan gets new photos and the version active at submission.

[Operations](OPERATIONS.md) and [specialist workflows](SPECIAL.md) use the same database and worker. Complaint metadata remains in its own record. Nutrition, code comparisons and simulated readings do not modify the screening outcome.

## Node runtime added after the Python checkpoint

The root npm entry point now serves the Node/Express API and updated UI. Its local pilot uses private atomic checkpoints, offline account provisioning and the shared Python vision subprocess adapter; it does not use the Python SQL database. See [Node runtime](NODE_RUNTIME.md) for startup, boundaries and recovery. The Python description above still applies to `demo.sh`/Compose only.
