"""Phase 4 unit and regression tests: preprocessing, hybrid routing, extraction edge cases,
multi-panel dedupe/conflicts, calibration metrics, dataset splits, and failure modes.
"""

from __future__ import annotations

import io
import json
import sys
import types
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFilter

from backend import (
    calibration,
    config,
    dataset,
    vision,
    vision_fields,
    vision_multi,
    vision_preprocess,
)

SAMPLES = Path(__file__).resolve().parents[1] / "samples"


def _png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def test_quality_flags_blur_low_light_blank_and_glare():
    blank = Image.new("RGB", (600, 400), (255, 255, 255))
    q_blank = vision_preprocess.assess_quality(blank)
    assert q_blank["is_blank"] and not q_blank["suitable"]
    assert q_blank["sharpness"] == 0.0

    small = Image.new("RGB", (180, 120), (240, 240, 240))
    ImageDraw.Draw(small).text((10, 10), "Tiny", fill=(0, 0, 0))
    q_small = vision_preprocess.assess_quality(small)
    assert "low_resolution" in q_small["issues"]
    assert any("closer" in msg.lower() for msg in q_small["feedback"])

    crackers = Image.open(SAMPLES / "crackers.jpg").convert("RGB")
    q_clean = vision_preprocess.assess_quality(crackers)
    assert q_clean["suitable"]
    assert "glare" not in q_clean["issues"]

    blurred = crackers.filter(ImageFilter.GaussianBlur(radius=4.5))
    q_blur = vision_preprocess.assess_quality(blurred)
    assert "blurry" in q_blur["issues"] or "slightly_soft" in q_blur["issues"]
    assert q_blur["sharpness"] < q_clean["sharpness"]

    dark = crackers.point(lambda p: int(p * 0.2))
    q_dark = vision_preprocess.assess_quality(dark)
    assert "low_light" in q_dark["issues"]

    # Localized blown-out specular highlight on dark packaging.
    glare = Image.new("RGB", (640, 480), (110, 105, 100))
    d = ImageDraw.Draw(glare)
    for y in range(40, 440, 40):
        d.text((30, y), "Label text 120 g MRP Rs 40", fill=(20, 20, 20))
    d.ellipse((180, 120, 460, 360), fill=(255, 255, 255))
    q_glare = vision_preprocess.assess_quality(glare)
    assert "glare" in q_glare["issues"]


def test_deskew_and_inverse_box_mapping():
    base = Image.new("RGB", (800, 400), (255, 255, 255))
    draw = ImageDraw.Draw(base)
    for y in (90, 160, 230, 300):
        draw.rectangle((60, y, 740, y + 18), fill=(15, 15, 15))
    tilted = base.rotate(-5.0, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=(255, 255, 255))
    angle = vision_preprocess.estimate_skew_angle(tilted.convert("L"))
    assert 3.0 <= angle <= 7.0

    # Round-trip box mapping stays inside source bounds.
    out, meta = vision_preprocess.preprocess_for_ocr(tilted, allow_deskew=True)
    assert meta["deskew_angle"] != 0.0
    mapped = vision_preprocess.map_box_from_deskew(
        (100, 100, 500, 160),
        tuple(meta["pre_deskew_size"]),
        tuple(meta["ocr_size"]),
        meta["deskew_angle"],
    )
    sw, sh = meta["pre_deskew_size"]
    assert 0 <= mapped[0] < mapped[2] <= sw
    assert 0 <= mapped[1] < mapped[3] <= sh
    assert out.size == tuple(meta["ocr_size"])


@pytest.mark.parametrize(
    ("text", "exp_key", "exp_val", "exp_unit", "want_issue"),
    [
        ("Net wt: 250 6", "net_quantity", "", "", True),
        ("Net wt: 250 ६", "net_quantity", "", "", True),
        ("Net vol: 500 m1", "net_quantity", "", "", True),
        ("Net wt: 1 k9", "net_quantity", "", "", True),
        ("Net Quantity: 4 x 50 g", "net_quantity", "200", "g", False),
        ("Net wt: 200 g + 50 g extra", "net_quantity", "", "g", True),
        ("Net Quantity: 12० g", "net_quantity", "120", "g", True),
        ("MRP: Rs. 50", "mrp", "50", "INR", False),
        ("MRP: ₹50", "mrp", "50", "INR", False),
        ("MRP: ₹100.00", "mrp", "100.00", "INR", False),
        ("MRP: Rs. 4O.OO", "mrp", "", "", True),
        ("MRP: Rs. 100,00", "mrp", "", "", True),
        ("MRP: Rs. 60.00 Offer Rs. 50.00", "mrp", "", "", True),
        ("MRP: 40.00", "mrp", "40.00", "", True),
        ("MRP (incl. of all taxes): ₹1,23,456.00", "mrp", "123456.00", "INR", False),
        ("Mfd: 03/05/2026", "manufacture_date", "", "", True),
        ("Mfd: 05/2026", "manufacture_date", "", "", True),
        ("Mfd: 25/05/2026", "manufacture_date", "2026-05-25", "", False),
        ("Brand: DemoCo", "brand", "DemoCo", "", False),
        ("Variant: Masala", "variant", "Masala", "", False),
        ("Allergens: Wheat, Milk", "allergens", "Wheat, Milk", "", False),
        ("Serving size: 30 g", "nutrition_serving_size", "30 g", "", False),
        ("PIN: 110001", "postal_code", "110001", "", False),
        ("Barcode: 8901234567890", "barcode_text", "8901234567890", "", False),
        ("FSSAI Lic. No. 12345", "fssai", "12345", "", True),
        ("FSSAI Lic. No. 00000000000000", "fssai", "00000000000000", "", False),
    ],
)
def test_field_extraction_confusion_and_expansion(text, exp_key, exp_val, exp_unit, want_issue):
    found = vision_fields.extract([{"lines": [{"id": "r1", "text": text, "confidence": 0.95}]}])
    assert len(found) == 1
    item = found[0]
    assert item["key"] == exp_key
    assert item["value"] == exp_val
    assert item["unit"] == exp_unit
    assert bool(item["issue"]) is want_issue
    assert item["raw"] == text


def test_never_blindly_rewrites_conflicting_reocr_candidates():
    text, conf, rec, conflict = vision._reconcile_candidate(
        "MRP: Rs. 40.00", 0.91, "MRP: Rs. 45.00", 0.99, "paddle_crop_en", "low_conf_mrp"
    )
    assert text == "MRP: Rs. 40.00"
    assert conf == 0.91
    assert conflict is True
    assert rec["adopted"] is False and rec["conflict"] is True

    # Rejects numeric anchor drift when repairing unit glyph.
    text2, _, rec2, _ = vision._reconcile_candidate(
        "Net wt: 250 6", 0.85, "Net wt: 260 g", 0.96, "tesseract_crop_psm7_eng", "suspected_unit_glyph"
    )
    assert text2 == "Net wt: 250 6"
    assert rec2["adopted"] is False

    # Accepts real re-read when numeric anchor matches exactly and parse becomes valid.
    text3, conf3, rec3, conflict3 = vision._reconcile_candidate(
        "Net wt: 250 6", 0.85, "Net wt: 250g", 0.93, "tesseract_crop_psm7_eng", "suspected_unit_glyph"
    )
    assert text3 == "Net wt: 250g"
    assert conf3 == 0.93
    assert conflict3 is False
    assert rec3["adopted"] is True


def test_crackers_jpg_real_crop_reocr_recovers_250g():
    png, info = vision.prepare((SAMPLES / "crackers.jpg").read_bytes(), "crackers.jpg")
    res = vision.recognize(png, "crackers.jpg", info)
    fields = {f["key"]: (f["value"], f["unit"], f["issue"]) for f in vision.extract([res])}
    assert fields["net_quantity"] == ("250", "g", "")
    qty_line = next(line for line in res["lines"] if "Net wt" in line["text"])
    assert qty_line["raw_text"]
    assert qty_line["script"] == "Latin"


def test_paddle_multi_script_directory_resolution(tmp_path, monkeypatch):
    for sub in ("det", "cls", "en/rec", "devanagari/rec"):
        d = tmp_path / sub
        d.mkdir(parents=True)
        (d / "inference.pdmodel").write_bytes(b"stub")
    monkeypatch.setenv("PADDLE_MODEL_DIR", str(tmp_path))
    monkeypatch.delenv("PADDLE_EN_MODEL_DIR", raising=False)
    monkeypatch.delenv("PADDLE_DEV_MODEL_DIR", raising=False)

    en_dirs = vision._resolve_paddle_dirs("en")
    dev_dirs = vision._resolve_paddle_dirs("devanagari")
    assert en_dirs is not None and en_dirs["rec_model_dir"].endswith("en/rec")
    assert dev_dirs is not None and dev_dirs["rec_model_dir"].endswith("devanagari/rec")
    assert en_dirs["det_model_dir"] == dev_dirs["det_model_dir"]


def test_missing_paddle_models_and_hybrid_graceful_fallback(monkeypatch, tmp_path):
    monkeypatch.setenv("PADDLE_MODEL_DIR", str(tmp_path / "missing"))
    monkeypatch.setenv("OCR_ENGINE", "paddle")
    assert vision.engine_status()["status"] == "unavailable"
    with pytest.raises(RuntimeError, match="PaddleOCR unavailable"):
        vision.recognize((SAMPLES / "front.png").read_bytes(), "no-model", {})

    # Hybrid mode stays honest and runnable via Tesseract when Paddle is unavailable.
    monkeypatch.setenv("OCR_ENGINE", "hybrid")
    monkeypatch.setenv("OCR_HYBRID_PRIMARY", "paddle")
    st = vision.engine_status()
    assert st["engine"] == "hybrid"
    assert st["status"] == "available"
    assert st["components"]["paddle"] == "unavailable"
    res = vision.recognize((SAMPLES / "front.png").read_bytes(), "hyb", {})
    assert res["engine_name"] == "hybrid"
    assert any("unavailable" in w.lower() for w in res["warnings"])


def test_hybrid_selective_secondary_engine_conflict_preserved(monkeypatch):
    class Tensor:
        def __getitem__(self, key):
            return self

        def copy(self):
            return self

    class ConflictModel:
        def ocr(self, image, cls):
            return [[[[(0, 0), (100, 0), (100, 20), (0, 20)], ("MRP: Rs. 45.00", 0.99)]]]

    monkeypatch.setitem(sys.modules, "numpy", types.SimpleNamespace(asarray=lambda _: Tensor()))
    monkeypatch.setenv("OCR_ENGINE", "hybrid")
    monkeypatch.setenv("OCR_HYBRID_PRIMARY", "tesseract")
    monkeypatch.setattr(vision, "_paddle_model", lambda lang="en": ("mock", ConflictModel()))
    monkeypatch.setattr(
        vision,
        "_run_tesseract_tsv",
        lambda img, langs, psm=6: ("tesseract 5", [(10, 10, 200, 40, "MRP: Rs. 40.00", 0.80)]),
    )
    res = vision.recognize((SAMPLES / "front.png").read_bytes(), "conflict-hyb", {})
    assert len(res["conflicts"]) == 1
    assert res["lines"][0]["text"] == "MRP: Rs. 40.00"
    assert res["lines"][0]["recovery"]["conflict"] is True


def test_unsupported_script_is_not_falsely_available(monkeypatch):
    monkeypatch.setenv("OCR_LANGUAGES", "tam+ben")
    # Unsupported scripts fall back safely to available scripts and stay marked unavailable.
    assert vision.SCRIPTS["tam"]["available"] is False
    assert vision.SCRIPTS["ben"]["available"] is False
    assert "eng" in vision._configured_languages()


def test_invalid_image_rejected():
    with pytest.raises(ValueError):
        vision.prepare(b"not-an-image", "fake.png")


def test_multi_panel_duplicates_missing_prompts_and_variant_conflict():
    front_bytes = (SAMPLES / "front.png").read_bytes()
    fp1 = vision_multi.image_fingerprint(front_bytes)
    imgs = [
        {"id": "i1", "panel": "Front", **fp1},
        {"id": "i2", "panel": "Left", **fp1},
    ]
    fields = [
        {"key": "product_name", "value": "Chips A", "unit": "", "region_ids": ["r1"]},
        {"key": "product_name", "value": "Chips B", "unit": "", "region_ids": ["r2"]},
    ]
    summary = vision_multi.analyze_panel_set(
        imgs,
        fields,
        [
            {"image_id": "i1", "quality": {"quality_score": 0.9, "issues": []}, "lines": [{"id": "r1"}]},
            {"image_id": "i2", "quality": {"quality_score": 0.5, "issues": ["blurry"]}, "lines": [{"id": "r2"}]},
        ],
    )
    assert len(summary["duplicates"]) == 1 and summary["duplicates"][0]["type"] == "exact"
    assert summary["variant_mismatch"] is True
    assert summary["missing_prompts"]
    assert summary["quality_ranking"][0]["image_id"] == "i1"


def test_calibration_keeps_085_default_and_guards_small_samples():
    assert calibration.DEFAULT_THRESHOLD == 0.85
    policy = calibration.FieldThresholdPolicy(overrides={"mrp": 0.90})
    assert policy.threshold_for("net_quantity") == 0.85
    assert policy.threshold_for("mrp") == 0.90

    rel = calibration.score_field_reliability(
        {"key": "mrp", "value": "40.00", "confidence": 0.87, "issue": ""},
        policy=policy,
    )
    assert rel["meets_threshold"] is False
    assert "ocr_confidence_below_0.9" in rel["uncertainty_reasons"]

    small = calibration.evaluate_predictions(
        [{"expected_value": "40", "predicted_value": "40", "confidence": 0.9, "status": "PASS", "outcome_correct": True}] * 5
    )
    assert small["calibrated"] is False and small["ece"] is None

    larger = calibration.evaluate_predictions(
        [{"expected_value": "40", "predicted_value": "40", "confidence": 0.9, "status": "PASS", "outcome_correct": True}] * 30
    )
    assert larger["calibrated"] is True and larger["ece"] == pytest.approx(0.1)


def test_dataset_schema_validation_grouped_splits_and_leakage_check():
    tpl = json.loads((Path(__file__).resolve().parents[1] / "datasets/manifests/manifest.template.json").read_text())
    for entry in tpl["entries"]:
        assert dataset.validate_entry(entry) == []

    entries = []
    for i in range(6):
        pid = f"P{i}"
        dhash = f"{i * 0x1111111111111111:016x}"
        entries.append(
            {
                "product_id": pid,
                "image_path": f"real/{pid}/front.jpg",
                "side": "Front",
                "category": "snacks",
                "languages": ["eng"],
                "quality_label": "clean",
                "source_type": "real",
                "dhash": dhash,
                "expected_fields": {"net_quantity": ["100", "g"]},
            }
        )
        entries.append(
            {
                "product_id": pid,
                "image_path": f"real/{pid}/back.jpg",
                "side": "Back",
                "category": "snacks",
                "languages": ["eng"],
                "quality_label": "clean",
                "source_type": "real",
                "dhash": f"{(i * 0x1111111111111111) ^ 0x01:016x}",
                "expected_fields": {"mrp": ["50", "INR"]},
            }
        )
    split_entries = dataset.assign_product_splits(entries, dev=0.5, calibration=0.2, test=0.3, seed=7)
    leak = dataset.check_leakage(split_entries)
    assert leak["leak_free"] is True

    summary = dataset.summarize_dataset(split_entries)
    assert summary["real_products"] == 6 and summary["meets_initial_target"] is False


def test_config_accepts_hybrid_and_per_script_paddle_dirs(monkeypatch):
    monkeypatch.setenv("OCR_ENGINE", "hybrid")
    monkeypatch.setenv("OCR_HYBRID_PRIMARY", "tesseract")
    monkeypatch.setenv("PADDLE_EN_MODEL_DIR", "/models/paddle/en")
    cfg = config.load_settings()
    assert config.validate_settings(cfg) == []
    summary = config.safe_summary(cfg)
    assert summary["ocr_engine"] == "hybrid"
    assert summary["paddle_model_dir_set"] is True
