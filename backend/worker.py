"""Durable database queue with per-panel checkpoints and a fenced worker lease."""

import json
import logging
import threading
import time
from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session

from . import core, engine, operations, storage, vision
from .models import (
    Analysis,
    EvidenceRegion,
    ExtractedField,
    Heartbeat,
    OCRResult,
    Report,
    RuleResult,
    RuleSetVersion,
    now,
    uid,
)

log = logging.getLogger(__name__)


def complete(s, a, snapshot):
    s.flush()
    a.snapshot = snapshot
    a.status = "completed"
    a.stage = "Report ready"
    a.outcome = snapshot["outcome"]
    a.needs_review = snapshot["needs_review"]
    a.lease = None
    a.error = ""
    for f in snapshot["fields"]:
        s.add(ExtractedField(analysis_id=a.id, data=f))
    for c in snapshot["checks"]:
        s.add(RuleResult(analysis_id=a.id, version=a.version, data=c))
    s.add(
        Report(
            analysis_id=a.id,
            digest=core.digest(json.dumps(snapshot, sort_keys=True)),
            export_ref=f"/api/analyses/{a.id}/report.json",
        )
    )
    s.flush()
    operations.batch_finished(s, a)


def claim(s):
    stale = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    eligible = or_(
        Analysis.status == "queued",
        (Analysis.status == "processing") & (Analysis.updated_at < stale),
    )
    aid = s.scalar(
        select(Analysis.id).where(eligible).order_by(Analysis.created_at).limit(1)
    )
    if not aid:
        return
    token = uid()
    if s.execute(
        update(Analysis)
        .where(Analysis.id == aid, eligible)
        .values(
            status="processing",
            lease=token,
            stage="Preparing images",
            attempts=Analysis.attempts + 1,
        )
    ).rowcount:
        s.commit()
        return aid, token


def fence(s, aid, token, stage):
    if not s.execute(
        update(Analysis)
        .where(Analysis.id == aid, Analysis.lease == token)
        .values(stage=stage, updated_at=now())
    ).rowcount:
        raise RuntimeError("Expired lease")


def run(s, aid, token):
    a = s.get(Analysis, aid)
    if a.attempts > 3:
        raise TimeoutError()
    photos = core.assets(s, a)
    results = []
    notices = []
    fingerprints = []
    from . import vision_multi

    for n, img in enumerate(photos, 1):
        fence(s, aid, token, f"Reading panel {n} of {len(photos)}")
        img.status = "processing"
        s.commit()
        png_bytes = storage.read(img.storage_key + ".png")
        try:
            fp = vision_multi.image_fingerprint(png_bytes)
        except Exception:
            fp = {}
        fingerprints.append({"id": img.id, "panel": img.panel, **fp})
        row = s.scalar(select(OCRResult).filter_by(image_id=img.id))
        if not row:
            result = vision.recognize(png_bytes, img.id, img.info)
            fence(s, aid, token, "Saving text regions")
            row = OCRResult(image_id=img.id, data=result)
            s.add(row)
            for r in result["lines"]:
                s.add(EvidenceRegion(id=r["id"], image_id=img.id, data=r))
        if img.info.get("crop"):
            notices.append(
                f"{img.panel} uses a selected crop. Check coverage before relying on a reading."
            )
        if not row.data["lines"]:
            notices.append(
                f"No readable text on {img.panel}. Retake in even light with the label in focus."
            )
        quality = row.data.get("quality") or {}
        for msg in quality.get("feedback") or []:
            notices.append(f"{img.panel}: {msg}")
        for warn in row.data.get("warnings") or []:
            notices.append(warn)
        results.append(row.data)
        img.status = "completed"
        s.commit()
    fence(s, aid, token, "Extracting fields")
    s.commit()
    regions = [line for r in results for line in r["lines"]]
    try:
        fields = vision.extract(results)
    except Exception as exc:
        # A missing panel may conceal contradictory declarations. Preserve all
        # OCR, but do not treat partial extraction as reliable evidence.
        ref = uid()[:10]
        log.error("Field extraction failure %s %s", ref, type(exc).__name__)
        notices.append(
            f"Field extraction failed. Inspect the original text or rescan. Reference {ref}."
        )
        fields = []
    # evaluate independently validates every region confidence, even on parser failure.
    if any("conflict" in f.get("issue", "").lower() for f in fields):
        notices.append(
            "Conflicting values detected. Check that all photos show the same product."
        )
    multi_panel = vision_multi.analyze_panel_set(fingerprints, fields, results)
    for msg in multi_panel.get("notices") or []:
        if msg not in notices:
            notices.append(msg)
    notices = list(dict.fromkeys(notices))
    pack = s.get(RuleSetVersion, a.version).pack
    fence(s, aid, token, "Matching checks")
    s.commit()
    decision = engine.evaluate(pack, fields, a.context, regions)
    fence(s, aid, token, "Building report")
    snapshot = dict(
        **decision,
        id=a.id,
        name=a.name,
        created_at=a.created_at,
        completed_at=now(),
        version=a.version,
        mode="demo",
        context=a.context,
        pack=pack,
        images=[core.image_data(i) for i in photos],
        fields=fields,
        regions=regions,
        codes=vision.compare(results, fields),
        engines=[r["engine"] for r in results],
        notices=notices,
        multi_panel=multi_panel,
        image_quality={r["image_id"]: r.get("quality") for r in results if r.get("quality")},
        parent_id=a.parent_id,
        revision=None,
    )
    snapshot.update(watermark=engine.WATERMARK, disclaimer=engine.DISCLAIMER)
    from .india import guide

    snapshot["india"] = guide(a.context, fields)
    complete(s, a, snapshot)
    s.commit()


def once():
    with Session(core.database, expire_on_commit=False) as s:
        job = claim(s)
        if not job:
            return False
        try:
            run(s, *job)
        except Exception as e:
            s.rollback()
            ref = uid()[:10]
            log.error("Processing error %s %s", ref, type(e).__name__)
            a = s.scalar(
                select(Analysis).filter_by(id=job[0], lease=job[1]).with_for_update()
            )
            if a:
                a.lease = None
                if a.attempts >= 3:
                    a.status = "failed"
                    a.stage = "Processing interrupted"
                    a.error = f"Could not complete OCR or evaluation. Retry or contact a maintainer with reference {ref}."
                    for i in core.assets(s, a):
                        if i.status == "processing":
                            i.status = "failed"
                    operations.batch_finished(s, a)
                else:
                    a.status = "queued"
                    a.stage = "Retrying processing"
                s.commit()
        return True


def loop(stop=None):
    stop = stop or threading.Event()
    beat = 0
    while not stop.is_set():
        try:
            if time.monotonic() > beat:
                with Session(core.database) as s:
                    s.merge(Heartbeat(id="worker", updated_at=now()))
                    s.commit()
                beat = time.monotonic() + 10
            if not once():
                stop.wait(0.45)
        except Exception as e:
            log.error("Worker unavailable %s", type(e).__name__)
            stop.wait(2)


if __name__ == "__main__":
    loop()
