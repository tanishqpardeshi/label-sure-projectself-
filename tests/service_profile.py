"""Verify a disposable PostgreSQL/MinIO deployment using its actual credentials.

Run with PYTHONPATH=. from the repository, with the same database, bucket
and demo settings as the server. BASE_URL selects the running demo.
"""

import os
from io import BytesIO

import httpx
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import core, storage
from backend.models import ImageAsset


def verify():
    if (
        core.database.dialect.name != "postgresql"
        or not storage.REMOTE
        or not core.DEMO
    ):
        raise SystemExit("Use a disposable PostgreSQL and MinIO demo deployment.")
    with core.database.connect() as conn:
        revision = MigrationContext.configure(conn).get_current_revision()
        assert (
            revision
            == ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
        )
    with httpx.Client(
        base_url=os.getenv("BASE_URL", "http://127.0.0.1:3000"),
        headers={"X-LabelSure": "1"},
        timeout=20,
    ) as client:
        import time

        client.post("/api/demo", json={"role": "manufacturer"}).raise_for_status()
        aid = client.post("/api/sample").raise_for_status().json()["id"]
        path = "/api/analyses/" + aid
        for _ in range(120):
            job = client.get(path).raise_for_status().json()
            if job["status"] in {"failed", "completed"}:
                break
            time.sleep(0.5)
        assert job["status"] == "completed", job["stage"]
        snapshot = client.get(path + "/report.json").raise_for_status().json()
        assert snapshot == job["snapshot"] and snapshot["counts"]["Pass"] == 3
        with Session(core.database) as s:
            images = list(s.scalars(select(ImageAsset).filter_by(analysis_id=aid)))
            assert len(images) == 2
            for img in images:
                assert (
                    storage.client().stat_object(storage.BUCKET, img.storage_key).size
                    == img.size_bytes
                )
                assert (
                    storage.read(img.storage_key + ".png")
                    == client.get("/api/images/" + img.id).raise_for_status().content
                )
        report = PdfReader(
            BytesIO(client.get(path + "/report.pdf").raise_for_status().content)
        )
        assert aid in " ".join(page.extract_text() for page in report.pages)
    print(
        "PostgreSQL migration, two original objects, private displays and immutable reports verified."
    )


if __name__ == "__main__":
    verify()
