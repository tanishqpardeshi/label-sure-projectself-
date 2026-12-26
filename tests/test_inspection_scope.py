"""Offline draft checks. No publication or persistent state."""
import tempfile
import unittest
from collections import Counter
from datetime import date
from pathlib import Path

from backend import compliance as c
from backend.source_watch import observe

CTX = dict(category="Food", origin="imported", package="Retail",
           prepackaged=True, jurisdiction="IN", date="2026-12-26")
RULES = {r["rule_id"]: r for r in c.DRAFT_REGULATORY_RULES}


def field(key, value, unit="", confidence=.97):
    return dict(key=key, value=value, raw=value, unit=unit, confidence=confidence,
                region_ids=["panel"], source="ocr")


class Inspection(unittest.TestCase):
    def test_baseline(self):
        rows = c.load_legal_review_csv()
        self.assertEqual(len(set(r["ID"] for r in rows)), 45)
        self.assertEqual(Counter(r["Source status"] for r in rows),
                         {"SOURCE_VERIFIED": 43, "SOURCE_IDENTIFIED": 2})
        self.assertTrue(all(r["Approval status"] == "PENDING_HUMAN_REVIEW" for r in rows))
        self.assertEqual(len(RULES), 13)
        self.assertFalse(any(r["active"] for r in RULES.values()))
        self.assertTrue(c.run_rule_fixtures()["valid"])

    def test_origin(self):
        rule = RULES["R-10"]
        for day, state in [("2017-12-31", "NOT_APPLICABLE"), ("2018-01-01", "APPLICABLE")]:
            self.assertEqual(c.evaluate_applicability(rule, dict(CTX, date=day))[0], state)
        self.assertEqual(c.evaluate_applicability(rule, dict(CTX, prepackaged=None))[0],
                         "CONTEXT_REQUIRED")

    def test_future_change_is_local(self):
        base = RULES["R-03"]
        future = dict(base, effective_from="2030-01-01", version=99,
                      applicability=dict(base["applicability"], channel="online",
                                         excluded_categories=["Cosmetics"]))
        for changes, state in [
            ({}, "APPLICABLE"), (dict(channel="physical"), "NOT_APPLICABLE"),
            (dict(channel=None), "CONTEXT_REQUIRED"), (dict(category="Cosmetics"), "EXEMPT"),
            (dict(date="2029-12-31"), "NOT_APPLICABLE"),
        ]:
            context = {**CTX, "date": "2030-01-01", "channel": "online", **changes}
            self.assertEqual(c.evaluate_applicability(future, context)[0], state)
            self.assertEqual(c.evaluate_applicability(base, context)[0], "APPLICABLE")

    def test_bulk_requires_evidence(self):
        qty = field("net_quantity", "30", "kg")
        for fields, regions in [([qty], []), ([dict(qty, confidence=.3)], [{"id": "panel"}]),
                                ([qty, field("net_quantity", "20", "g")], [{"id": "panel"}])]:
            result = c.evaluate_sandbox([RULES["R-02"]], fields, CTX, regions)
            self.assertEqual(result["missing_context"][0]["outcome"], "Unverified")

    def test_mixed_evidence(self):
        fields = [field("net_quantity", "120", "g"), field("mrp", "40", "INR"),
                  field("unit_price", "0.50", "INR/g"),
                  dict(field("consumer_contact", "1800"), issue="cropped")]
        result = c.evaluate_sandbox([RULES["R-04"], RULES["R-09"]], fields, CTX,
                                    [{"id": "panel", "bbox": [1, 2, 30, 40]}])
        price, contact = result["draft_simulation_findings"]
        self.assertEqual(price["details"]["expected"], "0.33")
        self.assertEqual((price["outcome"], contact["outcome"]), ("Warning", "Unverified"))
        self.assertEqual(result["approved_applicable_count"], 0)

    def test_publication(self):
        today = date(2026, 12, 26)
        base = RULES["R-02"]
        self.assertIsNone(c.publication_issue(base, today))
        for change in (dict(effective_from="2030-01-01"), dict(effective_to="2025-01-01"),
                       dict(effective_to="invalid"), dict(rule_id="R-999"),
                       dict(required_inputs=["unknown"])):
            self.assertTrue(c.publication_issue(dict(base, **change), today))

    def test_observation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(observe(root, "PC-04", None), "disabled")
            self.assertFalse(list(root.iterdir()))
            for body, status in [(b"a", "initial"), (None, "failed"), (b"a", "unchanged"),
                                 (b"b", "review")]:
                def fetch(_, data=body):
                    if not data:
                        raise TimeoutError
                    return b"%PDF-1.4 " + data + b" %%EOF"

                self.assertEqual(observe(root, "PC-04", fetch, enabled=True), status)
            self.assertEqual(len(list((root / "PC-04").iterdir())), 3)

    def test_food_references(self):
        rows = {r["ID"]: r["Candidate clause"] for r in c.load_legal_review_csv()}
        for source, clause in [("FS-10", "5(12)"), ("FS-11", "5(13)"), ("FS-12", "5(14)")]:
            self.assertEqual(rows[source], "Regulation " + clause)
        self.assertIn("5(12)", RULES["R-10"]["regulatory_reference"])
        self.assertIn("5(14)", RULES["R-12"]["regulatory_reference"])
