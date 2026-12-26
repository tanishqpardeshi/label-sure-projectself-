"""Phase 6.1 regression tests for dataset cleaning, 4-layer schema, separated metrics, isolated runner, and /api/dataset."""

from __future__ import annotations

import io
import json
import sys
import tempfile
from pathlib import Path

from PIL import Image

from benchmarks.dataset_cleaning import build_cleaned_splits
from benchmarks.metrology_metrics import (
    evaluate_compliance_metrics,
    evaluate_detection_metrics,
    evaluate_field_metrics,
    evaluate_ocr_metrics,
    load_ground_truth_records,
    polygon_iou,
    run_engine_isolated,
)


def _dummy_rec(path, split, sha, dhash, ean=None, grp="g1", cls_counts=None):
    return {
        "image_path": path,
        "filename": Path(path).name,
        "original_split": split,
        "sha256": sha,
        "dhash": dhash,
        "width": 100,
        "height": 100,
        "ean": ean,
        "product_group": grp,
        "class_counts": cls_counts or [0, 0, 0, 0, 0, 0, 1, 0, 0],
        "annotation_count": sum(cls_counts or [0, 0, 0, 0, 0, 0, 1, 0, 0]),
        "bad_boxes": 0,
    }


def _valid_gt_record(*, split="calibration", frozen=False, authorized=True, verified=True):
    return {
        "record_id": "a" * 24,
        "product_id": "REAL-0001",
        "image_path": "collection/a.png",
        "side": "Back",
        "category": "snacks",
        "languages": ["eng"],
        "source_type": "real",
        "image_rights": {
            "authorized": authorized,
            "redistribution_allowed": False,
            "provenance_status": "TEAM_CAPTURED_AUTHORIZED",
        },
        "split_lock": {"split": split, "frozen": frozen, "group_key": "barcode:8901234567890"},
        "detection_boxes": [
            {"class_name": "MRP_BLOCK", "format": "obb_norm_8", "coords": [0.1, 0.1, 0.5, 0.1, 0.5, 0.3, 0.1, 0.3]}
        ],
        "ocr_transcripts": [
            {
                "field_key": "mrp",
                "raw_text": "MRP: Rs. 40.00",
                "script": "latin",
                "verified_by_human": verified,
                "legible": True,
            }
        ],
        "normalized_fields": {
            "mrp": {"value": "40.00", "unit": "INR", "present": True, "ambiguous": False}
        },
        "expected_compliance": {
            "rule_pack_status": "DRAFT_SANDBOX_ONLY",
            "expectations": [{"rule_id": "R-03", "expected_status": "PASS", "requires_human_review": True}],
        },
    }


def _png_bytes(color="white") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (320, 200), color=color).save(buf, format="PNG")
    return buf.getvalue()


def test_cleaning_groups_exact_near_barcode_product_and_is_deterministic():
    recs = [
        # Exact duplicate across original train/val
        _dummy_rec("images/train/1.jpg", "train", "sha1", "0000000000000000", ean="11111111", grp="g1"),
        _dummy_rec("images/val/2.jpg", "val", "sha1", "0000000000000000", ean="11111111", grp="g1"),
        # Near-duplicate (Hamming distance 2) with different product group
        _dummy_rec("images/train/3.jpg", "train", "sha3", "0000000000000003", ean="22222222", grp="g2"),
        # Shared barcode (EAN) across different dHash
        _dummy_rec("images/val/4.jpg", "val", "sha4", "ffffffffffffffff", ean="11111111", grp="g3"),
        # Ambiguous near-duplicate (distance 8) — queued, NOT merged
        _dummy_rec("images/train/5.jpg", "train", "sha5", "00000000000000ff", ean="33333333", grp="g4"),
    ]
    # Add 10 more independent groups so greedy 80/20 split populates both train and val.
    for i in range(6, 16):
        bits = f"{(i * 0x1111111111111111) & ((1 << 64) - 1):016x}"
        recs.append(
            _dummy_rec(f"images/train/{i}.jpg", "train", f"sha{i}", bits, ean=f"900000{i:02d}", grp=f"g{i}")
        )

    m1 = build_cleaned_splits(recs, val_ratio=0.20, seed=42)
    m2 = build_cleaned_splits(recs, val_ratio=0.20, seed=42)
    assert m1["leak_free_after"] is True
    assert m1["after"]["product_group_cross_split_overlaps"] == 0
    assert m1["after"]["ean_cross_split_overlaps"] == 0
    assert m1["after"]["exact_sha256_cross_split_overlaps"] == 0
    assert m1["after"]["near_dup_le6_cross_split_pairs"] == 0
    assert m1["ambiguous_near_dup_review_count"] >= 1
    assert m1["source_files_modified"] is False
    # Exact determinism across repeated runs with identical seed
    assert [e["cleaned_split"] for e in m1["entries"]] == [e["cleaned_split"] for e in m2["entries"]]
    # Linked records share the exact same cluster_id
    by_p = {e["image_path"]: e for e in m1["entries"]}
    assert by_p["images/train/1.jpg"]["cluster_id"] == by_p["images/val/2.jpg"]["cluster_id"]
    assert by_p["images/train/1.jpg"]["cluster_id"] == by_p["images/val/4.jpg"]["cluster_id"]
    assert by_p["images/train/1.jpg"]["cluster_id"] == by_p["images/train/3.jpg"]["cluster_id"]


def test_ground_truth_adapter_rejects_unauthorized_unverified_frozen_and_bad_boxes():
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "gt.json"

        # Valid calibration record passes
        p.write_text(json.dumps({"entries": [_valid_gt_record()]}), encoding="utf-8")
        assert len(load_ground_truth_records(p, expected_split="calibration")) == 1

        # Reject unauthorized
        p.write_text(json.dumps({"entries": [_valid_gt_record(authorized=False)]}), encoding="utf-8")
        try:
            load_ground_truth_records(p, expected_split="calibration")
            raise AssertionError("Should reject unauthorized record")
        except ValueError as exc:
            assert "authorized" in str(exc)

        # Reject unverified human transcript
        p.write_text(json.dumps({"entries": [_valid_gt_record(verified=False)]}), encoding="utf-8")
        try:
            load_ground_truth_records(p, expected_split="calibration")
            raise AssertionError("Should reject unverified record")
        except ValueError as exc:
            assert "human-verified" in str(exc)

        # Reject frozen test split unless explicitly unlocked
        p.write_text(json.dumps({"entries": [_valid_gt_record(split="test", frozen=True)]}), encoding="utf-8")
        try:
            load_ground_truth_records(p, expected_split="test", allow_frozen_test=False)
            raise AssertionError("Should protect frozen test split")
        except ValueError as exc:
            assert "frozen" in str(exc)

        # Reject self-intersecting OBB polygon
        bad = _valid_gt_record()
        bad["detection_boxes"][0]["coords"] = [0.1, 0.1, 0.5, 0.3, 0.5, 0.1, 0.1, 0.3]
        p.write_text(json.dumps({"entries": [bad]}), encoding="utf-8")
        try:
            load_ground_truth_records(p, expected_split="calibration")
            raise AssertionError("Should reject crossed polygon")
        except ValueError as exc:
            assert "invalid geometry" in str(exc)


def test_separated_detection_ocr_field_and_compliance_metrics():
    # Detection IoU & mAP
    gt_box = {"class_name": "MRP_BLOCK", "format": "xywh_norm_4", "coords": [0.1, 0.1, 0.4, 0.2]}
    same_obb = {"class_name": "MRP_BLOCK", "format": "obb_norm_8", "coords": [0.1, 0.1, 0.5, 0.1, 0.5, 0.3, 0.1, 0.3], "score": 0.9}
    assert polygon_iou(gt_box, same_obb) == 1.0
    det = evaluate_detection_metrics({"img1": [gt_box]}, {"img1": [same_obb]})
    assert det["status"] == "EVALUATED" and det["map50"] == 1.0 and det["map50_95"] == 1.0

    # Raw OCR metrics (separate from normalized fields)
    ocr = evaluate_ocr_metrics(
        [
            {"expected_text": "MRP: ₹ 40.00", "predicted_text": "MRP: ₹ 40.00", "language": "eng"},
            {"expected_text": "शुद्ध मात्रा 120 g", "predicted_text": "शुद्ध मात्रा 120 6", "language": "hin"},
        ]
    )
    assert ocr["status"] == "EVALUATED" and ocr["exact_transcription_match"] == 0.5
    assert ocr["by_language"]["eng"]["cer"] == 0.0
    assert ocr["by_language"]["hin"]["cer"] > 0.0

    # Field extraction metrics including unit accuracy
    fm = evaluate_field_metrics(
        [
            {"expected_value": "40.00", "expected_unit": "INR", "predicted_value": "40.00", "predicted_unit": "INR", "confidence": 0.95},
            {"expected_value": "120", "expected_unit": "g", "predicted_value": "120", "predicted_unit": "kg", "confidence": 0.95},
        ]
    )
    assert fm["precision"] == 0.5 and fm["recall"] == 0.5 and fm["f1"] == 0.5
    assert fm["unit_accuracy"] == 0.5

    # Compliance metrics: NOT_EVALUATED when missing, exact true/false pass/fail when present
    assert evaluate_compliance_metrics(None)["status"] == "NOT_EVALUATED"
    assert evaluate_compliance_metrics([])["false_pass"] is None
    cm = evaluate_compliance_metrics(
        [
            {"expected_status": "PASS", "predicted_status": "PASS"},
            {"expected_status": "FAIL", "predicted_status": "FAIL"},
            {"expected_status": "FAIL", "predicted_status": "PASS"},
            {"expected_status": "PASS", "predicted_status": "FAIL"},
            {"expected_status": "PASS", "predicted_status": "WARNING"},
            {"expected_status": "PASS", "predicted_status": "UNVERIFIED"},
            {"expected_status": "NOT_APPLICABLE", "predicted_status": "NOT_APPLICABLE"},
        ]
    )
    assert cm["true_pass"] == 1 and cm["true_fail"] == 1
    assert cm["false_pass"] == 1 and cm["false_fail"] == 1
    assert cm["warning"] == 1 and cm["unverified"] == 1 and cm["not_applicable"] == 1


def _sample_engine_factory():
    return lambda _img: {"mrp": {"value": "40.00", "unit": "INR", "confidence": 0.95}}


def test_isolated_subprocess_engine_runner_reports_memory_and_latency():
    with tempfile.TemporaryDirectory() as tmp:
        img_path = Path(tmp) / "p.png"
        img_path.write_bytes(_png_bytes())
        # Add repo root via module path in current sys.path context
        assert str(Path.cwd()) in sys.path or Path("tests/test_phase6_1.py").exists()
        out = run_engine_isolated("tests.test_phase6_1:_sample_engine_factory", [str(img_path)])
        perf = out["performance"]
        assert perf["isolated_subprocess"] is True
        assert perf["peak_rss_mb"] > 0
        assert perf["init_time_s"] >= 0
        assert perf["median_latency_s"] is not None
        assert perf["p95_latency_s"] is not None
        assert out["outputs"][0]["mrp"]["value"] == "40.00"


def test_dataset_collection_api_rbac_upload_annotation_export_import_and_frozen_guard(client, login):
    # Unauthenticated -> 401
    assert client.get("/api/dataset/dashboard").status_code == 401
    # Non-maintainer roles -> 403
    for role in ("manufacturer", "inspector", "consumer"):
        login(role)
        assert client.get("/api/dataset/dashboard").status_code == 403
        assert client.post("/api/dataset/products", json={"name": "X", "category": "snacks"}).status_code == 403

    login("maintainer")
    dash = client.get("/api/dataset/dashboard").json()
    assert dash["target_products"] == 50 and dash["target_images"] == 150
    assert dash["meets_initial_target"] is False

    # Create a dev product and a frozen test product
    p_dev = client.post(
        "/api/dataset/products",
        json={"name": "Real Chips", "category": "snacks", "barcode": "8901234567890", "authorized": True, "split": "dev"},
    )
    assert p_dev.status_code == 201, p_dev.text
    pid = p_dev.json()["product_id"]
    assert pid.startswith("REAL-")

    up = client.post(
        f"/api/dataset/products/{pid}/images",
        data={"side": "Back", "languages": "eng,hin", "pre_annotate": "false"},
        files={"file": ("back.png", _png_bytes(), "image/png")},
    )
    assert up.status_code == 201, up.text
    rec = up.json()
    rid = rec["record_id"]
    assert rec["completeness"]["complete"] is False
    assert "quality" in rec

    # Update manual verified transcript + normalized field
    upd = client.put(
        f"/api/dataset/records/{rid}/annotation",
        json={
            "ocr_transcripts": [
                {"field_key": "mrp", "raw_text": "MRP: ₹ 40.00", "script": "latin", "verified_by_human": True, "legible": True}
            ],
            "normalized_fields": {"mrp": {"value": "40.00", "unit": "INR", "present": True, "ambiguous": False}},
        },
    )
    assert upd.status_code == 200 and upd.json()["completeness"]["complete"] is True

    # Export JSON contains metadata/annotations only (no raw bytes)
    exp = client.get("/api/dataset/export")
    assert exp.status_code == 200
    assert exp.json()["entry_count"] >= 1

    # Import frozen test record, then verify mutation & overwrite are blocked (409)
    frozen_rec = _valid_gt_record(split="test", frozen=True)
    frozen_rec["record_id"] = "f" * 24
    assert client.post("/api/dataset/import", json={"entries": [frozen_rec]}).status_code == 409
    frozen_rec["product_id"] = "REAL-9876"
    frozen_rec["split_lock"]["group_key"] = "barcode:other"
    frozen_rec["image_path"] = "collection/images/other.png"
    imp = client.post("/api/dataset/import", json={"entries": [frozen_rec]})
    assert imp.status_code == 200
    assert client.put(f"/api/dataset/records/{'f' * 24}/annotation", json={"authorized": False}).status_code == 409
    assert client.post("/api/dataset/import", json={"entries": [frozen_rec]}).status_code == 409

    # Reject malformed import record (422)
    assert client.post("/api/dataset/import", json={"entries": [{"bad": True}]}).status_code == 422


def test_duplicate_panel_and_barcode_cannot_cross_splits(client, login):
    login("maintainer")
    body = {"name": "Fixture", "category": "snacks", "authorized": True, "barcode": "998877"}
    first = client.post("/api/dataset/products", json={**body, "split": "test", "frozen": True})
    assert first.status_code == 201
    assert client.post("/api/dataset/products", json={**body, "split": "dev"}).status_code == 409
    second = client.post("/api/dataset/products", json={**body, "barcode": "123999"})
    assert second.status_code == 201
    raw = _png_bytes("blue")
    for product, status in ((first, 201), (second, 409)):
        path = f"/api/dataset/products/{product.json()['product_id']}/images"
        assert client.post(path, files={"file": ("x.png", raw, "image/png")}).status_code == status
    records = client.get("/api/dataset/export").json()["entries"]
    assert any(r["product_id"] == first.json()["product_id"] and r["split_lock"]["frozen"] for r in records)
    assert not any(r["product_id"] == second.json()["product_id"] for r in records)


def test_empty_or_unresolved_benchmark_records_are_rejected():
    from backend.dataset import validate_ground_truth_record

    assert not validate_ground_truth_record(_valid_gt_record())
    for field in ("ocr_transcripts", "normalized_fields"):
        record = _valid_gt_record()
        record[field].clear()
        assert validate_ground_truth_record(record)
    record = _valid_gt_record()
    record["image_rights"]["provenance_status"] = "UNRESOLVED_IMAGE_RIGHTS"
    assert validate_ground_truth_record(record)
