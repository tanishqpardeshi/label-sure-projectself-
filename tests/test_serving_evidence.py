import unittest

from backend.vision_fields import extract


class ServingEvidence(unittest.TestCase):
    def test_separated_numbers_need_unit_confirmation(self):
        for text, review in [("30 6", True), ("12.5 9", True), ("30 g", False), ("250 mL", False)]:
            line = dict(id="portion", text="Serving size: " + text, confidence=.98)
            item = extract([{"lines": [line]}])[0]
            self.assertEqual(item["value"], text)
            self.assertEqual(bool(item["issue"]), review)
            self.assertEqual(item["region_ids"], ["portion"])
