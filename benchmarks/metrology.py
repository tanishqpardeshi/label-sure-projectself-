"""Offline evaluation only. Never downloads weights or reads a frozen test split."""
import io
import json
import math
import sys
from collections import Counter
from pathlib import Path
from time import perf_counter, process_time

from PIL import Image

from backend.calibration import evaluate_predictions
from backend.dataset import check_leakage
from backend.vision_multi import image_fingerprint

REVISION = "93082956d77a52ef105e81711f904e7c535fac31"
FIELDS = ("consumer_contact", "origin", "use_by", "product_name", "manufacturer",
          "manufacture_date", "mrp", "net_quantity", "unit_price")
EXPECTED = {"train": [515, 119, 481, 413, 494, 527, 586, 574, 90],
            "val": [123, 40, 120, 114, 118, 134, 142, 140, 30]}


def polygon(coords, size):
    if len(coords) != 8 or not all(0 <= x <= 1 for x in coords):
        raise ValueError("Expected four normalized corners")
    points = [(x * size[0], y * size[1]) for x, y in zip(coords[::2], coords[1::2], strict=True)]
    turns = []
    for i, (x, y) in enumerate(points):
        u, v = points[(i+1) % 4]
        a, b = points[(i+2) % 4]
        turns.append((u-x)*(b-v) - (v-y)*(a-u))
    if not (min(turns) > 0 or max(turns) < 0):
        raise ValueError("Degenerate or crossed box")
    return points if turns[0] > 0 else [points[0], *points[:0:-1]]


def crop(image, coords):
    """Return a rectified patch and its normalized-patch to pixel transform."""
    p = polygon(coords, image.size)
    if math.dist(p[0], p[1]) < math.dist(p[1], p[2]):
        p = p[1:] + p[:1]
    a, b, c, d = p
    size = (round(math.dist(a, b)), round(math.dist(a, d)))
    if min(size) < 2:
        raise ValueError("Box too small")

    def original(u, v):
        return tuple((1-u)*(1-v)*a[i] + u*(1-v)*b[i] + u*v*c[i] + (1-u)*v*d[i]
                     for i in (0, 1))

    quad = tuple(k for pair in (a, d, c, b) for k in pair)
    return image.transform(size, Image.Transform.QUAD, quad, Image.Resampling.BILINEAR), original


def audit(root, products):
    entries, counts, images = [], {}, {}
    for split in EXPECTED:
        labels = root / "labels" / split
        files = sorted((root / "images" / split).glob("*.jpg"))
        if not files or {p.stem for p in files} != {p.stem for p in labels.glob("*.txt")}:
            raise ValueError("Missing images or unmatched labels")
        images[split] = len(files)
        counter = Counter()
        for path in files:
            key = path.relative_to(root).as_posix()
            fp = image_fingerprint(path.read_bytes())
            entries.append(dict(fp, split=split, image_path=key, product_id=products.get(key, key)))
            with Image.open(path) as image:
                image.load()
                for line in (labels / path.with_suffix(".txt").name).read_text().splitlines():
                    category, *coords = line.split()
                    if int(category) not in range(len(FIELDS)):
                        raise ValueError("Unknown class")
                    polygon(list(map(float, coords)), image.size)
                    counter[int(category)] += 1
        counts[split] = [counter[i] for i in range(len(FIELDS))]
    missing = sum(not products.get(e["image_path"]) for e in entries)
    leakage = check_leakage(entries)
    return dict(images=images, counts=counts, fields=FIELDS,
                matches_card=counts == EXPECTED and images == {"train": 635, "val": 159},
                exact_repeats=len(entries)-len({e["sha256"] for e in entries}),
                missing_product_ids=missing, product_overlap=len(leakage["product_overlaps"]),
                near_overlap=len(leakage["near_duplicate_overlaps"]))


def assisted(image, recognize, detections):
    """Consume model predictions only. Preserve baseline on conflicts for review."""
    result = recognize(image)
    for category, coords in detections:
        if category not in range(len(FIELDS)):
            continue
        key = FIELDS[category]
        try:
            patch, original = crop(image, coords)
        except ValueError:
            continue
        candidate = recognize(patch).get(key)
        if not candidate or candidate.get("issue") or not candidate.get("value"):
            continue
        prior = result.get(key) or {}
        if prior.get("value") and prior["value"] != candidate["value"]:
            result[key] = dict(prior, issue="Conflicting panel values")
        elif not prior.get("value") and not prior.get("issue"):
            corners = [original(u, v) for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))]
            result[key] = dict(candidate, crop_pixels=corners)
    return result


def read_fields(image):
    from backend import vision

    buf = io.BytesIO()
    image.save(buf, format="PNG")
    result = vision.recognize(buf.getvalue(), "validation", {})
    fields = {}
    for f in vision.extract([result]):
        key = f["key"]
        fields[key] = dict(f, issue="Multiple candidates") if key in fields else f
    return fields


def yolo_adapter(model):
    """Caller supplies a loaded, authorized OBB model in dataset class order."""
    def run(image):
        boxes = model.predict(image, device="cpu", verbose=False)[0].obb
        if boxes is None:
            return read_fields(image)
        predictions = [(int(k), points.flatten().tolist())
                       for k, points in zip(boxes.cls.tolist(), boxes.xyxyxyxyn, strict=True)]
        return assisted(image, read_fields, predictions)
    return run


def compare(samples, engines):
    """Run callable adapters on identical authorized validation inputs."""
    if not samples or any(s.get("split") != "val" or s.get("authorized") is not True
                          or s.get("verified") is not True or not s.get("truth") for s in samples):
        raise ValueError("Need authorized, transcribed validation samples")
    reports = {}
    for name, engine in engines.items():
        rows = {}
        wall = cpu = 0.
        for sample in samples:
            with Image.open(sample["path"]) as image:
                start, clock = perf_counter(), process_time()
                fields = engine(image.convert("RGB"))
                wall += perf_counter() - start
                cpu += process_time() - clock
            for key, expected in sample["truth"].items():
                field = fields.get(key) or {}
                value = str(field.get("value") or "")
                unknown = not value or bool(field.get("issue")) or (field.get("confidence") or 0) < .85
                rows.setdefault(key, []).append(dict(expected_value=expected,
                    predicted_value="" if unknown else value, status="UNVERIFIED" if unknown else "PASS"))
        scores = {}
        for key, records in rows.items():
            metrics = evaluate_predictions(records)
            scores[key] = {k: metrics[k] for k in ("n_samples", "precision", "recall",
                                                    "exact_match", "unverified_rate")}
        reports[name] = dict(wall_s=wall, process_cpu_s=cpu, fields=scores)
    return reports


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    groups = json.loads(Path(sys.argv[2]).read_text()) if len(sys.argv) > 2 else {}
    print(json.dumps(audit(folder, groups), indent=2))
