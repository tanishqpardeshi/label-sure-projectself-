"""Deterministic fixtures independent of live OCR and stored analysis state."""

from copy import deepcopy
from io import BytesIO
from pathlib import Path

import pytest
from pypdf import PdfReader

from backend import engine, pdf

CONTEXT = {
    "category": "Food",
    "origin": "domestic",
    "jurisdiction": "IN",
    "date": "2026-05-01",
    "region": "",
    "exception": "",
}

# Boxes on the synthetic sample panels. These are deterministic test inputs only.
ROWS = [
    (
        "net_quantity",
        "Net quantity",
        "120",
        "g",
        "Net Quantity: 120 g",
        "front",
        [0.06, 0.56, 0.49, 0.08],
    ),
    ("mrp", "MRP", "40.00", "INR", "MRP: ₹ 40.00", "back", [0.06, 0.20, 0.30, 0.07]),
    (
        "manufacture_date",
        "Manufacture date",
        "2025-01-15",
        "",
        "Manufactured: 2025-01-15",
        "back",
        [0.06, 0.43, 0.66, 0.07],
    ),
    (
        "use_by",
        "Use-by date",
        "2025-06-15",
        "",
        "Use by: 2025-06-15",
        "back",
        [0.06, 0.54, 0.50, 0.07],
    ),
]


def fixture():
    fields, regions = [], []
    for key, label, value, unit, raw, panel, box in ROWS:
        fields.append(
            {
                "key": key,
                "label": label,
                "raw": raw,
                "value": value,
                "unit": unit,
                "confidence": 0.97,
                "region_ids": [key],
                "source": "ocr",
                "issue": "",
            }
        )
        regions.append(
            {"id": key, "image_id": panel, "text": raw, "box": box, "confidence": 0.97}
        )
    return engine.demo_pack(7), fields, CONTEXT.copy(), regions


def snapshot():
    pack, fields, context, regions = fixture()
    return {
        **engine.evaluate(pack, fields, context, regions),
        "id": "6d12a53ae79152717a21e29a",
        "name": "Sunfield potato chips  •  शुद्ध मात्रा १२० ग्राम",
        "created_at": "2026-05-01T12:30:01+00:00",
        "completed_at": "2026-05-01T12:30:07+00:00",
        "mode": "demo",
        "version": pack["version"],
        "context": context,
        "pack": pack,
        "images": [{"id": key, "panel": key} for key in ("front", "back")],
        "fields": fields,
        "regions": regions,
        "engines": ["Synthetic operator fixtures"],
        "codes": [],
        "notices": [],
    }


def image(panel):
    return (
        Path(__file__).resolve().parents[1] / "samples" / f"{panel}.png"
    ).read_bytes()


def test_fixtures_and_immutable_trace():
    pack, fields, context, regions = fixture()
    validation = engine.validate(pack)
    assert validation["valid"] and len(validation["fixtures"]) == 15
    original = engine.evaluate(pack, fields, context, regions)
    assert original["outcome"] == "Pass" and not original["needs_review"]
    assert original["counts"] == {"Pass": 3, "Warning": 0, "Unverified": 0, "Fail": 0}
    assert [c["region_ids"] for c in original["checks"]] == [
        ["net_quantity"],
        ["mrp"],
        ["manufacture_date", "use_by"],
    ]
    assert original == engine.evaluate(pack, fields, context, regions)
    fields[0]["value"] = "0"
    pack["version"] += 1
    assert original["checks"][0]["inputs"][0]["value"] == "120"
    assert original["checks"][0]["version"] == 7


@pytest.mark.parametrize(
    ("score", "status"),
    [(0.849, "Unverified"), (0.850, "Pass"), (0.851, "Pass"), (None, "Unverified")],
)
def test_confidence_boundary(score, status):
    pack, fields, context, regions = fixture()
    fields[1]["confidence"] = score
    result = engine.evaluate(pack, fields, context, regions)
    assert result["outcome"] == status
    assert result["checks"][1]["outcome"] == status
    assert result["needs_review"] is (status == "Unverified")
    if status == "Unverified":
        assert "rescan" in result["checks"][1]["correction"]


def test_per_rule_override_and_weakest_confidence():
    pack, fields, context, regions = fixture()
    pack["rules"][2]["threshold"] = 0.92
    fields[3]["confidence"] = 0.90
    check = engine.evaluate(pack, fields, context, regions)["checks"][2]
    assert check["outcome"] == "Unverified" and check["confidence"] == 0.90


@pytest.mark.parametrize(
    "score", [-0.01, 1.00001, float("inf"), float("nan"), False, "1"]
)
def test_invalid_score_stops_pipeline(score):
    pack, fields, context, regions = fixture()
    fields[1]["confidence"] = score
    with pytest.raises(ValueError, match="Invalid OCR confidence"):
        engine.evaluate(pack, fields, context, regions)


def test_fail_precedes_uncertainty_precedes_warning():
    pack, fields, context, regions = fixture()
    fields[3]["value"] = "2024-06-15"
    result = engine.evaluate(pack, fields, context, regions)
    assert result["outcome"] == "Warning"
    assert result["checks"][2]["region_ids"] == ["manufacture_date", "use_by"]
    fields.pop(1)
    assert engine.evaluate(pack, fields, context, regions)["outcome"] == "Unverified"
    fields[0]["value"] = "0"
    result = engine.evaluate(pack, fields, context, regions)
    assert result["outcome"] == "Fail" and result["needs_review"]
    assert result["counts"] == {"Pass": 0, "Fail": 1, "Unverified": 1, "Warning": 1}
    assert result["checks"][0]["region_ids"] == ["net_quantity"]
    assert result["checks"][1]["confidence"] is None
    assert result["severity_counts"] == {"blocking": 2, "advisory": 1}


@pytest.mark.parametrize(
    ("index", "changes"),
    [
        (0, {"unit": "bags", "value": "0"}),
        (1, {"value": "NaN"}),
        (1, {"region_ids": []}),
        (1, {"value": "0", "region_ids": ["missing"]}),
        (1, {"issue": "Conflict"}),
        (2, {"value": "2025-02-29"}),
        (3, {"value": "", "raw": "03/04/25", "issue": "Ambiguous date"}),
    ],
)
def test_unusable_inputs(index, changes):
    pack, fields, context, regions = fixture()
    fields[index].update(changes)
    result = engine.evaluate(pack, fields, context, regions)
    assert result["needs_review"] and result["outcome"] == "Unverified"
    item = next(c for c in result["checks"] if c["outcome"] == "Unverified")
    assert fields[index] in item["inputs"]


def test_conflicting_prices_and_blank():
    pack, fields, context, regions = fixture()
    fields.append({**fields[1], "value": "45.00"})
    result = engine.evaluate(pack, fields, context, regions)
    assert result["checks"][1]["outcome"] == "Unverified"
    assert len(result["checks"][1]["inputs"]) == 2
    blank = engine.evaluate(pack, [], context, [])
    assert blank["counts"]["Unverified"] == 3 and blank["needs_review"]


def test_reviewer_still_needs_linkable_evidence():
    pack, fields, context, regions = fixture()
    fields[0].update(source="reviewer", confidence=None)
    result = engine.evaluate(pack, fields, context, regions)
    assert result["outcome"] == "Pass" and result["checks"][0]["confidence"] is None
    fields[0].update(region_ids=[])
    assert engine.evaluate(pack, fields, context, regions)["outcome"] == "Unverified"


def test_no_applicable_checks_and_unresolved_context():
    pack, fields, context, regions = fixture()
    pack["rules"][0]["origin"] = "imported"
    pack["rules"][1]["category"] = "Hardware"
    pack["rules"][2]["exception"] = "registered"
    context["exception"] = "registered"
    none = engine.evaluate(pack, fields, context, regions)
    assert none["outcome"] == "No applicable checks"
    assert not none["checks"] and len(none["exclusions"]) == 3
    context["origin"] = "unknown"
    unknown = engine.evaluate(pack, fields, context, regions)
    assert unknown["outcome"] == "Unverified"
    assert unknown["checks"][0]["selection"] == "unresolved"


def test_effective_dates_and_jurisdiction():
    pack, fields, context, regions = fixture()
    pack["rules"][0]["jurisdiction"] = "ZZ"
    pack["rules"][1]["effective_from"] = "2026-05-02"
    pack["rules"][2]["effective_to"] = "2026-05-01"
    result = engine.evaluate(pack, fields, context, regions)
    assert len(result["exclusions"]) == 2
    assert result["checks"][0]["id"] == "DEMO-DATE"
    context["date"] = ""
    assert engine.evaluate(pack, fields, context, regions)["outcome"] == "Unverified"


@pytest.mark.parametrize(
    "edits",
    [
        {"operator": "import"},
        {"inputs": ["mrp"]},
        {"source": "invented source"},
        {"tests": []},
        {"effective_to": "1999-01-01"},
        {"threshold": 1.1},
        {"correction": ""},
        {"title": "  "},
        {"id": ""},
        {"predicate": "arbitrary"},
    ],
)
def test_invalid_config(edits):
    pack = engine.demo_pack()
    pack["rules"][0].update(edits)
    result = engine.validate(pack)
    assert not result["valid"] and result["errors"] and result["fixtures"] == []


@pytest.mark.parametrize(
    "edits", [{"rules": []}, {"mode": "reviewed"}, {"version": 0}, {"threshold": True}]
)
def test_mode_and_pack_fail_closed(edits):
    pack, fields, context, regions = fixture()
    pack.update(edits)
    assert not engine.validate(pack)["valid"]
    with pytest.raises(ValueError):
        engine.evaluate(pack, fields, context, regions)


def test_single_operator_error_is_isolated(monkeypatch, caplog):
    matches = engine._matches

    def broken(operator, by_key):
        if operator == "positive_mrp":
            raise RuntimeError("sensitive fault")
        return matches(operator, by_key)

    monkeypatch.setattr(engine, "_matches", broken)
    result = engine.evaluate(*fixture())
    assert result["counts"]["Unverified"] == 1 and result["counts"]["Pass"] == 2
    assert "Reference" in result["checks"][1]["reason"]
    assert "sensitive fault" not in caplog.text
    assert not engine.validate(engine.demo_pack())["valid"]


def test_pdf_roundtrip_and_recovery():
    s = snapshot()
    original = deepcopy(s)

    def unavailable(_panel):
        raise OSError("Storage unavailable")

    with pytest.raises(OSError):
        pdf.render(s, unavailable)
    assert original == s
    document = PdfReader(BytesIO(pdf.render(s, image)))
    assert len(document.pages) >= 2
    texts = [" ".join(p.extract_text().split()) for p in document.pages]
    assert all(engine.WATERMARK in page and engine.DISCLAIMER in page for page in texts)
    assert all(
        s["id"] in page and "DEMO v7" in page and f"Page {i}" in page
        for i, page in enumerate(texts, 1)
    )
    assert sum(len(p.images) for p in document.pages) == 4
    text = " ".join(texts)
    assert "₹40.00" in text and "120 g" in text and "3 checked" in text
    for check in s["checks"]:
        for key in ("id", "condition", "reason", "correction", "title"):
            assert check[key] in text


def test_pdf_long_name_unknown_data_and_exclusions():
    s = snapshot()
    s["name"] = "Long name " * 24 + "F" * 450
    s["pack"]["rules"][0]["category"] = "Hardware"
    s["fields"][1]["confidence"] = None
    s.update(engine.evaluate(s["pack"], s["fields"], s["context"], s["regions"]))
    document = PdfReader(BytesIO(pdf.render(s, image)))
    text = " ".join(p.extract_text() for p in document.pages)
    assert (
        "Excluded checks" in text and "Needs review" in text and "Unavailable" in text
    )
    assert text.count("Long name") >= 20
