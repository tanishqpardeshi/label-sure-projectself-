"""Phase 6.3 regression tests: visual annotation API auth/persistence, frozen test isolation,
origin/evidence gating, OCR experimental flags, engine disagreement ranking, and synthetic v3."""

from __future__ import annotations

import json
import os
from pathlib import Path

from backend import dataset_api
from benchmarks.engine_disagreement import score_review_priority
from benchmarks.generate_declarations_v3 import generate as generate_v3


def _setup_open_pilot(tmp_path: Path, monkeypatch) -> Path:
    open_root = tmp_path / "open_datasets"
    img_dir = open_root / "openfoodfacts_images" / "images" / "8901000000001"
    img_dir.mkdir(parents=True, exist_ok=True)
    img_file = img_dir / "1_full.jpg"
    img_file.write_bytes(b"\xff\xd8\xff\xe0TESTJPEG\xff\xd9")

    repo_root = Path(__file__).resolve().parent.parent
    try:
        rel_path = str(img_file.relative_to(repo_root))
    except ValueError:
        rel_path = str(img_file)

    manifest = {
        "entries": [
            {
                "image_id": "off-8901000000001-1",
                "barcode": "8901000000001",
                "split": "dev",
                "frozen": False,
                "exclude_from_tuning": False,
                "modality": "public_web_images",
                "local_path": rel_path,
            },
            {
                "image_id": "off-8901000000009-1",
                "barcode": "8901000000009",
                "split": "test",
                "frozen": True,
                "exclude_from_tuning": True,
                "modality": "public_web_images",
                "local_path": rel_path,
            },
        ]
    }
    preanns = [
        {
            "image_id": "off-8901000000001-1",
            "raw_text": "MRP Rs 45.00",
            "lines": [{"id": "l1", "text": "MRP Rs 45.00", "confidence": 0.62, "bbox": [0.1, 0.1, 0.3, 0.05]}],
            "extracted_fields": [{"key": "mrp", "value": "45.00"}],
            "script": "en",
            "quality": {"width": 1000, "height": 800, "quality_score": 0.9, "issues": []},
        }
    ]
    (open_root / "_eval_manifest_v1.json").write_text(json.dumps(manifest), encoding="utf-8")
    (open_root / "_preannotations_pending_review.json").write_text(json.dumps(preanns), encoding="utf-8")
    monkeypatch.setattr(dataset_api, "_OPEN_DATASETS_ROOT", open_root)
    return open_root


def test_review_api_auth_persistence_confirmed_missing_and_frozen_guard(client, login, tmp_path: Path, monkeypatch) -> None:
    _setup_open_pilot(tmp_path, monkeypatch)

    # Unauthenticated blocked.
    assert client.get("/api/dataset/records").status_code == 401
    assert client.get("/api/dataset/records/off-8901000000001-1/image?source=open_pilot").status_code == 401
    assert client.get("/api/dataset/review/export").status_code == 401

    # Non-maintainer roles blocked.
    for role in ("manufacturer", "inspector", "consumer"):
        login(role)
        assert client.get("/api/dataset/records").status_code == 403
        assert client.put("/api/dataset/review/off-8901000000001-1", json={"verification_status": "VERIFIED_BY_HUMAN"}).status_code == 403

    # Maintainer allowed.
    login("maintainer")
    listing = client.get("/api/dataset/records?source=open_pilot")
    assert listing.status_code == 200
    body = listing.json()
    assert body["summary"]["total"] == 2
    assert body["summary"]["frozen"] == 1
    dev_rec = next(r for r in body["records"] if r["record_id"] == "off-8901000000001-1")
    assert dev_rec["origin_context"] == "UNKNOWN"
    assert dev_rec["barcode_registration"]["is_country_of_origin_proof"] is False
    assert "local_path" not in dev_rec

    # Private image stream enforces Cache-Control: private, no-store & nosniff.
    img_resp = client.get("/api/dataset/records/off-8901000000001-1/image?source=open_pilot")
    assert img_resp.status_code == 200
    assert img_resp.headers.get("cache-control") == "private, no-store"
    assert img_resp.headers.get("x-content-type-options") == "nosniff"

    # CONFIRMED_MISSING rejected without complete_panel_coverage + VERIFIED_BY_HUMAN.
    bad_cm = client.put(
        "/api/dataset/review/off-8901000000001-1",
        json={
            "field_states": {"fssai_license": "CONFIRMED_MISSING"},
            "complete_panel_coverage": False,
            "verification_status": "PENDING_HUMAN_VERIFICATION",
        },
    )
    assert bad_cm.status_code == 422

    # Valid review save persists cleanly.
    ok_save = client.put(
        "/api/dataset/review/off-8901000000001-1",
        json={
            "edited_transcript": "MRP Rs. 45.00\nMade in India",
            "origin_context": "DOMESTIC_CONFIRMED",
            "field_states": {"mrp": "DETECTED", "fssai_license": "CONFIRMED_MISSING"},
            "complete_panel_coverage": True,
            "verification_status": "VERIFIED_BY_HUMAN",
            "notes": "Verified full back panel.",
        },
    )
    assert ok_save.status_code == 200
    assert ok_save.json()["verification_status"] == "VERIFIED_BY_HUMAN"

    # Frozen test record strictly protected (409).
    frozen_try = client.put(
        "/api/dataset/review/off-8901000000009-1",
        json={"verification_status": "VERIFIED_BY_HUMAN"},
    )
    assert frozen_try.status_code == 409

    # Export reflects saved review without exposing local paths or image bytes.
    exported = client.get("/api/dataset/review/export")
    assert exported.status_code == 200
    exp_json = exported.json()
    assert exp_json["verified_count"] == 1
    assert exp_json["separate_from_smartphone_validation"] is True
    assert all("local_path" not in e for e in exp_json["entries"])

    # Path traversal rejected.
    assert client.get("/api/dataset/records/..%2F..%2Fetc%2Fpasswd/image?source=open_pilot").status_code in (400, 404)


def test_engine_disagreement_never_treats_agreement_as_truth() -> None:
    agreed = score_review_priority(
        {"image_id": "i1", "mean_confidence": 0.90, "extracted_fields": [{"key": "mrp", "value": "50"}]},
        {"image_id": "i1", "mean_confidence": 0.90, "extracted_fields": [{"key": "mrp", "value": "50"}]},
    )
    assert agreed["agreement_is_ground_truth"] is False
    assert agreed["verification_status"] == "PENDING_HUMAN_VERIFICATION"

    dis = score_review_priority(
        {"image_id": "i2", "mean_confidence": 0.55, "extracted_fields": [{"key": "mrp", "value": "50"}, {"key": "use_by", "value": "2027-01"}]},
        {"image_id": "i2", "mean_confidence": 0.80, "extracted_fields": [{"key": "mrp", "value": "55"}]},
    )
    assert dis["priority_score"] > agreed["priority_score"]
    assert {"engine_disagreement", "financial_field_ambiguity", "date_ambiguity", "low_confidence"} <= set(dis["reasons"])


def test_synthetic_declarations_v3_generator_isolated(tmp_path: Path) -> None:
    manifest = generate_v3(tmp_path / "synth_v3", seed=99)
    assert manifest["dataset_type"] == "SYNTHETIC"
    assert manifest["separate_from_real_evaluation"] is True
    assert manifest["sku_count"] == 20
    assert manifest["image_count"] == 40
    origins = {r["origin_context"] for r in manifest["records"]}
    assert {"DOMESTIC_CONFIRMED", "IMPORTED_CONFIRMED", "UNKNOWN", "CONFLICTING"} <= origins
    assert all(r["ground_truth"]["fssai_license"].startswith("10000000000") for r in manifest["records"])
    assert (tmp_path / "synth_v3" / "ground_truth.json").is_file()
    assert not os.path.exists("datasets/synthetic/LabelSure_Declarations_v3/private")


def test_ocr_experimental_flags_opt_in(monkeypatch) -> None:
    import io

    from PIL import Image, ImageDraw

    from backend import vision

    im = Image.new("RGB", (800, 300), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.text((30, 120), "Net Qty 250 g", fill=(0, 0, 0))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    png, meta = vision.prepare(buf.getvalue(), "optin.png")

    vision._OCR_RESULT_CACHE.clear()
    monkeypatch.setenv("OCR_ENGINE", "tesseract")
    monkeypatch.setenv("OCR_ENABLE_PSM3_FALLBACK", "0")
    monkeypatch.setenv("OCR_ENABLE_RESULT_CACHE", "1")
    monkeypatch.setenv("OCR_MAX_WORK_SIDE", "600")
    monkeypatch.setenv("OCR_MAX_RECHECKS", "1")

    r1 = vision.recognize(png, "img-1", meta)
    assert r1["telemetry"]["max_work_side"] == 600
    assert r1["telemetry"]["max_rechecks"] == 1
    assert not r1.get("cache_hit")

    r2 = vision.recognize(png, "img-2", meta)
    assert r2.get("cache_hit") is True
    assert r2["image_id"] == "img-2"
    vision._OCR_RESULT_CACHE.clear()



def test_review_integrity_and_revision_control(client, login, tmp_path, monkeypatch):
    _setup_open_pilot(tmp_path, monkeypatch)
    login("maintainer")
    url = "/api/dataset/review/off-8901000000001-1"
    verified = {"verification_status": "VERIFIED_BY_HUMAN"}
    assert client.put(url, json=verified).status_code == 422
    data = dict(verified, edited_transcript="Rs 45", notes="All sides reviewed",
                complete_panel_coverage=True, corrected_values={"mrp": "45 INR"},
                field_states={"mrp": "DETECTED", "batch": "CONFIRMED_MISSING"})
    first = client.put(url, json=data)
    assert first.status_code == 200, first.text
    assert client.put(url, json=data).status_code == 409
    revision = first.json()["updated_at"]
    assert client.put(url, json={"expected_updated_at": revision}).status_code == 422
    data.update(expected_updated_at=revision, corrected_values={"batch": "ABC"})
    assert client.put(url, json=data).status_code == 422
    data.update(corrected_values={"mrp": "45.00 INR"})
    assert client.put(url, json=data).status_code == 200
    rows = client.get("/api/dataset/review/export").json()["entries"]
    assert any(r["corrected_values"] == {"mrp": "45.00 INR"} for r in rows)
