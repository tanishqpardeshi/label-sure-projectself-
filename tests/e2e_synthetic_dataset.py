"""Leak-free runner for LabelSure_Synthetic_v1 (SYNTHETIC dataset only).

Reuses the exact FastAPI contract from tests/e2e_phase3.py:
  - Never calls /api/sample or fixture recognition.
  - Never passes ground_truth.json, scenario names, expected values, or quality
    metadata to OCR engines or FastAPI.
  - Uploads each product's 3 panels with opaque filenames (panel_1.jpg..panel_3.jpg)
    into a single analysis.
  - Outputs predictions JSON keyed by product_id directly compatible with
    datasets/synthetic/LabelSure_Synthetic_v1/score.py.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import resource
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_DATASET = ROOT / "datasets" / "synthetic" / "LabelSure_Synthetic_v1"
HEADERS = {"X-LabelSure": "1"}


def _load_split_items(dataset_dir: Path, split: str) -> list[tuple[str, list[dict]]]:
    """Load ONLY product_id, split, path, and panel — never ground truth or scenario."""
    by_pid: dict[str, list[dict]] = defaultdict(list)
    with (dataset_dir / "manifest.csv").open(encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            if split != "all" and row["split"] != split:
                continue
            by_pid[row["product_id"]].append(
                {
                    "path": row["path"],
                    "panel": row["panel"],
                }
            )
    return [(pid, sorted(panels, key=lambda x: x["panel"])) for pid, panels in sorted(by_pid.items())]


def _run_api_mode(dataset_dir: Path, items: list[tuple[str, list[dict]]], base_url: str) -> tuple[dict, dict]:
    import httpx

    predictions: dict = {}
    timings_ms: dict[str, float] = {}
    with httpx.Client(base_url=base_url, timeout=60.0) as client:
        r = client.post("/api/demo", headers=HEADERS, json={"role": "manufacturer"})
        r.raise_for_status()
        for idx, (pid, panels) in enumerate(items, 1):
            t0 = time.perf_counter()
            # Opaque analysis title (no product name / scenario leaked!).
            created = client.post(
                "/api/analyses",
                headers=HEADERS,
                json={"name": f"Package {pid}", "context": {"jurisdiction": "IN"}},
            )
            created.raise_for_status()
            aid = created.json()["id"]

            for p_idx, panel in enumerate(panels, 1):
                img_bytes = (dataset_dir / panel["path"]).read_bytes()
                up = client.post(
                    f"/api/analyses/{aid}/images",
                    headers=HEADERS,
                    data={"panel": panel["panel"], "rotation": "0"},
                    files={"file": (f"panel_{p_idx}.jpg", img_bytes, "image/jpeg")},
                )
                up.raise_for_status()

            sub = client.post(
                f"/api/analyses/{aid}/submit",
                headers=HEADERS,
                json={"mode": "demo"},
            )
            sub.raise_for_status()

            deadline = time.monotonic() + 90.0
            detail = None
            while time.monotonic() < deadline:
                poll = client.get(f"/api/analyses/{aid}", headers=HEADERS)
                poll.raise_for_status()
                detail = poll.json()
                if detail["status"] in ("completed", "failed"):
                    break
                time.sleep(0.25)
            elapsed = round((time.perf_counter() - t0) * 1000.0, 1)
            timings_ms[pid] = elapsed
            predictions[pid] = detail or {"status": "timeout", "snapshot": {"fields": []}}
            status = (detail or {}).get("status", "timeout")
            n_fields = len(((detail or {}).get("snapshot") or {}).get("fields", []))
            print(f"  [api {idx}/{len(items)}] {pid}: {status} ({n_fields} fields, {elapsed}ms)", flush=True)
    return predictions, timings_ms


def _run_tesseract_baseline(png_bytes: bytes, image_id: str) -> dict:
    """Exact legacy Phase 3 raw Tesseract PSM 6 eng+hin with no preprocessing or crop re-OCR."""
    t0 = time.perf_counter()
    with Image.open(io.BytesIO(png_bytes)) as img:
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "PNG", compress_level=1)
        data = buf.getvalue()
    proc = subprocess.run(
        [
            "tesseract",
            "stdin",
            "stdout",
            "--tessdata-dir",
            str(ROOT / "backend" / "vision_models"),
            "-l",
            "eng+hin",
            "--psm",
            "6",
            "-c",
            "tessedit_create_tsv=1",
        ],
        input=data,
        capture_output=True,
        check=True,
        timeout=30,
        env={**os.environ, "OMP_THREAD_LIMIT": "1"},
    )
    rows: dict[tuple[str, ...], list] = {}
    for row in proc.stdout.decode("utf-8").splitlines():
        parts = row.split("\t", 11)
        if parts[0] != "5" or len(parts) != 12 or not parts[-1].strip():
            continue
        x, y, w, h = map(int, parts[6:10])
        rows.setdefault(tuple(parts[1:5]), []).append((x, y, x + w, y + h, parts[11], float(parts[10]) / 100.0))
    with Image.open(io.BytesIO(png_bytes)) as im:
        W, H = im.size
    lines = []
    for idx, toks in enumerate(rows.values()):
        xs, ys, xe, ye, words, scores = zip(*toks, strict=False)
        x0, y0, x1, y1 = min(xs), min(ys), max(xe), max(ye)
        lines.append(
            {
                "id": f"{image_id}-l{idx}",
                "image_id": image_id,
                "text": " ".join(words),
                "box": [x0 / W, y0 / H, (x1 - x0) / W, (y1 - y0) / H],
                "confidence": min(scores),
            }
        )
    return {
        "engine": "tesseract_baseline",
        "image_id": image_id,
        "lines": lines,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }


def _run_direct_mode(
    dataset_dir: Path,
    items: list[tuple[str, list[dict]]],
    engine: str,
) -> tuple[dict, dict]:
    from backend import vision, vision_multi

    predictions: dict = {}
    timings_ms: dict[str, float] = {}
    prev_engine = os.environ.get("OCR_ENGINE")
    prev_lang = os.environ.get("OCR_PADDLE_LANG")
    try:
        if engine == "tesseract_improved":
            os.environ["OCR_ENGINE"] = "tesseract"
            os.environ.pop("OCR_PADDLE_LANG", None)
        elif engine == "paddle_en":
            os.environ["OCR_ENGINE"] = "paddle"
            os.environ["OCR_PADDLE_LANG"] = "en"
        elif engine == "paddle_dev":
            os.environ["OCR_ENGINE"] = "paddle"
            os.environ["OCR_PADDLE_LANG"] = "devanagari"
        elif engine == "hybrid":
            os.environ["OCR_ENGINE"] = "hybrid"
            os.environ.pop("OCR_PADDLE_LANG", None)

        for idx, (pid, panels) in enumerate(items, 1):
            t0 = time.perf_counter()
            ocr_results = []
            images_meta = []
            for p_idx, panel in enumerate(panels, 1):
                raw_bytes = (dataset_dir / panel["path"]).read_bytes()
                opaque_name = f"panel_{p_idx}.jpg"
                opaque_id = f"{pid}_{p_idx}"
                png, info = vision.prepare(raw_bytes, opaque_name)
                if engine == "tesseract_baseline":
                    res = _run_tesseract_baseline(png, opaque_id)
                else:
                    res = vision.recognize(png, opaque_id, info)
                ocr_results.append(res)
                images_meta.append({"id": opaque_id, "panel": panel["panel"], **vision_multi.image_fingerprint(png)})

            fields = vision.extract(ocr_results)
            regions = [line for r in ocr_results for line in r["lines"]]
            multi = vision_multi.analyze_panel_set(images_meta, fields, ocr_results)
            elapsed = round((time.perf_counter() - t0) * 1000.0, 1)
            timings_ms[pid] = elapsed
            predictions[pid] = {
                "product_id": pid,
                "status": "completed",
                "snapshot": {
                    "id": pid,
                    "engines": [r["engine"] for r in ocr_results],
                    "fields": fields,
                    "regions": regions,
                    "notices": multi["notices"],
                    "multi_panel": multi,
                    "image_quality": {r["image_id"]: r.get("quality") for r in ocr_results if r.get("quality")},
                    "warnings": [w for r in ocr_results for w in r.get("warnings", [])],
                    "conflicts": [c for r in ocr_results for c in r.get("conflicts", [])],
                    "telemetry": [r["telemetry"] for r in ocr_results if r.get("telemetry")],
                },
            }
            print(f"  [{engine} {idx}/{len(items)}] {pid}: {len(fields)} fields, {elapsed}ms", flush=True)
    finally:
        if prev_engine is None:
            os.environ.pop("OCR_ENGINE", None)
        else:
            os.environ["OCR_ENGINE"] = prev_engine
        if prev_lang is None:
            os.environ.pop("OCR_PADDLE_LANG", None)
        else:
            os.environ["OCR_PADDLE_LANG"] = prev_lang
    return predictions, timings_ms


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", default=str(DEFAULT_DATASET))
    parser.add_argument("--split", choices=["development", "calibration", "test", "all"], required=True)
    parser.add_argument("--mode", choices=["api", "direct"], required=True)
    parser.add_argument(
        "--engine",
        choices=["fastapi", "tesseract_baseline", "tesseract_improved", "paddle_en", "paddle_dev", "hybrid"],
        default="fastapi",
    )
    parser.add_argument("--base-url", default=os.getenv("BASE_URL", "http://127.0.0.1:3000"))
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    dataset_dir = Path(args.dataset)
    items = _load_split_items(dataset_dir, args.split)
    print(f"Running mode={args.mode} engine={args.engine} split={args.split} ({len(items)} products)...", flush=True)
    if args.mode == "api":
        predictions, timings = _run_api_mode(dataset_dir, items, args.base_url)
    else:
        predictions, timings = _run_direct_mode(dataset_dir, items, args.engine)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(predictions, indent=2, ensure_ascii=False), encoding="utf-8")
    meta_path = out_path.with_suffix(".meta.json")
    peak_rss_mb = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 1)
    meta_path.write_text(
        json.dumps(
            {
                "dataset": "LabelSure_Synthetic_v1",
                "source_type": "SYNTHETIC",
                "mode": args.mode,
                "engine": args.engine,
                "split": args.split,
                "products": len(items),
                "timings_ms": timings,
                "peak_rss_mb": peak_rss_mb,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Saved {out_path} and {meta_path} (peak_rss={peak_rss_mb}MB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
