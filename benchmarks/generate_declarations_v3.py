"""Synthetic Indian packaging declaration generator: LabelSure_Declarations_v3.

Deliberately independent of backend OCR/extraction code (zero backend imports).
Uses exclusively fictional brands/products and synthetic FSSAI placeholders
(10000000000XXX) so no real licences or consumer contact details appear.

Every record is stamped `dataset_type="SYNTHETIC"` and
`separate_from_real_evaluation=True`. Output lives inside gitignored
`datasets/synthetic/LabelSure_Declarations_v3/`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "datasets" / "synthetic" / "LabelSure_Declarations_v3"

_LATIN_FONTS = [
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
]
_HINDI_FONTS = [
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSerif.ttf",
]

# (sku_id, brand, name, qty, unit, multipack, cur, mrp_label, mrp, usp, mfg, exp, batch, care_phone, care_email, fssai, origin, scenario)
_SYNTH_SPECS = [
    ("SDV001", "VayuMock", "Ragi Crisp Rounds", "200", "g", "", "₹", "MRP", "45.50", "₹ 0.23/g", "08/2026", "02/2027", "VM-2601", "1800-000-0101", "care@vayumock.example", "10000000000101", "DOMESTIC_CONFIRMED", "clean_en_rupee"),
    ("SDV002", "KiranSynth", "Spiced Oat Squares", "1.5", "kg", "", "Rs.", "M.R.P.", "249.75", "Rs. 0.17/g", "12-07-2026", "12-01-2027", "KS-884A", "1800-000-0102", "help@kiransynth.example", "10000000000102", "DOMESTIC_CONFIRMED", "rs_dot_kg"),
    ("SDV003", "NeelDummy", "Cardamom Milk Drink", "500", "mL", "", "INR", "Maximum Retail Price", "65.00", "INR 0.13/mL", "14 AUG 2026", "14 NOV 2026", "ND-190B", "1800-000-0103", "desk@neeldummy.example", "10000000000103", "DOMESTIC_CONFIRMED", "inr_verbose"),
    ("SDV004", "AravFic", "Citrus Soda Pack", "200", "mL", "4 x 200 mL", "Rs", "MRP", "120.00", "Rs 0.15/mL", "09/2026", "03/2027", "AF-4402", "1800-000-0104", "support@aravfic.example", "10000000000104", "UNKNOWN", "multipack_rs"),
    ("SDV005", "TalaMock", "Turmeric Spice Blend", "100", "g", "", "₹", "MRP", "82.50", "₹ 0.83/g", "06/2026", "06/2028", "TM-771C", "1800-000-0105", "info@talamock.example", "10000000000105", "DOMESTIC_CONFIRMED", "bilingual_hi_en"),
    ("SDV006", "ZoraFic", "Cold Brew Concentrate", "1", "L", "", "₹", "MRP", "399.00", "₹ 0.40/mL", "2026-09-01", "2027-03-01", "ZF-5510", "1800-000-0106", "care@zorafic.example", "10000000000106", "IMPORTED_CONFIRMED", "glare"),
    ("SDV007", "MiraSynth", "Roasted Almond Jar", "250", "g", "", "Rs.", "M.R.P.", "475.50", "Rs. 1.90/g", "05/2026", "05/2027", "MS-339K", "1800-000-0107", "care@mirasynth.example", "10000000000107", "UNKNOWN", "blur"),
    ("SDV008", "SonaMock", "Mango Puree Pouch", "750", "mL", "", "INR", "MRP", "140.00", "INR 0.19/mL", "10/2026", "04/2027", "SM-612P", "1800-000-0108", "care@sonamock.example", "10000000000108", "DOMESTIC_CONFIRMED", "curved_surface"),
    ("SDV009", "DayaFic", "Herbal Tea Tin", "150", "g", "", "₹", "MRP", "295.00", "₹ 1.97/g", "04/2026", "04/2028", "DF-908T", "1800-000-0109", "care@dayafic.example", "10000000000109", "DOMESTIC_CONFIRMED", "rotated_tilt"),
    ("SDV010", "VelaDummy", "Olive Oil Bottle", "500", "mL", "", "Rs.", "MRP", "690.00", "Rs. 1.38/mL", "03/2026", "03/2028", "VD-112L", "1800-000-0110", "care@veladummy.example", "10000000000110", "IMPORTED_CONFIRMED", "bilingual_glare"),
    ("SDV011", "KaviMock", "Peanut Crunch Bar", "120", "g", "", "₹", "MRP", "40.00", "₹ 0.50/g", "10/2026", "04/2027", "KM-2026", "1800-000-0111", "care@kavimock.example", "10000000000111", "UNKNOWN", "usp_discrepancy"),
    ("SDV012", "RituSynth", "Millet Noodles", "280", "g", "", "Rs.", "MRP", "72.00", "Rs. 0.26/g", "08/2026", "08/2027", "RS-704N", "1800-000-0112", "care@ritusynth.example", "10000000000112", "DOMESTIC_CONFIRMED", "missing_mrp"),
    ("SDV013", "OjasFic", "Sesame Oil Can", "500", "mL", "", "INR", "MRP", "210.00", "INR 0.42/mL", "07/2026", "07/2027", "OF-505C", "1800-000-0113", "care@ojasfic.example", "10000000000113", "DOMESTIC_CONFIRMED", "conflict_mrp"),
    ("SDV014", "PariDummy", "Honey Squeeze Pack", "250", "g", "", "₹", "MRP", "185.00", "₹ 0.74/g", "09/2026", "09/2028", "PD-809H", "1800-000-0114", "care@paridummy.example", "10000000000114", "CONFLICTING", "conflict_origin"),
    ("SDV015", "NiraMock", "Cocoa Baking Powder", "100", "g", "", "₹", "M.R.P.", "115.25", "₹ 1.15/g", "06/2026", "06/2027", "NM-317B", "1800-000-0115", "care@niramock.example", "10000000000115", "UNKNOWN", "two_line_mrp"),
    ("SDV016", "TaraSynth", "Whole Wheat Rusk", "300", "g", "", "Rs.", "MRP", "60.00", "Rs. 0.20/g", "11/2026", "05/2027", "TS-660W", "1800-000-0116", "care@tarasynth.example", "10000000000116", "DOMESTIC_CONFIRMED", "missing_care"),
    ("SDV017", "LilaFic", "Chili Flake Shaker", "50", "g", "", "₹", "MRP", "95.00", "₹ 1.90/g", "08/2026", "08/2028", "LF-901S", "1800-000-0117", "care@lilafic.example", "10000000000117", "DOMESTIC_CONFIRMED", "curved_blur"),
    ("SDV018", "DevDummy", "Dark Choco Bites", "180", "g", "3 x 60 g", "INR", "MRP", "150.00", "INR 0.83/g", "10/2026", "10/2027", "DD-418D", "1800-000-0118", "care@devdummy.example", "10000000000118", "IMPORTED_CONFIRMED", "multipack_rotated"),
    ("SDV019", "HemaMock", "Coconut Water", "250", "mL", "", "₹", "MRP", "55.00", "₹ 0.22/mL", "09/2026", "03/2027", "HM-219C", "1800-000-0119", "care@hemamock.example", "10000000000119", "DOMESTIC_CONFIRMED", "bilingual_hi_en"),
    ("SDV020", "JayaSynth", "Granola Crunch", "400", "g", "", "Rs.", "Maximum Retail Price", "310.50", "Rs. 0.78/g", "05/2026", "05/2027", "JS-720G", "1800-000-0120", "care@jayasynth.example", "10000000000120", "DOMESTIC_CONFIRMED", "conflict_qty"),
]


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def _apply_glare(img: Image.Image, rng: random.Random) -> Image.Image:
    base = img.convert("RGBA")
    w, h = base.size
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    cx, cy = rng.randint(int(w * 0.52), int(w * 0.85)), rng.randint(int(h * 0.2), int(h * 0.55))
    for r in range(190, 15, -20):
        alpha = max(12, int(135 * (1 - r / 200)))
        d.ellipse((cx - r, cy - r * 0.65, cx + r, cy + r * 0.65), fill=(255, 255, 248, alpha))
    return Image.alpha_composite(base, ov).convert("RGB")


def _apply_curve_warp(img: Image.Image) -> Image.Image:
    """Simulate subtle cylindrical packaging curvature via horizontal sinusoidal row shift."""
    w, h = img.size
    out = Image.new("RGB", (w, h), (245, 245, 240))
    src = img.load()
    dst = out.load()
    amp = 10.0
    for y in range(h):
        shift = int(amp * math.sin(math.pi * y / max(1, h - 1)))
        for x in range(w):
            sx = min(w - 1, max(0, x - shift))
            dst[x, y] = src[sx, y]
    return out


def _apply_degradation(img: Image.Image, scenario: str, rng: random.Random) -> Image.Image:
    out = img
    if "glare" in scenario:
        out = _apply_glare(out, rng)
    if "curved" in scenario:
        out = _apply_curve_warp(out)
    if "blur" in scenario:
        out = out.filter(ImageFilter.GaussianBlur(radius=1.4))
    if "rotated" in scenario:
        angle = rng.choice((-4.5, 4.5, 6.0))
        out = out.rotate(angle, expand=True, fillcolor=(242, 240, 236))
    return out


def _render_panel(lines: list[tuple[str, int, str]], *, width: int = 1000, height: int = 720, scenario: str = "", rng: random.Random) -> Image.Image:
    img = Image.new("RGB", (width, height), (248, 246, 240))
    draw = ImageDraw.Draw(img)
    draw.rectangle((22, 22, width - 22, height - 22), outline=(60, 68, 82), width=3)
    y = 48
    for text, size, family in lines:
        font_path = _HINDI_FONTS[0] if family == "hi" else _LATIN_FONTS[0]
        if family == "bold":
            font_path = _LATIN_FONTS[1]
        draw.text((52, y), text, fill=(18, 22, 30), font=_font(font_path, size))
        y += size + 18
    # Corner watermark clarifying synthetic origin.
    draw.text((52, height - 52), "SYNTHETIC TEST FIXTURE — FICTIONAL PRODUCT", fill=(120, 126, 138), font=_font(_LATIN_FONTS[0], 16))
    return _apply_degradation(img, scenario, rng)


def generate(out_dir: Path = DEFAULT_OUT, *, seed: int = 2026063) -> dict:
    rng = random.Random(seed)
    images_dir = out_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict] = []

    for spec in _SYNTH_SPECS:
        sku, brand, name, qty, unit, multipack, cur, mrp_lbl, mrp, usp, mfg, exp, batch, phone, email, fssai, origin, scenario = spec
        is_bilingual = "bilingual" in scenario
        qty_display = f"{multipack} ({qty} {unit})" if multipack else f"{qty} {unit}"

        front_lines: list[tuple[str, int, str]] = [
            (f"Brand: {brand}", 28, "bold"),
            (f"Product: {name}", 36, "bold"),
            (f"Net Quantity: {qty_display}" if not is_bilingual else f"Net Quantity / शुद्ध मात्रा: {qty_display}", 28, "hi" if is_bilingual else "en"),
        ]
        if scenario == "conflict_qty":
            front_lines.append(("Net Wt: 350 g", 26, "en"))
        if scenario == "conflict_mrp":
            front_lines.append((f"MRP: {cur} 180.00 (Incl. of all taxes)", 28, "en"))

        back_lines: list[tuple[str, int, str]] = []
        if scenario != "missing_mrp":
            if scenario == "two_line_mrp":
                back_lines.extend([
                    (f"{mrp_lbl} (Incl. of all taxes):", 26, "bold"),
                    (f"{cur} {mrp}", 34, "bold"),
                ])
            elif is_bilingual:
                back_lines.append((f"अधिकतम खुदरा मूल्य / {mrp_lbl}: {cur} {mrp} (Incl. of all taxes)", 24, "hi"))
            else:
                back_lines.append((f"{mrp_lbl}: {cur} {mrp} (Incl. of all taxes)", 28, "bold"))
        back_lines.append((f"Unit Sale Price: {usp}", 24, "en"))
        if is_bilingual:
            back_lines.append((f"उत्पादन तिथि / MFG: {mfg}   सर्वोत्तम उपयोग / EXP: {exp}", 22, "hi"))
        else:
            back_lines.append((f"MFG: {mfg}   EXP: {exp}", 24, "en"))
        back_lines.append((f"Batch No.: {batch}", 24, "en"))
        back_lines.append((f"FSSAI Lic. No. {fssai}", 24, "en"))
        if scenario != "missing_care":
            back_lines.append((f"Consumer Care: {phone} | {email}", 20, "en"))
        if origin == "DOMESTIC_CONFIRMED":
            back_lines.append(("Manufactured by: Fictional Foods Pvt. Ltd., Pune 411001, India", 20, "en"))
            back_lines.append(("Country of Origin: India", 22, "en"))
        elif origin == "IMPORTED_CONFIRMED":
            back_lines.append(("Imported by: Fictional Imports LLP, Mumbai 400001, India", 20, "en"))
            back_lines.append(("Country of Origin: Fictional Republic", 22, "en"))
        elif origin == "CONFLICTING":
            back_lines.append(("Made in India", 22, "en"))
            back_lines.append(("Imported by: Fictional Global Co., Delhi 110001", 20, "en"))

        panels = [
            ("Front", _render_panel(front_lines, scenario=scenario, rng=rng)),
            ("Back", _render_panel(back_lines, scenario=scenario, rng=rng)),
        ]
        img_entries = []
        for panel_name, img in panels:
            fname = f"{sku}_{panel_name.lower()}.jpg"
            dest = images_dir / fname
            img.save(dest, format="JPEG", quality=92)
            img_entries.append(
                {
                    "panel": panel_name,
                    "path": f"images/{fname}",
                    "sha256": hashlib.sha256(dest.read_bytes()).hexdigest(),
                    "width": img.width,
                    "height": img.height,
                }
            )

        records.append(
            {
                "sku_id": sku,
                "dataset_type": "SYNTHETIC",
                "separate_from_real_evaluation": True,
                "scenario": scenario,
                "origin_context": origin,
                "languages": ["en", "hi"] if is_bilingual else ["en"],
                "split": "synthetic_eval",
                "ground_truth": {
                    "brand": brand,
                    "product_name": name,
                    "net_quantity": f"{qty} {unit}",
                    "multipack": multipack,
                    "mrp": "" if scenario == "missing_mrp" else f"{cur} {mrp}",
                    "unit_sale_price": usp,
                    "manufacture_date": mfg,
                    "expiry_date": exp,
                    "batch": batch,
                    "fssai_license": fssai,
                    "consumer_care_phone": "" if scenario == "missing_care" else phone,
                    "consumer_care_email": "" if scenario == "missing_care" else email,
                },
                "expected_evidence_states": {
                    "mrp": "CONFIRMED_MISSING" if scenario == "missing_mrp" else ("CONFLICTING" if scenario == "conflict_mrp" else "DETECTED"),
                    "net_quantity": "CONFLICTING" if scenario == "conflict_qty" else "DETECTED",
                    "consumer_care": "CONFIRMED_MISSING" if scenario == "missing_care" else "DETECTED",
                    "country_of_origin": "CONFLICTING" if origin == "CONFLICTING" else ("DETECTED" if origin != "UNKNOWN" else "OCR_NOT_DETECTED"),
                    "importer": "CONFLICTING" if origin == "CONFLICTING" else ("NOT_APPLICABLE" if origin == "DOMESTIC_CONFIRMED" else ("DETECTED" if origin == "IMPORTED_CONFIRMED" else "CONTEXT_REQUIRED")),
                },
                "images": img_entries,
            }
        )

    manifest = {
        "dataset_id": "LabelSure_Declarations_v3",
        "dataset_type": "SYNTHETIC",
        "separate_from_real_evaluation": True,
        "seed": seed,
        "sku_count": len(records),
        "image_count": len(records) * 2,
        "records": records,
    }
    (out_dir / "ground_truth.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate synthetic LabelSure_Declarations_v3 dataset")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--seed", type=int, default=2026063)
    args = parser.parse_args()
    m = generate(args.out_dir, seed=args.seed)
    print(json.dumps({"dataset_id": m["dataset_id"], "sku_count": m["sku_count"], "image_count": m["image_count"], "out_dir": str(args.out_dir)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
