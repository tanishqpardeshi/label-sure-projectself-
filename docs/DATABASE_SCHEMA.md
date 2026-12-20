# Storage and ownership

The schema is defined in [models.py](../backend/models.py) and [Alembic revisions](../migrations/versions/). Run `alembic upgrade head` and `alembic check` against an isolated database. SQLite enables foreign keys and WAL. PostgreSQL uses the same ORM models.

- Users own analyses and login sessions. Inspector assignment permits explicit access. Session IDs in the database are digests. A parent analysis links a rescan or accepted correction.
- Each image asset has one private object key for raw bytes and a .png display companion. OCR results and regions reference that asset. Region IDs in JSON snapshots support multiple candidate links.
- Rule sets have one published version through a partial unique index. Definitions hold each published rule. Rule results store the pinned version and evaluated inputs. Extracted fields preserve raw and normalized values.
- Analyses hold the immutable application snapshot. Reports record its digest and authorized export path. PDFs render on request. Review flags store proposals, decisions and revision IDs. Audit events record sensitive changes. Immutability is enforced by application routes, without database-level tamper resistance.
- Records store typed application data including notifications, batch rows, sandbox grants, complaints, triage and simulated readings. A unique key supports deduplication. Heartbeat stores worker liveness.

See [operating instructions](DEPLOYMENT.md) before deletion or backup. Object writes are outside SQL transactions. Reconcile orphaned objects after interrupted uploads.
