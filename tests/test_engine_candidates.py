"""Stdlib-compatible tests for centralized config validation and inactive R-01..R-13 candidates."""

import os
import unittest
from unittest.mock import patch

from backend.config import load_settings, validate_settings
from backend.engine_candidates import CANDIDATE_RULES, evaluate_usp_candidate


class ConfigTests(unittest.TestCase):
    def test_defaults_and_aliases(self):
        with patch.dict(
            os.environ,
            {
                "APP_ENV": "development",
                "MINIO_SECURE": "false",
                "MAX_IMAGES_PER_ANALYSIS": "8",
                "MAX_UPLOAD_MB": "12",
                "ALLOWED_ORIGINS": "http://localhost:3000, http://127.0.0.1:3000",
                "OCR_LANGUAGES": "eng,hin",
            },
            clear=True,
        ):
            cfg = load_settings()
            self.assertFalse(cfg.minio_secure)
            self.assertEqual(cfg.max_images, 8)
            self.assertEqual(cfg.max_image_bytes, 12 * 1024 * 1024)
            self.assertEqual(cfg.ocr_languages, ("eng", "hin"))
            self.assertEqual(len(cfg.allowed_origins), 2)
            self.assertFalse(cfg.gemini_configured)
            self.assertEqual(validate_settings(cfg), [])

    def test_production_fails_closed_on_missing_security_settings(self):
        with patch.dict(
            os.environ,
            {
                "APP_ENV": "production",
                "LABELSURE_DEMO": "1",
                "COOKIE_SECURE": "false",
                "SESSION_SECRET": "short",
            },
            clear=True,
        ):
            errors = validate_settings(load_settings())
            self.assertTrue(any("LABELSURE_DEMO" in e for e in errors))
            self.assertTrue(any("COOKIE_SECURE" in e for e in errors))
            self.assertTrue(any("PostgreSQL" in e for e in errors))
            self.assertTrue(any("MINIO_ENDPOINT" in e for e in errors))
            self.assertTrue(any("SESSION_SECRET" in e for e in errors))
            self.assertTrue(any("HTTPS" in e for e in errors))


class CandidateRuleTests(unittest.TestCase):
    def test_all_13_candidates_present_and_strictly_inactive(self):
        ids = [r.rule_id for r in CANDIDATE_RULES]
        self.assertEqual(ids, [f"R-{i:02d}" for i in range(1, 14)])
        self.assertTrue(all(not r.active for r in CANDIDATE_RULES))
        self.assertTrue(all(r.approval_status == "Pending" for r in CANDIDATE_RULES))

    def test_r04_usp_pass_warning_and_unverified(self):
        ok = evaluate_usp_candidate("40.00", "INR", "120", "g", "0.33", "INR/g", 0.96)
        self.assertEqual(ok["status"], "PASS")
        self.assertFalse(ok["active"])

        kg_ok = evaluate_usp_candidate("100.00", "INR", "1", "kg", "0.10", "INR/g", 0.95)
        self.assertEqual(kg_ok["status"], "PASS")

        warn = evaluate_usp_candidate("40.00", "INR", "120", "g", "0.50", "INR/g", 0.96)
        self.assertEqual(warn["status"], "WARNING")

        low_conf = evaluate_usp_candidate("40.00", "INR", "120", "g", "0.33", "INR/g", 0.50)
        self.assertEqual(low_conf["status"], "UNVERIFIED")

        missing_unit = evaluate_usp_candidate("40.00", "INR", "120", "g", "0.33", "INR/mL", 0.96)
        self.assertEqual(missing_unit["status"], "UNVERIFIED")


if __name__ == "__main__":
    unittest.main()
