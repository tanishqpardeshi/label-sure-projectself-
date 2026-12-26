import unittest

from backend import compliance
from backend.vision_fields import extract


def panel(*texts):
    return {"lines": [{"id": str(i), "text": t, "confidence": .98 - i * .1}
                      for i, t in enumerate(texts)]}


class LicenceReview(unittest.TestCase):
    def test_compact(self):
        result = extract([panel("FSSAILic.No.10026000000001")], review_licences=True)
        self.assertEqual(result[0]["value"], "10026000000001")
        self.assertEqual(result[0]["raw"], "FSSAILic.No.10026000000001")

    def test_split_needs_review(self):
        sample = panel("fssat", "LIC. No. 10026000000001")
        self.assertFalse(extract([sample]))
        item = extract([sample], review_licences=True)[0]
        self.assertEqual(item["region_ids"], ["0", "1"])
        self.assertAlmostEqual(item["confidence"], .88)
        self.assertEqual(item["raw"], "fssat\nLIC. No. 10026000000001")
        self.assertTrue(item["issue"])

    def test_no_guess(self):
        for samples in ([panel("FSSAT"), panel("LIC. No. 10026000000001")],
                        [panel("FSSAT", "10026000000001")],
                        [panel("FSSAT", "LIC. No. 1O026000000001")]):
            self.assertFalse(extract(samples, review_licences=True))

    def test_format_is_separate_from_registry(self):
        fixture = compliance.build_rule_fixtures("R-12")[0]
        result = compliance.evaluate_sandbox([fixture["rule"]], fixture["fields"],
                                             fixture["context"], fixture["regions"])
        details = result["draft_simulation_findings"][0]["details"]
        self.assertTrue(details["format_valid"])
        self.assertEqual(details["registry_status"], "UNVERIFIED")
        self.assertFalse(details["registry_lookup_performed"])
