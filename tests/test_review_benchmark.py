import json
import unittest

from benchmarks.metrology_metrics import (
    compare_licence_parsers,
    score_dashboard_reviews,
)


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

    def replay(self, *texts, **changes):
        record = dict(self.review, field_states={"fssai_license": "DETECTED"},
                      corrected_values={"fssai_license": "10026000000001"},
                      edited_transcript="FSSAI 10026000000001",
                      lines=[dict(text=text, confidence=.98) for text in texts])
        record.update(changes)
        return compare_licence_parsers({"entries": [record]})

    def test_compact_gain_is_aggregate_only(self):
        result = self.replay("FSSAILic.No.10026000000001")
        self.assertEqual(result["exact_gains"], 1)
        self.assertNotIn("10026000000001", json.dumps(result))
        self.assertNotIn("private-id", json.dumps(result))

    def test_wrong_digits_do_not_borrow_the_correction(self):
        result = self.replay("FSSAILic.No.10026000000002")
        self.assertEqual(result["new_confident_errors"], 1)
        self.assertEqual(result["exact_gains"], 0)

    def test_split_remains_manual(self):
        result = self.replay("fssat", "LIC. No. 10026000000001")
        self.assertEqual(result["default_to_experimental"]["missing"]["review_match"], 1)
        self.assertEqual(result["exact_gains"], 0)

    def test_replay_exclusions(self):
        for changes in [dict(frozen=True), dict(split="test"), dict(exclude_from_tuning=True),
                        dict(verification_status="PENDING"), dict(lines=[]), dict(lines=[{}]),
                        dict(lines=[dict(text="abc", confidence=99)]), dict(corrected_values={})]:
            result = self.replay("FSSAI 10026000000001", **changes)
            self.assertEqual(result["status"], "NOT_EVALUATED")
            self.assertEqual(sum(result["excluded"].values()), 1)

    def test_replay_no_confidence_or_conflicting_digits(self):
        result = self.replay(lines=[dict(text="FSSAI 10026000000001")])
        self.assertEqual(result["default_to_experimental"]["review_match"]["review_match"], 1)
        result = self.replay("FSSAI 10026000000001", "FSSAI 10026000000002")
        self.assertEqual(result["default_to_experimental"]["conflict"]["conflict"], 1)
