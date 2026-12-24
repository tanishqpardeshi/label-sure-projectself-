"""Integration checks exercising the actual language models, decoder and fixture images."""

import io
import json
import subprocess
import sys
import types
from pathlib import Path

import pytest
from PIL import Image

from backend import vision
from backend.engine import demo_pack, evaluate

HERE = Path(__file__).parents[1] / "samples"
TRUTH = json.loads((HERE / "ground_truth.json").read_text())


@pytest.fixture(scope="module")
def readings():
    result = {}
    for name in (
        "front.png",
        "back.png",
        "conflict.png",
        "zero.png",
        "warning.png",
        "mixed.png",
        "mixed_line.png",
        "mismatch.png",
        "unknown.png",
        "blank.png",
        "ean.png",
    ):
        png, info = vision.prepare((HERE / name).read_bytes(), name)
        result[name] = vision.recognize(png, name, info)
    return result


def assert_label(readings, name):
    reading = readings[name]
    assert "tesseract" in reading["engine"]
    found = {f["key"]: [f["value"], f["unit"]] for f in vision.extract([reading])}
    assert found == TRUTH[name]
    for line in reading["lines"]:
        x, y, w, h = line["box"]
        assert 0 <= x < x + w <= 1.000001 and 0 <= y < y + h <= 1.000001
        assert line["image_id"] == name and line["id"]
        assert 0 <= line["confidence"] <= 1


@pytest.mark.parametrize(
    "name",
    ["front.png", "back.png", "conflict.png", "zero.png", "warning.png", "blank.png"],
)
def test_english_and_blank(readings, name):
    assert_label(readings, name)


@pytest.mark.parametrize("name", ["mixed.png", "mixed_line.png"])
def test_hindi_and_mixed(readings, name):
    assert_label(readings, name)
    assert "शुद्ध मात्रा" in readings[name]["lines"][0]["text"]


@pytest.mark.parametrize(
    ("names", "outcome"),
    [
        (["front.png", "back.png"], "Pass"),
        (["zero.png", "back.png"], "Fail"),
        (["front.png", "warning.png"], "Warning"),
        (["front.png", "back.png", "conflict.png"], "Unverified"),
        (["blank.png"], "Unverified"),
    ],
)
def test_multiview(readings, names, outcome):
    photos = [readings[n] for n in names]
    regions = [line for r in photos for line in r["lines"]]
    fields = vision.extract(photos)
    report = evaluate(demo_pack(), fields, {"date": "2026-01-01"}, regions)
    assert report["outcome"] == outcome
    for check in report["checks"]:
        if check["outcome"] == "Unverified":
            continue
        panels = {r["image_id"] for r in regions if r["id"] in check["region_ids"]}
        assert panels == {names[0] if check["id"] == "DEMO-QTY" else names[1]}


def test_rotation_crop_and_coordinates():
    original = Image.open(HERE / "front.png")
    buf = io.BytesIO()
    original.transpose(Image.Transpose.ROTATE_90).save(buf, "PNG")
    crop = [0.02, 0.4, 0.96, 0.3]
    png, info = vision.prepare(buf.getvalue(), "rotated.png", rotation=90, crop=crop)
    assert info["rotation"] == 90 and info["crop"] == crop
    assert Image.open(io.BytesIO(png)).size == original.size
    scan = vision.recognize(png, "rotate", info)
    line = next(r for r in scan["lines"] if "Quantity" in r["text"])
    x, y, w, h = line["box"]
    # Compare with the known printed line on the full 900 x 740 artwork.
    assert 55 < x * 900 < 72 and 418 < y * 740 < 450
    assert w * 900 > 350 and h * 740 > 25
    assert (
        next(f["value"] for f in vision.extract([scan]) if f["key"] == "net_quantity")
        == "120"
    )


@pytest.mark.parametrize("source", ["mismatch.png", "ean.png"])
def test_catalogue_disagreement(readings, source):
    photos = [readings["front.png"], readings[source]]
    codes = vision.compare(photos, vision.extract(photos))
    assert len(codes) == 1
    item = codes[0]
    assert item["valid"] and item["identity"] == "Discrepancy"
    assert item["source"] and item["retrieved_at"]
    assert "150 g vs 120 g" in item["details"]


def test_unknown_url_stays_text(readings):
    (item,) = vision.compare([readings["unknown.png"]], [])
    assert item["code"] == "https://example.invalid/sample"
    assert item["identity"] == "Unverified" and item["source"] is None


def test_tesseract_failure(monkeypatch):
    def fail(*args, **kwargs):
        raise subprocess.TimeoutExpired("tesseract", 30)

    monkeypatch.setattr(vision.subprocess, "run", fail)
    with pytest.raises(RuntimeError, match="OCR unavailable"):
        vision.recognize((HERE / "front.png").read_bytes(), "missing", {})


def test_paddle_offline_adapter_contract(monkeypatch):
    # No OCR runtime or model used here. Only verify the optional adapter
    # normalizes its local dependency's response and coordinates.
    class Tensor:
        def __getitem__(self, key):
            return self

        def copy(self):
            return self

    class Model:
        def ocr(self, image, cls):
            assert cls and isinstance(image, Tensor)
            return [[[[(0, 0), (450, 0), (450, 74), (0, 74)], ("Example", 0.9)]]]

    monkeypatch.setitem(
        sys.modules, "numpy", types.SimpleNamespace(asarray=lambda _: Tensor())
    )
    monkeypatch.setenv("OCR_ENGINE", "paddle")
    monkeypatch.setattr(
        vision, "_paddle_model", lambda lang="en": ("test", Model())
    )
    data = vision.recognize((HERE / "front.png").read_bytes(), "adapter", {})
    (line,) = data["lines"]
    assert line["box"] == [0, 0, 0.5, 0.1] and line["confidence"] == 0.9
