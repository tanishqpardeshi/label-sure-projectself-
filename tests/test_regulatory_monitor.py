import unittest
from copy import deepcopy
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from backend.compliance import DRAFT_REGULATORY_RULES
from backend.regulatory_monitor import LIMIT, _download, poll, rollback_preview


class MonitorTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_disabled_and_unregistered(self):
        download = Mock()
        self.assertEqual(next(poll(self.root, ["PC-04"], download=download))["status"], "disabled")
        for codes in [["PC-04", "UNKNOWN"], ["BIS-01"]]:
            with self.assertRaises(ValueError):
                next(poll(self.root, codes, enabled=True, download=download))
        download.assert_not_called()
        self.assertFalse(list(self.root.iterdir()))

    @patch("backend.regulatory_monitor.time.sleep")
    def test_schedule_and_failure_recovery(self, sleep):
        download = Mock(side_effect=[b"%PDF-1.4 first %%EOF", TimeoutError(), b"%PDF-1.4 next %%EOF"])
        codes = ["FS-01", "FS-02"]
        cycles = poll(self.root, codes, enabled=True, interval_hours=24, download=download)
        for expected in ("initial", "failed", "review"):
            self.assertEqual(next(cycles)["sources"], dict.fromkeys(codes, expected))
        sleep.assert_called_with(86400)
        self.assertEqual(download.call_count, 3)

    @patch("backend.regulatory_monitor.HTTPSConnection")
    def test_redirect_size_and_truncation(self, connection):
        response = connection.return_value.getresponse.return_value
        response.headers.get_content_type.return_value = "application/pdf"
        response.read.return_value = b"short"
        for status, size in [(302, 0), (200, LIMIT + 1), (200, 100)]:
            response.status, response.length = status, size
            with self.assertRaises(ValueError):
                _download("https://consumeraffairs.gov.in/example.pdf")
        self.assertEqual(connection.return_value.close.call_count, 3)

    def test_single_cycle_and_interval_guard(self):
        download = Mock(return_value=b"%PDF-1.4 test %%EOF")
        with self.assertRaises(ValueError):
            next(poll(self.root, ["PC-04"], enabled=True, interval_hours=0, download=download))
        self.assertEqual(len(list(poll(self.root, ["PC-04"], enabled=True, download=download))), 1)
        download.assert_called_once()


class RollbackTests(unittest.TestCase):
    def setUp(self):
        definition = dict(DRAFT_REGULATORY_RULES[0], version=1)
        self.old = dict(rule_id="R-01", version=1, state="superseded", active=False,
                        approval_status="SUPERSEDED", published_at="2021-01-01", definition=definition)
        self.current = dict(rule_id="R-01", version=2, state="published", active=True,
                            approval_status="ACTIVE", definition=dict(definition, version=2))
        self.registry = {"items": [self.old, self.current]}

    def preview(self):
        return rollback_preview(self.registry, "R-01", 1, date(2026, 12, 27))

    def test_immutable_rehearsal(self):
        original = deepcopy(self.registry)
        report = self.preview()
        self.assertTrue(report["fixtures"]["valid"])
        self.assertIsNone(report["technical_issue"])
        self.assertFalse(report["activation_allowed"])
        self.assertEqual(original, self.registry)

    def test_expired_rule(self):
        self.old["definition"]["effective_to"] = "2022-01-01"
        self.assertIn("effective window", self.preview()["technical_issue"])

    def test_reject_ambiguous_or_unpublished(self):
        self.registry["items"].append(self.current)
        with self.assertRaises(ValueError):
            self.preview()
        self.registry["items"].pop()
        self.old["state"] = "draft"
        with self.assertRaises(ValueError):
            self.preview()
