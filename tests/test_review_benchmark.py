import json
import unittest

from benchmarks.metrology_metrics import score_dashboard_reviews


class ReviewBenchmark(unittest.TestCase):
    def setUp(self):
        self.review = dict(record_id="private-id", source="open_pilot", split="dev",
                           frozen=False, exclude_from_tuning=False, image_available=True,
                           verification_status="VERIFIED_BY_HUMAN", updated_by="reviewer",
                           updated_at="2026-12-26", edited_transcript="private text",
                           corrected_values={"mrp": "₹40.00"}, field_states={"mrp": "DETECTED"})
        self.pair = {"image_id": "private-id"}
        for engine in ("tesseract", "paddle"):
            self.pair[engine] = dict(engine=engine, image_id="private-id", extracted_fields=[
                dict(key="mrp", value="40", unit="INR", confidence=.9, issue="")])
        self.field = self.pair["paddle"]["extracted_fields"][0]
        self.report = dict(split_used="dev_only_frozen_test_excluded", ranked_queue=[self.pair])

    def score(self, **changes):
        return score_dashboard_reviews({"entries": [dict(self.review, **changes)]}, self.report)

    def test_paired_private(self):
        self.field["value"] = "400"
        result = self.score()
        self.assertNotIn("private", json.dumps(result))
        scores = result["positive_fields"]["mrp"]
        self.assertEqual(scores["tesseract"]["exact_normalized_match"], 1)
        self.assertEqual(scores["paddle"]["exact_normalized_match"], 0)

    def test_exclusions(self):
        for change in [dict(frozen=True), dict(split="test"), dict(split="calibration"),
                       dict(exclude_from_tuning=True), dict(verification_status="PENDING"),
                       dict(updated_by=None), dict(edited_transcript=" "), dict(image_available=False),
                       dict(field_states={}), dict(corrected_values={"mrp": "40 or 50"})]:
            self.assertEqual(self.score(**change)["status"], "NOT_EVALUATED", change)

    def test_units(self):
        self.field.update(key="net_quantity", unit="kg", value="120")
        result = self.score(corrected_values={"net_quantity": "120 g"},
                            field_states={"net_quantity": "DETECTED"})
        self.assertEqual(result["positive_fields"]["net_quantity"]["paddle"]["unit_accuracy"], 0)

    def test_license_text(self):
        self.field.update(key="fssai", value="01234567890123", unit="")
        result = self.score(corrected_values={"fssai_license": "01234567890123"},
                            field_states={"fssai_license": "DETECTED"})
        self.assertEqual(result["positive_fields"]["fssai"]["paddle"]["exact_normalized_match"], 1)

    def test_abstain(self):
        for confidence, issue in [(None, ""), (.84, ""), (.99, "conflict"), (10, "")]:
            self.field.update(confidence=confidence, issue=issue)
            self.assertEqual(self.score()["positive_fields"]["mrp"]["paddle"]["unverified_rate"], 1)

    def test_failed_pair(self):
        self.pair["paddle"]["error"] = "failed"
        self.assertEqual(self.score()["paired_images"], 0)

    def test_duplicates_and_old_reports(self):
        with self.assertRaises(ValueError):
            score_dashboard_reviews({"entries": [self.review] * 2}, self.report)
        del self.field["unit"]
        with self.assertRaises(ValueError):
            self.score()
        self.report["ranked_queue"].append(self.pair)
        with self.assertRaises(ValueError):
            self.score()
