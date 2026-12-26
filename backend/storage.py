"""Only internally generated object keys ever reach this interface."""

import os
from datetime import timedelta
from functools import lru_cache
from io import BytesIO
from pathlib import Path

ROOT = Path(os.getenv("LABELSURE_DATA", "").strip() or ".local").resolve()
ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
REMOTE = os.getenv("MINIO_ENDPOINT", "").strip() or None
BUCKET = os.getenv("MINIO_BUCKET", "").strip() or "labelsure"


def _use_tls() -> bool:
    raw = os.getenv("MINIO_SECURE", "").strip()
    if not raw:
        raw = os.getenv("MINIO_TLS", "").strip() or "true"
    return raw.lower() in ("1", "true", "yes", "on")


@lru_cache
def client():
    from minio import Minio
    from minio.error import S3Error

    c = Minio(
        REMOTE,
        access_key=os.environ["MINIO_ACCESS_KEY"],
        secret_key=os.environ["MINIO_SECRET_KEY"],
        secure=_use_tls(),
    )
    if not c.bucket_exists(BUCKET):
        try:
            c.make_bucket(BUCKET)
        except S3Error as exc:
            # Another LabelSure process may have provisioned our bucket first.
            if exc.code != "BucketAlreadyOwnedByYou" or not c.bucket_exists(BUCKET):
                raise
    return c


def status() -> str:
    """Return non-sensitive object storage availability without exposing endpoints or keys."""
    if not REMOTE:
        return "local"
    try:
        return "minio" if client().bucket_exists(BUCKET) else "unavailable"
    except Exception:
        return "unavailable"


def presigned_get(key: str, expires_seconds: int = 300) -> str | None:
    """Issue a short-lived private URL when backed by MinIO; returns None for local files."""
    if not REMOTE:
        return None
    ttl = max(30, min(int(expires_seconds), 3600))
    return client().presigned_get_object(BUCKET, key, expires=timedelta(seconds=ttl))


def put(key, data):
    if REMOTE:
        client().put_object(BUCKET, key, BytesIO(data), len(data))
    else:
        path = ROOT / "objects" / key
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.write_bytes(data)


def read(key):
    if not REMOTE:
        return (ROOT / "objects" / key).read_bytes()
    response = client().get_object(BUCKET, key)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


def remove(key):
    if REMOTE:
        client().remove_object(BUCKET, key)
    else:
        (ROOT / "objects" / key).unlink(missing_ok=True)


def keys():
    if REMOTE:
        yield from (
            o.object_name for o in client().list_objects(BUCKET, recursive=True)
        )
    else:
        yield from (p.name for p in (ROOT / "objects").glob("*") if p.is_file())
