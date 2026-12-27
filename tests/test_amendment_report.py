import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.source_watch import amendment_report, observe


class AmendmentReport(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = "PC-04"
        self.registry = {"items": []}

    def record(self, text):
        body = b"bad" if text is None else b"%PDF-1.4\n" + text + b"\n%%EOF"
        return observe(self.root, self.source, lambda _: body, enabled=True)

    def report(self, reader=bytes.decode):
        return amendment_report(self.root, self.source, self.registry, reader=reader)

    def test_history_survives_failures_and_reversions(self):
        for value in [b"one", None, b"two", b"two", b"one", None]:
            self.record(value)
        report = self.report()
        self.assertEqual(len(report["failed_at"]), 2)
        self.assertEqual(report["latest_observation"]["status"], "failed")
        first, second = report["changes"]
        self.assertIn("+two", first["diff"])
        self.assertEqual(first["before"], second["after"])
        self.assertEqual(report["last_good_digest"], second["after"])

    def test_no_text_still_needs_review(self):
        self.record(b"one")
        self.record(b"two")
        for text, status in [("", "unavailable"), ("same", "same_extracted_text")]:
            report = self.report(lambda _, value=text: value)
            self.assertTrue(report["review_only"])
            self.assertEqual(report["changes"][0]["text_status"], status)

    def test_corruption_and_invalid_paths(self):
        self.record(b"one")
        digest = self.report()["last_good_digest"]
        (self.root / self.source / digest).write_bytes(b"tampered")
        with self.assertRaises(ValueError):
            self.report()
        with self.assertRaises(ValueError):
            amendment_report(self.root, "../", self.registry)

    def test_version_diff_is_read_only_and_scoped(self):
        self.record(b"one")
        item = dict(rule_id="R-10", source_code=self.source, version=2, state="draft",
                    active=False, approval_status="PENDING_HUMAN_REVIEW",
                    definition={"effective_from": "2030-01-01", "channel": "online"})
        self.registry["items"] = [
            item, dict(item, version=1, source_code="PC-01", definition={"channel": "all"}),
            dict(item, version=4), dict(item, rule_id="R-11", source_code="PC-02"),
        ]
        current, gap = self.report()["referencing_versions"]
        self.assertEqual(current["changes"]["channel"], {"before": "all", "after": "online"})
        self.assertEqual(gap["baseline"], "missing")
        self.assertFalse(item["active"])
        self.registry["items"].append(item)
        with self.assertRaises(ValueError):
            self.report()

    def test_failed_baseline(self):
        self.record(None)
        self.assertIsNone(self.report()["last_good_digest"])
        self.assertEqual(self.report()["changes"], [])
