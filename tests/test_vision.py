"""Deterministic parser and upload tests, no OCR models required."""

import io
import math
from pathlib import Path

import pytest
from PIL import Image

from backend import vision
from backend.vision_codes import valid_gtin

PNG = (Path(__file__).parents[1] / "samples" / "front.png").read_bytes()


def readings(*texts, score=0.95):
    return vision.extract(
        [
            {
                "lines": [
                    {"id": str(i), "text": t, "confidence": score}
                    for i, t in enumerate(texts)
                ]
            }
        ]
    )


@pytest.mark.parametrize(
    ("text", "key", "value", "unit"),
    [
        ("Net quantity: 120.00 gm", "net_quantity", "120.00", "g"),
        ("Net Wt. 15.250kg", "net_quantity", "15.250", "kg"),
        ("Net volume 1,000 ml", "net_quantity", "1000", "mL"),
        ("शुद्ध मात्रा: १२५ ग्राम", "net_quantity", "125", "g"),
        ("Net qty: ०.० कि.ग्रा.", "net_quantity", "0.0", "kg"),
        ("MRP (inclusive of all taxes): ₹1,23,456.00", "mrp", "123456.00", "INR"),
        ("M.R.P. Rs. 0.00/-", "mrp", "0.00", "INR"),
        ("Unit sale price ₹0.33/g", "unit_price", "0.33", "INR/g"),
        ("Unit price: Rs. 50 per kg", "unit_price", "50", "INR/kg"),
        ("Mfd. date: 2024/02/29", "manufacture_date", "2024-02-29", ""),
        ("Use By: 30-09-2025", "use_by", "2025-09-30", ""),
        ("Packed on 19 Feb 2025", "packing_date", "2025-02-19", ""),
        ("Date of import: 2025-06-01", "import_date", "2025-06-01", ""),
        (
            "Best before 6 months from manufacture",
            "shelf_life",
            "6 months from manufacture",
            "",
        ),
        ("Batch/Lot no. K987", "batch", "K987", ""),
        ("FSSAI licence no. 00000000000000", "fssai", "00000000000000", ""),
        ("Ingredients: Oats, sugar", "ingredients", "Oats, sugar", ""),
        ("Country of origin: India", "origin", "India", ""),
        (
            "Consumer care: care@example.invalid",
            "consumer_contact",
            "care@example.invalid",
            "",
        ),
    ],
)
def test_field_specific_parsing(text, key, value, unit):
    (field,) = readings(text)
    assert (field["key"], field["value"], field["unit"]) == (key, value, unit)
    assert field["raw"] == text and field["source"] == "ocr" and not field["issue"]


def test_supplier_groups():
    fields = readings(
        "Manufactured by: Mill Foods",
        "Address: 5 Market Road",
        "Packed by: Test Packer, 2 Example Lane",
        "Imported by: Demo Imports",
        "Importer address: 12 Fifth Street",
    )
    assert {f["key"]: f["value"] for f in fields} == {
        "manufacturer": "Mill Foods",
        "manufacturer_address": "5 Market Road",
        "packer": "Test Packer",
        "packer_address": "2 Example Lane",
        "importer": "Demo Imports",
        "importer_address": "12 Fifth Street",
    }


@pytest.mark.parametrize(
    "text",
    [
        "Net wt 0",
        "Net qty: 1O g",
        "Net wt: 120 g x 2",
        "MRP ₹4O.00",
        "MRP ₹ 4,00",
        "MRP ₹0.33/g",
        "Use by 2025-02-29",
        "Mfd 03/04/25",
        "Use by 03/04/2025",
        "Imported on: February 2025",
        "Batch: XX ? 77",
    ],
)
def test_uncertain_preserves_raw(text):
    (field,) = readings(text)
    assert field["raw"] == text and field["issue"] and not field["value"]


def test_duplicate_sources_and_conflicts():
    (item,) = readings("Net wt. 1 kg", "Net Quantity: 1000 g")
    assert item["region_ids"] == ["0", "1"] and not item["issue"]
    fields = readings(
        "MRP: ₹40.00, Unit price: ₹0.33/g", "MRP: INR 40", "MRP: Rs. 45.00"
    )
    a, unit, b = fields
    assert unit["key"] == "unit_price" and not unit["issue"]
    assert a["value"] == "40.00" and a["region_ids"] == ["0", "1"] and a["issue"]
    assert b["value"] == "45.00" and "Conflicting" in b["issue"]
    (price,) = readings("MRP: 40.00", score=None)
    assert price["issue"] and not price["unit"] and price["confidence"] is None


@pytest.mark.parametrize("score", [math.nan, math.inf, -0.001, 1.001])
def test_invalid_scores_fail(score):
    with pytest.raises(ValueError, match="confidence"):
        readings("MRP: ₹40.00", score=score)


@pytest.mark.parametrize(
    ("data", "name"),
    [
        (b"", "bad.png"),
        (b"hello", "bad.jpg"),
        (PNG, "bad.jpg"),
        (PNG, "bad.exe"),
        (PNG[:-6], "bad.png"),
        (PNG + b"garbage", "bad.png"),
    ],
)
def test_rejects_disguised_or_corrupt(data, name):
    with pytest.raises(ValueError):
        vision.prepare(data, name)


def test_upload_limits(monkeypatch):
    monkeypatch.setenv("MAX_IMAGE_BYTES", "50")
    with pytest.raises(ValueError, match="MiB"):
        vision.prepare(PNG, "sample.png")
    monkeypatch.delenv("MAX_IMAGE_BYTES")
    monkeypatch.setenv("MAX_PIXELS", "100")
    with pytest.raises(ValueError, match="Resize"):
        vision.prepare(PNG, "sample.png")


@pytest.mark.parametrize(
    "crop",
    [
        [0, 0, 0, 0],
        [0, 0, 1, math.nan],
        [0, 0, 0.4, True],
        [0, 0, 1.1, 0.2],
        [0.2, 0.3, 0.9, 0.2],
        [0.2, 0.1, 1],
        [0, 0, 0.00001, 0.1],
    ],
)
def test_invalid_crop(crop):
    with pytest.raises(ValueError, match="crop"):
        vision.prepare(PNG, "sample.png", crop=crop)


def test_orientation_and_metadata():
    p = Image.new("RGB", (500, 120), "white")
    exif = Image.Exif()
    exif[274] = 6
    exif[270] = "Private metadata"
    buf = io.BytesIO()
    p.save(buf, "JPEG", exif=exif)
    display, metadata = vision.prepare(buf.getvalue(), "phone.jpeg")
    assert (metadata["width"], metadata["height"]) == (120, 500)
    assert b"Private metadata" not in display
    assert metadata["exif_orientation"] == 6
    assert Image.open(io.BytesIO(display)).size == (120, 500)


def test_unknown_or_unavailable_model(monkeypatch):
    monkeypatch.setenv("OCR_ENGINE", "other")
    with pytest.raises(RuntimeError, match="Unsupported"):
        vision.recognize(PNG, "id", {})
    monkeypatch.setenv("OCR_ENGINE", "paddle")
    monkeypatch.delenv("PADDLE_MODEL_DIR", raising=False)
    with pytest.raises(RuntimeError, match="PaddleOCR unavailable"):
        vision.recognize(PNG, "id", {})


def test_code_validation():
    assert valid_gtin("09506000134352")
    assert not valid_gtin("09506000134353")
    assert not valid_gtin("0950600013435")
    assert not valid_gtin("09506O00134352")
    code = {"format": "QR Code", "code": "https://id.gs1.org/01/09506000134353"}
    (item,) = vision.compare([{"codes": [code]}], [])
    assert item["identity"] == "Unverified" and item["valid"] is False
