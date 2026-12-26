"""Phase 4.5 regression tests: currency NCC, MRP guardrails, multi-line fields,
conservative batch recovery, selective PSM 3 gate, canonical scoring consistency,
and reconciliation against legacy score.py semantics.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from backend import vision, vision_currency, vision_fields
from benchmarks import score_synthetic_v1 as scorer

_FONT_PATH = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def _render_glyph(text: str, size: tuple[int, int] = (80, 80), font_size: int = 40, pos: tuple[int, int] = (12, 12)) -> Image.Image:
    im = Image.new("L", size, 255)
    font = ImageFont.truetype(_FONT_PATH, font_size)
    ImageDraw.Draw(im).text(pos, text, fill=0, font=font)
    return im


def test_currency_ncc_accepts_rupee_and_rejects_foreign_or_confusable_symbols():
    pos = vision_currency.classify_rupee_glyph(_render_glyph("₹"), has_indian_context=True)
    assert pos["is_rupee"] is True
    assert pos["best_symbol"] == "₹"
    assert pos["rupee_ncc"] >= 0.85
    assert pos["margin"] >= 0.25

    for neg in ("¥", "$", "€", "£", "¢", "=", "%", "7", "2", "F", "R"):
        res = vision_currency.classify_rupee_glyph(_render_glyph(neg), has_indian_context=True)
        assert res["is_rupee"] is False, f"Must reject competing symbol {neg!r}, got {res}"
        assert res["margin"] < 0


def test_currency_word_ncc_accepts_inr_rs_and_rejects_foreign_codes():
    for ok in ("INR", "Rs.", "Rs"):
        res = vision_currency.classify_currency_word(_render_glyph(ok, size=(200, 72), pos=(8, 12)))
        assert res["is_inr"] is True, f"Expected {ok!r} accepted, got {res}"

    for bad in ("USD", "EUR", "GBP", "JPY", "AED", "CAD"):
        res = vision_currency.classify_currency_word(_render_glyph(bad, size=(200, 72), pos=(8, 12)))
        assert res["is_inr"] is False, f"Must reject foreign code {bad!r}, got {res}"


@pytest.mark.parametrize(
    ("text", "exp_val", "exp_unit", "want_issue"),
    [
        ("MRP: Rs. 50", "50", "INR", False),  # 'S' in Rs. must NOT trigger S/5 guard
        ("MRP: Rs 50.00", "50.00", "INR", False),
        ("MRP: ₹10000", "10000", "INR", False),  # Never invent missing decimal point
        ("MRP: Rs. S0.00", "", "", True),
        ("MRP: Rs. B0.00", "", "", True),
        ("MRP: Rs. 4O.OO", "", "", True),
        ("MRP: ₹120.00 Offer ₹99.00", "", "", True),
        ("MRP: ₹120.00 Sale ₹99.00", "", "", True),
        ("MRP: ₹120.00 Discount ₹99.00", "", "", True),
        ("MRP: ₹120.00 (सभी करों सहित)", "120.00", "INR", False),
        ("MRP: 9876543210", "", "", True),  # Phone/code rejected as MRP
    ],
)
def test_mrp_guardrails_currency_decimals_offers_and_phone(text, exp_val, exp_unit, want_issue):
    found = vision_fields.extract([{"lines": [{"id": "l1", "text": text, "confidence": 0.96}]}])
    assert len(found) == 1
    item = found[0]
    assert item["key"] == "mrp"
    assert item["value"] == exp_val
    assert item["unit"] == exp_unit
    assert bool(item["issue"]) is want_issue


def test_multiline_mrp_and_product_name_continuation():
    lines = [
        {"id": "l1", "text": "Product Name:", "confidence": 0.95},
        {"id": "l2", "text": "Narmada Puff Bites", "confidence": 0.92},
        {"id": "l3", "text": "MRP:", "confidence": 0.94},
        {"id": "l4", "text": "₹ 45.00 (incl. of all taxes)", "confidence": 0.91},
    ]
    found = {f["key"]: f for f in vision_fields.extract([{"lines": lines}])}
    assert found["product_name"]["value"] == "Narmada Puff Bites"
    assert found["mrp"]["value"] == "45.00"
    assert found["mrp"]["unit"] == "INR"
    assert found["mrp"]["details"].get("tax_inclusive") is True


def test_conservative_batch_split_recovery_caps_confidence_for_review():
    text, conf, rec, conflict = vision._reconcile_candidate(
        "Batch: 1231 27",
        0.42,
        "Batch: LX3127",
        0.90,
        "tesseract_crop_psm7_eng",
        "unparsed_batch",
    )
    assert conflict is False
    assert rec["adopted"] is True
    assert text == "Batch: LX3127"
    assert conf is not None and conf <= 0.84  # Stays Unverified for human review!

    # Rejects when trailing digits do not match.
    text2, _, rec2, _ = vision._reconcile_candidate(
        "Batch: 1231 27",
        0.42,
        "Batch: LX3199",
        0.95,
        "tesseract_crop_psm7_eng",
        "unparsed_batch",
    )
    assert text2 == "Batch: 1231 27"
    assert rec2["adopted"] is False


def test_prefix_recovery_on_mrp_requires_decimal_tail_and_caps_confidence():
    text, conf, rec, conflict = vision._reconcile_candidate(
        "MRP: I! 96.50",
        0.60,
        "MRP: INR 156.50",
        0.92,
        "tesseract_crop_psm13_eng",
        "suspected_rupee_glyph",
    )
    assert conflict is False
    assert rec["adopted"] is True
    assert text == "MRP: INR 156.50"
    assert conf == 0.84  # Routes to review because leading digits changed.

    # Unrelated price with different decimal tail must NOT be adopted.
    text2, _, rec2, _ = vision._reconcile_candidate(
        "MRP: I! 96.50",
        0.60,
        "MRP: INR 156.99",
        0.95,
        "tesseract_crop_psm13_eng",
        "suspected_rupee_glyph",
    )
    assert text2 == "MRP: I! 96.50"
    assert rec2["adopted"] is False


def test_selective_psm3_gate_skips_clean_panels_and_triggers_on_missing_mrp():
    clean_front = [
        (0, 0, 100, 20, "Brand: Oakridge", 0.96),
        (0, 30, 200, 50, "Product Name: Oat Cookies", 0.95),
        (0, 60, 180, 80, "Net Quantity: 225 g", 0.94),
        (0, 90, 220, 110, "Country of Origin: India", 0.95),
    ]
    assert vision._needs_psm3(clean_front) is False

    unparsed_mrp_panel = [
        (0, 0, 100, 20, "Mfg Date: 2026-05-01", 0.95),
        (0, 30, 100, 50, "Use By: 2027-05-01", 0.95),
        (0, 60, 100, 80, "Batch: NV1001", 0.94),
        (0, 90, 180, 110, "MRP: रे 20.50", 0.72),
    ]
    assert vision._needs_psm3(unparsed_mrp_panel) is True

    valid_mrp_panel = [
        (0, 0, 100, 20, "Mfg Date: 2026-05-01", 0.95),
        (0, 30, 100, 50, "Use By: 2027-05-01", 0.95),
        (0, 60, 100, 80, "Batch: NV1001", 0.94),
        (0, 90, 180, 110, "MRP: Rs. 50.00", 0.95),
    ]
    assert vision._needs_psm3(valid_mrp_panel) is False


def test_canonical_scorer_reconciles_multi_candidate_conflict_and_buckets(tmp_path: Path):
    ds = tmp_path / "mini_ds"
    ds.mkdir()
    gt = [
        {
            "product_id": "M001",
            "category": "snacks",
            "split": "test",
            "scenario": "conflict_probe",
            "expected": {"batch": "LX3127", "mrp": ["50.00", "INR"]},
            "absent": [],
            "conflict": [],
        }
    ]
    (ds / "ground_truth.json").write_text(json.dumps(gt))
    # Simulate LSX003: cand 0 is correct-but-unverified; cand 1 is empty.
    preds = {
        "M001": {
            "status": "completed",
            "snapshot": {
                "fields": [
                    {
                        "key": "batch",
                        "value": "LX3127",
                        "unit": "",
                        "raw": "Batch: LX3127",
                        "confidence": 0.79,
                        "issue": "Conflicting readings. Compare panels and confirm they belong to one product.",
                        "evidence": [{"image_id": "i1", "region_id": "r1"}],
                    },
                    {
                        "key": "batch",
                        "value": "",
                        "unit": "",
                        "raw": "Batch: 1231 27",
                        "confidence": 0.42,
                        "issue": "Conflicting readings. Compare panels and confirm they belong to one product.",
                        "evidence": [{"image_id": "i2", "region_id": "r2"}],
                    },
                    {
                        "key": "mrp",
                        "value": "50.00",
                        "unit": "INR",
                        "raw": "MRP: Rs. 50.00",
                        "confidence": 0.94,
                        "issue": "",
                        "evidence": [{"image_id": "i3", "region_id": "r3"}],
                    },
                ],
                "engines": ["tesseract"],
            },
        }
    }
    pred_path = tmp_path / "preds.json"
    pred_path.write_text(json.dumps(preds))
    result = scorer.evaluate_run(ds, pred_path, "test", threshold=0.85, run_legacy_score_py=False)
    summary, rows = result["summary"], result["rows"]
    b = summary["outcome_buckets"]
    assert summary["total_fields"] == 2
    assert summary["exact_fields"] == 2
    assert b["correct_verified"] == 1
    assert b["correct_unverified"] == 1
    assert b["incorrect_accepted"] == 0
    assert summary["false_pass_count"] == 0
    assert summary["conflicting_count"] == 1
    assert summary["automated_acceptance_coverage_pct"] == 50.0

    # Verify CSV and JSON match identically via canonical writer.
    csv_path = tmp_path / "out.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    loaded = list(csv.DictReader(csv_path.open(encoding="utf-8")))
    assert sum(1 for r in loaded if r["exact_match"] == "True") == summary["exact_fields"]
    assert sum(1 for r in loaded if r["bucket"] == "correct_unverified") == 1


def test_truncated_date_trailing_colon_and_zero_mrp_fragment_rejected():
    found = vision_fields.extract([{"lines": [{"id": "d1", "text": "Use by: 2027-02-1:", "confidence": 0.90}]}])
    assert len(found) == 1
    assert found[0]["value"] == ""
    assert bool(found[0]["issue"]) is True

    blank_line = _render_glyph("MRP: ₹ 00", size=(300, 60), font_size=28, pos=(10, 12)).convert("RGB")
    res = vision._recheck_mrp_currency_ncc(
        blank_line,
        (0, 0, 300, 60),
        "MRP: @ 00",
        0.65,
        None,
        None,
        has_indian_ctx=True,
    )
    assert res is None
