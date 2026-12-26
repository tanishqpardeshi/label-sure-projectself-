"""Phase 6 unit tests for dataset audit extensions, leakage checks, schema separation, and OCR metrics."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from PIL import Image

from benchmarks.metrology import EXPECTED, compare, extract_product_group, full_audit


def test_extract_product_group_groups_ecommerce_variants():
    a = "1081_Flipkart_Input_hres_8906044992603_45713545_Ecom_4_jpg.rf.53caedb9b088bd26eef2dab48ff9d4e2.jpg"
    b = "1120_Flipkart_Input_hres_8906044992603_45713545_Ecom_1_jpg.rf.bd32be462c06363e0e40eab5375cdf5d.jpg"
    assert extract_product_group(a) == "fk:8906044992603:45713545"
    assert extract_product_group(a) == extract_product_group(b)
    c = "WhatsApp-Image-2026-08-29-at-13-21-16_jpg.rf.31c5feda.jpg"
    assert extract_product_group(c).startswith("other:")


def test_full_audit_detects_duplicates_leakage_metadata_mismatch_and_tiny_boxes():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for split in EXPECTED:
            (root / "images" / split).mkdir(parents=True)
            (root / "labels" / split).mkdir(parents=True)
            name = f"100_Flipkart_Input_hres_8901234567890_deadbeef_Ecom_1_jpg.rf.{split}.jpg"
            # Identical bytes in train and val trigger exact SHA-256 + near-dup + product overlap.
            Image.new("RGB", (200, 100), color="white").save(root / "images" / split / name)
            # One valid box + one microscopic box (rel_area < 0.0001).
            lbl = (
                "6 0.1 0.1 0.5 0.1 0.5 0.4 0.1 0.4\n"
                "7 0.01 0.01 0.015 0.01 0.015 0.015 0.01 0.015\n"
            )
            (root / "labels" / split / f"{Path(name).stem}.txt").write_text(lbl, encoding="utf-8")
            # Intentionally mismatch metadata.jsonl count on val only.
            cats = [6, 7] if split == "train" else [6]
            (root / "images" / split / "metadata.jsonl").write_text(
                json.dumps({"file_name": name, "objects": {"categories": cats}}) + "\n",
                encoding="utf-8",
            )

        report = full_audit(root)
        assert report["total_images"] == 2
        assert report["total_annotations"] == 4
        assert report["matches_card_totals"] is False
        assert report["metadata_annotation_count_mismatches"] == 1
        assert report["exact_sha256_cross_split_groups"] == 1
        assert report["near_dup_dhash_le6_cross_split_pairs"] == 1
        assert report["product_group_cross_split_overlap_count"] == 1
        assert report["ean_cross_split_overlap_count"] == 1
        assert report["tiny_box_count"] == 2
        assert report["corrupted_files"] == []


def test_compare_includes_f1_cer_wer_error_rates_and_rss():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "panel.png"
        Image.new("RGB", (40, 20), color="white").save(path)
        sample = {
            "path": path,
            "split": "val",
            "authorized": True,
            "verified": True,
            "truth": {"mrp": "40.00", "net_quantity": "120 g"},
        }
        engines = {
            "good": lambda _im: {
                "mrp": {"value": "40.00", "confidence": 0.95},
                "net_quantity": {"value": "120 g", "confidence": 0.93},
            },
            "bad": lambda _im: {
                "mrp": {"value": "45.00", "confidence": 0.95},
                "net_quantity": {"value": "", "confidence": 0.40},
            },
        }
        scores = compare([sample], engines)
        assert scores["good"]["fields"]["mrp"]["f1"] == 1.0
        assert scores["good"]["fields"]["mrp"]["cer"] == 0.0
        assert scores["good"]["fields"]["mrp"]["wer"] == 0.0
        assert scores["good"]["peak_rss_mb"] > 0
        assert scores["bad"]["fields"]["mrp"]["false_pass_rate"] is None
        assert scores["bad"]["fields"]["mrp"]["false_fail_rate"] is None
        assert scores["bad"]["fields"]["mrp"]["precision"] == 0.0
        assert scores["bad"]["compliance"]["status"] == "NOT_EVALUATED"
        assert scores["bad"]["fields"]["mrp"]["cer"] > 0.0
        assert scores["bad"]["fields"]["net_quantity"]["unverified_rate"] == 1.0


def test_four_layer_schema_separates_boxes_transcripts_fields_and_compliance():
    schema_path = Path("datasets/annotations/ocr_ground_truth.schema.json")
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    req = set(schema["required"])
    assert {
        "detection_boxes",
        "ocr_transcripts",
        "normalized_fields",
        "expected_compliance",
        "image_rights",
        "split_lock",
    }.issubset(req)

    tmpl_path = Path("datasets/manifests/real_collection_template.json")
    tmpl = json.loads(tmpl_path.read_text(encoding="utf-8"))
    assert tmpl["meets_initial_target"] is False
    assert tmpl["actual_real_products"] == 0
    assert tmpl["actual_real_images"] == 0
    assert tmpl["entries"] == []
