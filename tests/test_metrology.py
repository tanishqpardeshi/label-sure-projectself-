import tempfile
import unittest
from pathlib import Path

from PIL import Image

from benchmarks.metrology import EXPECTED, assisted, audit, compare, crop, polygon

BOX = [0, 0, 1, 0, 1, 1, 0, 1]


class Metrology(unittest.TestCase):
    def test_geometry(self):
        patch, original = crop(Image.new("RGB", (40, 80)), BOX)
        self.assertEqual(patch.size, (80, 40))
        self.assertEqual(original(.5, .5), (20, 40))
        for coords in ([0]*8, [0, 0, 1, 1, 1, 0, 0, 1], [float("nan"), *BOX[1:]]):
            with self.assertRaises(ValueError):
                polygon(coords, (10, 10))

    def test_overlap(self):
        self.assertEqual([sum(v) for v in EXPECTED.values()], [3799, 961])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            products = {}
            for split in EXPECTED:
                for kind in ("images", "labels"):
                    (root / kind / split).mkdir(parents=True)
                key = f"images/{split}/a.jpg"
                products[key] = "same"
                Image.new("RGB", (20, 10)).save(root / key)
                (root / "labels" / split / "a.txt").write_text("6 0 0 1 0 1 1 0 1")
            report = audit(root, products)
            self.assertEqual((report["exact_repeats"], report["near_overlap"],
                              report["product_overlap"]), (1, 1, 1))
            self.assertFalse(report["matches_card"])

    def test_fallback(self):
        image = Image.new("RGB", (20, 10))

        def read(im):
            return {"mrp": {"value": str(im.width)}}

        self.assertEqual(assisted(image, read, [(6, [0]*8)]), read(image))
        result = assisted(image, read, [(6, [x/2 for x in BOX])])
        self.assertIn("issue", result["mrp"])

    def test_paired(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.png"
            Image.new("RGB", (20, 10)).save(path)
            sample = dict(path=path, authorized=True, verified=True, truth={"mrp": "40"}, split="val")
            engines = {"a": lambda _: {"mrp": dict(value="40", confidence=.95)},
                       "b": lambda _: {"mrp": dict(value="41", confidence=.95)}}
            scores = compare([sample], engines)
            self.assertEqual(scores["a"]["fields"]["mrp"]["precision"], 1)
            self.assertEqual(scores["b"]["fields"]["mrp"]["recall"], 0)
            with self.assertRaises(ValueError):
                compare([dict(sample, split="test")], engines)
