"""Reproducible multi-engine OCR benchmark for LabelSure Phase 4.

Compares:
  - tesseract_baseline : raw Tesseract PSM 6 (eng+hin), no Phase 4 preprocessing/re-OCR
  - tesseract_improved : backend.vision.recognize() with OCR_ENGINE=tesseract
  - paddle             : backend.vision.recognize() with OCR_ENGINE=paddle (requires Paddle venv + models)
  - hybrid             : backend.vision.recognize() with OCR_ENGINE=hybrid (requires Paddle venv + models)

Separates:
  1. Existing samples/ synthetic corpus (preserving Phase 3's 21/23 baseline)
  2. Newly generated Phase 4 synthetic regression suite (.local/benchmarks/synthetic_phase4)
  3. Optional real commercial manifest (--manifest <path>) — never fabricated

Usage:
  .venv/bin/python benchmarks/ocr_benchmark.py --engines tesseract_baseline,tesseract_improved --out .local/benchmarks/tess
  PADDLE_MODEL_DIR=.local/models/paddle .venv-paddle/bin/python benchmarks/ocr_benchmark.py --engines paddle,hybrid --out .local/benchmarks/paddle
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import resource
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import vision  # noqa: E402
from backend.calibration import character_error_rate, word_error_rate  # noqa: E402


def _find_font(size: int, devanagari: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [
            "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        ]
        if devanagari
        else [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
        ]
    )
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _render_card(lines: list[str], out_path: Path, *, size=(960, 520), bg=(252, 252, 250), fg=(20, 20, 20), font_size=34, devanagari=False, fmt="PNG", quality=88, blur=0.0, skew=0.0, rotate90=False, dark_factor=1.0, glare=False) -> None:
    img = Image.new("RGB", size, bg)
    draw = ImageDraw.Draw(img)
    font = _find_font(font_size, devanagari=devanagari)
    y = 48
    for line in lines:
        draw.text((48, y), line, fill=fg, font=font)
        y += font_size + 26
    if glare:
        # Darker card frame with a localized bright specular blowout over one corner.
        img_bg = Image.new("RGB", size, (150, 145, 138))
        d2 = ImageDraw.Draw(img_bg)
        y2 = 48
        for line in lines:
            d2.text((48, y2), line, fill=(20, 20, 20), font=font)
            y2 += font_size + 26
        d2.ellipse((size[0] // 2, 16, size[0] - 40, size[1] // 2), fill=(255, 255, 255))
        img = img_bg.filter(ImageFilter.GaussianBlur(0.8))
    if dark_factor < 1.0:
        img = img.point(lambda p: int(p * dark_factor))
    if blur > 0:
        img = img.filter(ImageFilter.GaussianBlur(blur))
    if skew != 0:
        img = img.rotate(skew, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=bg)
    if rotate90:
        img = img.rotate(-90, expand=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "JPEG":
        img.save(out_path, "JPEG", quality=quality)
    else:
        img.save(out_path, "PNG")


def generate_phase4_synthetic(out_dir: Path) -> list[dict]:
    """Generate explicitly labelled synthetic regression fixtures covering Section 8 cases."""
    out_dir.mkdir(parents=True, exist_ok=True)
    specs = [
        ("p4_qty_250g.png", ["Product: Roasted Almonds", "Net wt: 250 g", "MRP: Rs. 199.00"], {"product_name": ["Roasted Almonds", ""], "net_quantity": ["250", "g"], "mrp": ["199.00", "INR"]}, "snacks", "eng", "clean", {"fmt": "PNG"}),
        ("p4_qty_250g_jpg.jpg", ["Product: Salted Cashews", "Net wt: 250 g", "MRP: INR 240.50"], {"product_name": ["Salted Cashews", ""], "net_quantity": ["250", "g"], "mrp": ["240.50", "INR"]}, "snacks", "eng", "clean", {"fmt": "JPEG", "quality": 72, "font_size": 28}),
        ("p4_qty_500ml.png", ["Product: Orange Juice", "Net vol: 500 mL", "MRP: Rs. 85.00"], {"product_name": ["Orange Juice", ""], "net_quantity": ["500", "mL"], "mrp": ["85.00", "INR"]}, "beverages", "eng", "clean", {}),
        ("p4_qty_1kg.png", ["Product: Whole Wheat Flour", "Net weight: 1 kg", "MRP: INR 62.00"], {"product_name": ["Whole Wheat Flour", ""], "net_quantity": ["1", "kg"], "mrp": ["62.00", "INR"]}, "grocery", "eng", "clean", {}),
        ("p4_price_rupee.png", ["Product: Masala Oats", "MRP: ₹ 50.00 (incl. of all taxes)", "Batch: B812"], {"product_name": ["Masala Oats", ""], "mrp": ["50.00", "INR"], "batch": ["B812", ""]}, "grocery", "eng", "clean", {}),
        ("p4_price_rs.png", ["Product: Marie Biscuits", "MRP: Rs. 50.00", "Net Quantity: 100 g"], {"product_name": ["Marie Biscuits", ""], "mrp": ["50.00", "INR"], "net_quantity": ["100", "g"]}, "biscuits", "eng", "clean", {}),
        ("p4_price_100.png", ["Product: Almond Soap", "MRP: ₹100.00", "Batch: O0I1B8"], {"product_name": ["Almond Soap", ""], "mrp": ["100.00", "INR"], "batch": ["O0I1B8", ""]}, "cosmetics", "eng", "clean", {}),
        ("p4_hindi_dev.png", ["शुद्ध मात्रा: १२० ग्राम", "MRP: Rs. 40.00", "मूल देश: भारत"], {"net_quantity": ["120", "g"], "mrp": ["40.00", "INR"], "origin": ["भारत", ""]}, "snacks", "eng+hin", "clean", {"devanagari": True}),
        ("p4_multipack.png", ["Product: Energy Bars", "Net Quantity: 4 x 50 g", "MRP: Rs. 160.00"], {"product_name": ["Energy Bars", ""], "net_quantity": ["200", "g"], "mrp": ["160.00", "INR"]}, "snacks", "eng", "clean", {}),
        ("p4_ambiguous_date.png", ["Product: Yogurt Cup", "Mfd: 03/05/2026", "MRP: Rs. 35.00"], {"product_name": ["Yogurt Cup", ""], "manufacture_date": ["", ""], "mrp": ["35.00", "INR"]}, "dairy", "eng", "clean", {}),
        ("p4_multi_price.png", ["Product: Dish Gel", "MRP: Rs. 60.00 Rs. 50.00", "Net vol: 250 mL"], {"product_name": ["Dish Gel", ""], "mrp": ["", ""], "net_quantity": ["250", "mL"]}, "household", "eng", "clean", {}),
        ("p4_promo_qty.png", ["Product: Tea Pack", "Net wt: 200 g + 50 g extra", "MRP: Rs. 120.00"], {"product_name": ["Tea Pack", ""], "net_quantity": ["", "g"], "mrp": ["120.00", "INR"]}, "beverages", "eng", "clean", {}),
        ("p4_decimal_comma.png", ["Product: Imported Pasta", "MRP: Rs. 100,00", "Country of origin: Italy"], {"product_name": ["Imported Pasta", ""], "mrp": ["", ""], "origin": ["Italy", ""]}, "imported", "eng", "clean", {}),
        ("p4_explicit_meta.png", ["Brand: DemoCo", "Variant: Mint", "Allergens: Wheat", "Serving size: 30 g", "PIN: 110001"], {"brand": ["DemoCo", ""], "variant": ["Mint", ""], "allergens": ["Wheat", ""], "nutrition_serving_size": ["30 g", ""], "postal_code": ["110001", ""]}, "snacks", "eng", "clean", {}),
        ("p4_skewed.png", ["Product: Honey Oats", "Net Quantity: 300 g", "MRP: Rs. 150.00"], {"product_name": ["Honey Oats", ""], "net_quantity": ["300", "g"], "mrp": ["150.00", "INR"]}, "grocery", "eng", "skewed", {"skew": 5.0}),
        ("p4_blurry.jpg", ["Product: Cream Biscuits", "Net Quantity: 150 g", "MRP: Rs. 30.00"], {"product_name": ["Cream Biscuits", ""], "net_quantity": ["150", "g"], "mrp": ["30.00", "INR"]}, "biscuits", "eng", "blurry", {"fmt": "JPEG", "blur": 2.4}),
        ("p4_lowlight.jpg", ["Product: Dark Cocoa", "Net Quantity: 100 g", "MRP: Rs. 95.00"], {"product_name": ["Dark Cocoa", ""], "net_quantity": ["100", "g"], "mrp": ["95.00", "INR"]}, "grocery", "eng", "low_light", {"fmt": "JPEG", "dark_factor": 0.25}),
        ("p4_glare.png", ["Product: Milk Powder", "Net Quantity: 500 g", "MRP: Rs. 210.00"], {"product_name": ["Milk Powder", ""], "net_quantity": ["500", "g"], "mrp": ["210.00", "INR"]}, "dairy", "eng", "glare", {"glare": True}),
    ]
    entries = []
    for fname, lines, expected, cat, lang, qual, kw in specs:
        dest = out_dir / fname
        _render_card(lines, dest, **kw)
        entries.append(
            {
                "product_id": Path(fname).stem,
                "image_path": str(dest),
                "side": "Front",
                "category": cat,
                "languages": lang.split("+"),
                "quality_label": qual,
                "source_type": "synthetic",
                "split": "test",
                "expected_fields": expected,
            }
        )
    return entries


def load_existing_samples() -> list[dict]:
    samples_dir = ROOT / "samples"
    truth = json.loads((samples_dir / "ground_truth.json").read_text(encoding="utf-8"))
    entries = []
    for name, expected in truth.items():
        if name == "blank.png":
            continue
        entries.append(
            {
                "product_id": f"sample_{Path(name).stem}",
                "image_path": str(samples_dir / name),
                "side": "Back" if name in ("back.png", "warning.png", "conflict.png") else "Front",
                "category": "snacks",
                "languages": ["eng", "hin"] if "mixed" in name else ["eng"],
                "quality_label": "clean",
                "source_type": "synthetic_existing",
                "split": "baseline",
                "expected_fields": expected,
            }
        )
    return entries


def _run_tesseract_baseline(png_bytes: bytes, image_id: str) -> dict:
    """Exact legacy Phase 3 baseline: raw PSM 6 eng+hin with zero Phase 4 re-OCR/preprocessing."""
    import io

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
        rows.setdefault(tuple(parts[1:5]), []).append((parts[11], float(parts[10]) / 100.0))
    lines = [
        {
            "id": f"b-{idx}",
            "image_id": image_id,
            "text": " ".join(w for w, _ in toks),
            "confidence": min(s for _, s in toks),
        }
        for idx, toks in enumerate(rows.values())
    ]
    return {"engine": "tesseract_baseline", "lines": lines, "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1)}


def _run_engine(engine_mode: str, png_bytes: bytes, info: dict, image_id: str) -> dict:
    if engine_mode == "tesseract_baseline":
        return _run_tesseract_baseline(png_bytes, image_id)
    prev = os.environ.get("OCR_ENGINE")
    os.environ["OCR_ENGINE"] = "tesseract" if engine_mode == "tesseract_improved" else engine_mode
    try:
        return vision.recognize(png_bytes, image_id, info)
    finally:
        if prev is None:
            os.environ.pop("OCR_ENGINE", None)
        else:
            os.environ["OCR_ENGINE"] = prev


def _evaluate_suite(suite_name: str, entries: list[dict], engine_mode: str) -> tuple[dict, list[dict]]:
    latencies = []
    field_rows = []
    exact_fields = 0
    total_fields = 0
    exact_products = 0
    false_pass = 0
    unverified_fields = 0
    tp = fp = fn = 0
    cer_vals = []
    wer_vals = []
    by_lang: dict[str, list[bool]] = defaultdict(list)
    by_cat: dict[str, list[bool]] = defaultdict(list)
    by_qual: dict[str, list[bool]] = defaultdict(list)

    for entry in entries:
        img_path = Path(entry["image_path"])
        raw_bytes = img_path.read_bytes()
        png, info = vision.prepare(raw_bytes, img_path.name)
        res = _run_engine(engine_mode, png, info, img_path.name)
        latencies.append(float(res.get("elapsed_ms", 0.0)))
        extracted = vision.extract([res])
        found_map = {}
        for f in extracted:
            found_map.setdefault(f["key"], f)

        product_ok = True
        lang_tag = "+".join(entry["languages"])
        for key, (exp_val, exp_unit) in entry["expected_fields"].items():
            total_fields += 1
            pred_f = found_map.get(key)
            pred_val = pred_f["value"] if pred_f else ""
            pred_unit = pred_f["unit"] if pred_f else ""
            pred_conf = pred_f["confidence"] if pred_f else None
            pred_issue = pred_f["issue"] if pred_f else ""

            matched = (pred_val == exp_val and (pred_unit == exp_unit or (exp_val == "" and exp_unit == "")))
            if matched:
                exact_fields += 1
            else:
                product_ok = False

            # Conservative safety accounting: an unexpected value at >=0.85 with no issue counts as false-pass.
            if exp_val == "" and pred_val != "" and not pred_issue and (pred_conf or 0) >= 0.85:
                false_pass += 1
            elif exp_val != "" and pred_val != "" and not matched and not pred_issue and (pred_conf or 0) >= 0.85:
                false_pass += 1

            is_unverified = (pred_val == "" or bool(pred_issue) or (pred_conf is not None and pred_conf < 0.85))
            if is_unverified:
                unverified_fields += 1

            if exp_val != "":
                if matched:
                    tp += 1
                elif pred_val != "":
                    fp += 1
                else:
                    fn += 1
                cer_vals.append(character_error_rate(exp_val, pred_val))
                wer_vals.append(word_error_rate(exp_val, pred_val))

            by_lang[lang_tag].append(matched)
            by_cat[entry["category"]].append(matched)
            by_qual[entry["quality_label"]].append(matched)

            field_rows.append(
                {
                    "suite": suite_name,
                    "engine": engine_mode,
                    "image": img_path.name,
                    "category": entry["category"],
                    "language": lang_tag,
                    "quality": entry["quality_label"],
                    "field": key,
                    "expected": f"{exp_val} {exp_unit}".strip(),
                    "predicted": f"{pred_val} {pred_unit}".strip(),
                    "confidence": "" if pred_conf is None else round(pred_conf, 4),
                    "issue": pred_issue,
                    "exact_match": matched,
                    "elapsed_ms": res.get("elapsed_ms", 0.0),
                }
            )
        if product_ok:
            exact_products += 1

    sorted_lat = sorted(latencies)
    p95 = sorted_lat[min(len(sorted_lat) - 1, int(round(0.95 * (len(sorted_lat) - 1))))] if sorted_lat else 0.0
    peak_rss_mb = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 1)
    prec = tp / (tp + fp) if (tp + fp) else None
    rec = tp / (tp + fn) if (tp + fn) else None
    f1 = (2 * prec * rec) / (prec + rec) if (prec and rec) else None

    def _ratio_map(groups):
        return {k: f"{sum(v)}/{len(v)} ({round(100*sum(v)/len(v), 1)}%)" for k, v in sorted(groups.items())}

    summary = {
        "suite": suite_name,
        "engine": engine_mode,
        "images": len(entries),
        "products_exact": f"{exact_products}/{len(entries)}",
        "fields_exact": f"{exact_fields}/{total_fields}",
        "field_accuracy_pct": round(100 * exact_fields / max(1, total_fields), 1),
        "cer_mean": round(statistics.mean(cer_vals), 4) if cer_vals else None,
        "wer_mean": round(statistics.mean(wer_vals), 4) if wer_vals else None,
        "precision": round(prec, 4) if prec is not None else None,
        "recall": round(rec, 4) if rec is not None else None,
        "f1": round(f1, 4) if f1 is not None else None,
        "false_pass_count": false_pass,
        "unverified_count": unverified_fields,
        "unverified_rate_pct": round(100 * unverified_fields / max(1, total_fields), 1),
        "latency_mean_ms": round(statistics.mean(latencies), 1) if latencies else 0.0,
        "latency_median_ms": round(statistics.median(latencies), 1) if latencies else 0.0,
        "latency_p95_ms": round(p95, 1),
        "peak_rss_mb": peak_rss_mb,
        "by_language": _ratio_map(by_lang),
        "by_category": _ratio_map(by_cat),
        "by_quality": _ratio_map(by_qual),
    }
    return summary, field_rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Run reproducible LabelSure OCR benchmarks.")
    parser.add_argument("--engines", default="tesseract_baseline,tesseract_improved")
    parser.add_argument("--out", default=".local/benchmarks/latest")
    parser.add_argument("--manifest", default="", help="Optional real-world manifest JSON path.")
    parser.add_argument("--skip-phase4-synthetic", action="store_true")
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    engines = [e.strip() for e in args.engines.split(",") if e.strip()]

    suites: list[tuple[str, list[dict]]] = [("existing_samples_synthetic", load_existing_samples())]
    if not args.skip_phase4_synthetic:
        synth_dir = out_dir / "synthetic_phase4"
        suites.append(("phase4_regression_synthetic", generate_phase4_synthetic(synth_dir)))
    if args.manifest:
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        base = Path(args.manifest).parent
        real_entries = []
        for entry in manifest.get("entries", []):
            p = Path(entry["image_path"])
            if not p.is_absolute():
                p = base / p
            if p.is_file():
                real_entries.append({**entry, "image_path": str(p)})
        suites.append(("real_commercial_manifest", real_entries))

    summaries = []
    all_rows = []
    for suite_name, entries in suites:
        if not entries:
            continue
        for eng in engines:
            print(f"Running {suite_name} :: {eng} ({len(entries)} images)...", flush=True)
            summary, rows = _evaluate_suite(suite_name, entries, eng)
            summaries.append(summary)
            all_rows.extend(rows)
            print(
                f"  -> fields={summary['fields_exact']} ({summary['field_accuracy_pct']}%) "
                f"false_pass={summary['false_pass_count']} mean={summary['latency_mean_ms']}ms "
                f"p95={summary['latency_p95_ms']}ms rss={summary['peak_rss_mb']}MB",
                flush=True,
            )

    (out_dir / "results.json").write_text(
        json.dumps({"summaries": summaries, "real_world_count": sum(s["images"] for s in summaries if s["suite"] == "real_commercial_manifest")}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    if all_rows:
        with (out_dir / "fields.csv").open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(all_rows[0].keys()))
            writer.writeheader()
            writer.writerows(all_rows)

    md_lines = [
        "# OCR Benchmark Run",
        "",
        "| Suite | Engine | Images | Fields Exact | Accuracy | CER | WER | F1 | False Pass | Unverified | Mean ms | Median ms | P95 ms | Peak RSS MB |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for s in summaries:
        md_lines.append(
            f"| {s['suite']} | {s['engine']} | {s['images']} | {s['fields_exact']} | {s['field_accuracy_pct']}% | "
            f"{s['cer_mean']} | {s['wer_mean']} | {s['f1']} | {s['false_pass_count']} | {s['unverified_count']} ({s['unverified_rate_pct']}%) | "
            f"{s['latency_mean_ms']} | {s['latency_median_ms']} | {s['latency_p95_ms']} | {s['peak_rss_mb']} |"
        )
    (out_dir / "summary.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    print(f"Saved results to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
