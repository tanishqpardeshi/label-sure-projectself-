"""Independent synthetic challenge dataset generator: LabelSure_Challenge_v2.

Deliberately independent of backend OCR/extraction code (zero backend imports).
Creates 30 completely new synthetic SKUs (90 JPEG panel images: Front, Back, Side)
with diverse fonts, MRP placements, currency styles, glare, rotation, low contrast,
Hindi declarations, multipack quantities, multiple/offer prices, missing declarations,
and cross-panel conflicts.

Output goes to gitignored `datasets/synthetic/LabelSure_Challenge_v2/`.
Every SKU is marked `split="test"` and MUST remain frozen/held-out during tuning.
This dataset is SYNTHETIC and does NOT represent real commercial photographs.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "datasets" / "synthetic" / "LabelSure_Challenge_v2"

_LATIN_FONTS = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
]
_HINDI_FONTS = [
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
]

# Completely new synthetic products/brands (disjoint from LabelSure_Synthetic_v1).
_CATALOG = [
    ("CHV001", "snacks", "Narmada Puff Bites", "Narmada Foods", "180", "g", "₹", "45.00", "standard"),
    ("CHV002", "snacks", "ZestPop Roasted Makhana", "ZestPop", "90", "g", "Rs.", "149.00", "small_mrp"),
    ("CHV003", "biscuits", "Oakridge Oat Cookies", "Oakridge Bake", "225", "g", "INR", "85.50", "boxed_top_right"),
    ("CHV004", "biscuits", "Cinder Choco Wafers", "Cinder", "150", "g", "₹", "60", "two_line_mrp"),
    ("CHV005", "dairy", "Deccan Toned Milk", "Deccan Dairy", "500", "mL", "₹", "32.00", "low_contrast"),
    ("CHV006", "dairy", "MeadowPure Ghee Jar", "MeadowPure", "200", "mL", "Rs.", "215.00", "glare"),
    ("CHV007", "beverages", "Kaveri Kokum Cooler", "Kaveri Drinks", "300", "mL", "INR", "40.00", "rotated"),
    ("CHV008", "beverages", "FrostMint Green Tea", "FrostMint", "250", "mL", "₹", "129.50", "hindi_mix"),
    ("CHV009", "cosmetics", "VedaHerb Neem Facewash", "VedaHerb", "100", "mL", "Rs.", "189.00", "boxed_bottom_left"),
    ("CHV010", "cosmetics", "Solace Aloe Gel", "Solace Care", "150", "g", "₹", "240.00", "small_mrp"),
    ("CHV011", "grocery", "Tapti Basmati Rice", "Tapti Harvest", "1", "kg", "INR", "165.00", "inline_tax"),
    ("CHV012", "grocery", "Satpura Cold Pressed Oil", "Satpura Mills", "500", "mL", "₹", "195.50", "hindi_mix"),
    ("CHV013", "household", "BrightArc Floor Liquid", "BrightArc", "750", "mL", "Rs.", "142.00", "glare"),
    ("CHV014", "household", "PineWave Dish Gel", "PineWave", "500", "mL", "₹", "110.00", "rotated"),
    ("CHV015", "imported", "AlpenKraft Dark Choc", "AlpenKraft", "120", "g", "INR", "325.00", "boxed_top_right"),
    ("CHV016", "imported", "NordicBrew Espresso", "NordicBrew", "200", "g", "Rs.", "499.00", "low_contrast"),
    ("CHV017", "snacks", "SpiceTrail Trail Mix", "SpiceTrail", "200", "g", "₹", "210.00", "multi_price_offer"),
    ("CHV018", "biscuits", "Harbor Butter Digest", "Harbor", "300", "g", "Rs.", "95.00", "multipack"),
    ("CHV019", "beverages", "CitrusBreeze Fizz", "CitrusBreeze", "200", "mL", "₹", "150.00", "multipack"),
    ("CHV020", "grocery", "Malwa Moong Dal", "Malwa Farms", "500", "g", "₹", "88.00", "missing_mrp"),
    ("CHV021", "cosmetics", "Lumen Rose Mist", "Lumen", "100", "mL", "Rs.", "275.00", "missing_batch"),
    ("CHV022", "snacks", "CrunchyMill Corn Rings", "CrunchyMill", "80", "g", "₹", "35.00", "conflict_mrp"),
    ("CHV023", "dairy", "Sahyadri Paneer Block", "Sahyadri", "200", "g", "INR", "92.00", "conflict_qty"),
    ("CHV024", "grocery", "Godavari Tur Dal", "Godavari", "1", "kg", "₹", "178.50", "decimal_price"),
    ("CHV025", "household", "ClearSpark Glass Spray", "ClearSpark", "500", "mL", "Rs", "135.00", "rs_no_dot"),
    ("CHV026", "imported", "AmberVale Maple Syrup", "AmberVale", "250", "mL", "₹", "649.00", "challenging_dates"),
    ("CHV027", "biscuits", "BreezeCardamom Rusk", "Breeze Bake", "400", "g", "INR", "76.00", "two_line_mrp"),
    ("CHV028", "beverages", "MangoDrop Nectar", "MangoDrop", "1", "L", "₹", "118.50", "hindi_mix"),
    ("CHV029", "cosmetics", "TerraClay Hair Mask", "TerraClay", "250", "g", "Rs.", "360.00", "glare"),
    ("CHV030", "snacks", "PepperCrisp Banana Chips", "PepperCrisp", "175", "g", "₹", "79.50", "rotated"),
]


def _pick_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", size)


def _apply_glare(img: Image.Image, rng: random.Random) -> Image.Image:
    base = img.convert("RGBA")
    w, h = base.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    cx = rng.randint(int(w * 0.55), int(w * 0.85))
    cy = rng.randint(int(h * 0.15), int(h * 0.45))
    for r in range(180, 10, -20):
        alpha = max(10, int(130 * (1 - r / 190)))
        d.ellipse((cx - r, cy - r * 0.6, cx + r, cy + r * 0.6), fill=(255, 255, 250, alpha))
    return Image.alpha_composite(base, overlay).convert("RGB")


def _apply_low_contrast(img: Image.Image) -> Image.Image:
    # Compress intensity range to simulate faded carton ink.
    return img.point(lambda p: int(68 + (p / 255.0) * 145))


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fmt_price(cur: str, amt: str) -> str:
    if cur == "₹":
        return f"₹ {amt}"
    if cur == "Rs.":
        return f"Rs. {amt}"
    if cur == "Rs":
        return f"Rs {amt}"
    return f"INR {amt}"


def generate(out_dir: Path, seed: int = 2026045) -> dict:
    rng = random.Random(seed)
    images_dir = out_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)
    manifest_rows: list[dict] = []
    gt_items: list[dict] = []

    for idx, (pid, cat, name, brand, qty_val, qty_unit, cur, price, scenario) in enumerate(_CATALOG):
        latin_path = _LATIN_FONTS[idx % len(_LATIN_FONTS)]
        latin_bold = latin_path if "Bold" in latin_path else "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
        hindi_path = _HINDI_FONTS[idx % len(_HINDI_FONTS)]

        # Palette varies slightly across products; glare/low-contrast use muted grounds.
        if scenario == "glare":
            bg = (226, 222, 214)
            fg = (24, 24, 28)
        elif scenario == "low_contrast":
            bg = (232, 232, 228)
            fg = (45, 45, 48)
        else:
            bg = (rng.randint(238, 250), rng.randint(236, 249), rng.randint(230, 248))
            fg = (18, 22, 28)

        batch = f"NV{4100 + idx}"
        mfg = f"2026-0{(idx % 6) + 3}-{(idx % 18) + 10:02d}"
        use_by = f"2027-0{(idx % 6) + 3}-{(idx % 18) + 10:02d}"
        if scenario == "challenging_dates":
            mfg_disp = "19/08/2026"
            use_by_disp = "18/02/2027"
            mfg = "2026-08-19"
            use_by = "2027-02-18"
        else:
            mfg_disp = mfg
            use_by_disp = use_by

        if scenario == "multipack":
            if qty_unit == "g":
                qty_disp = "4 x 75 g"
                exp_qty = ["300", "g"]
            else:
                qty_disp = "6 x 200 mL"
                exp_qty = ["1200", "mL"]
        else:
            qty_disp = f"{qty_val} {qty_unit}"
            exp_qty = [qty_val, qty_unit]

        expected: dict = {
            "product_name": name,
            "net_quantity": exp_qty,
            "mrp": [price, "INR"],
            "manufacture_date": mfg,
            "use_by": use_by,
            "batch": batch,
        }
        absent: list[str] = []
        conflict: list[str] = []

        if scenario == "multi_price_offer":
            expected.pop("mrp")
        elif scenario == "missing_mrp":
            expected.pop("mrp")
            absent.append("mrp")
        elif scenario == "missing_batch":
            expected.pop("batch")
            absent.append("batch")
        elif scenario == "conflict_mrp":
            expected.pop("mrp")
            conflict.append("mrp")
        elif scenario == "conflict_qty":
            expected.pop("net_quantity")
            conflict.append("net_quantity")

        sku_dir = images_dir / pid
        sku_dir.mkdir(parents=True, exist_ok=True)
        w, h = 1280, 960
        rot_deg = 0
        if scenario == "rotated":
            rot_deg = -4 if idx % 2 == 0 else 4

        # --- FRONT PANEL ---
        front = Image.new("RGB", (w, h), bg)
        fd = ImageDraw.Draw(front)
        fd.rectangle((36, 36, w - 36, h - 36), outline=(120, 125, 132), width=3)
        fd.text((90, 95), f"Brand: {brand}", fill=fg, font=_pick_font(latin_path, 34))
        fd.text((90, 175), f"Product Name: {name}", fill=fg, font=_pick_font(latin_bold, 42))
        fd.text((90, 290), f"Category: {cat.title()}", fill=fg, font=_pick_font(latin_path, 28))
        if scenario == "hindi_mix":
            fd.text((90, 385), f"शुद्ध मात्रा: {qty_disp}", fill=fg, font=_pick_font(hindi_path, 36))
        else:
            fd.text((90, 385), f"Net Quantity: {qty_disp}", fill=fg, font=_pick_font(latin_path, 38))
        fd.text((90, 520), "Country of Origin: India", fill=fg, font=_pick_font(latin_path, 28))
        if scenario == "conflict_qty":
            fd.text((90, 610), "Net Wt: 225 g", fill=fg, font=_pick_font(latin_path, 30))

        # --- BACK PANEL ---
        back = Image.new("RGB", (w, h), bg)
        bd = ImageDraw.Draw(back)
        bd.rectangle((40, 40, w - 40, h - 40), outline=(120, 125, 132), width=2)
        bd.text((84, 90), "Manufacturer: Demo Synthetic Labs Pvt Ltd", fill=fg, font=_pick_font(latin_path, 28))
        bd.text((84, 150), "Plot 12, Industrial Estate, Pune 411001", fill=fg, font=_pick_font(latin_path, 26))
        bd.text((84, 225), "Consumer Care: 1800-000-0000", fill=fg, font=_pick_font(latin_path, 28))
        bd.text((84, 285), "Email: care@example.invalid", fill=fg, font=_pick_font(latin_path, 26))
        bd.text((84, 370), "Ingredients: Water, Salt, Natural Spices", fill=fg, font=_pick_font(latin_path, 26))
        bd.text((84, 440), f"FSSAI Lic. No. 1002600000{idx:04d}", fill=fg, font=_pick_font(latin_path, 26))
        if scenario == "conflict_mrp":
            bd.text((84, 540), f"MRP: {_fmt_price('Rs.', '42.00')} (incl. of all taxes)", fill=fg, font=_pick_font(latin_bold, 34))

        # --- SIDE PANEL ---
        side = Image.new("RGB", (w, h), bg)
        sd = ImageDraw.Draw(side)
        sd.rectangle((44, 44, w - 44, h - 44), outline=(110, 115, 120), width=3)
        sd.text((90, 95), f"Mfg Date: {mfg_disp}", fill=fg, font=_pick_font(latin_path, 34))
        sd.text((90, 170), f"Use By: {use_by_disp}", fill=fg, font=_pick_font(latin_path, 34))
        if scenario != "missing_batch":
            sd.text((90, 245), f"Batch No: {batch}", fill=fg, font=_pick_font(latin_path, 34))

        # Varied MRP placements & formats (independent of OCR logic!).
        mrp_font_sz = 22 if scenario == "small_mrp" else 36
        if scenario != "missing_mrp":
            price_str = _fmt_price(cur, price)
            if scenario == "multi_price_offer":
                mrp_line = f"MRP: {price_str}  Offer: ₹ 169.00 (incl. of all taxes)"
                sd.text((90, 410), mrp_line, fill=fg, font=_pick_font(latin_bold, 30))
            elif scenario == "two_line_mrp":
                sd.rectangle((80, 390, 560, 545), outline=fg, width=3)
                sd.text((105, 410), "MRP:", fill=fg, font=_pick_font(latin_bold, 32))
                sd.text((105, 465), f"{price_str}", fill=fg, font=_pick_font(latin_bold, 38))
                sd.text((105, 515), "(incl. of all taxes)", fill=fg, font=_pick_font(latin_path, 20))
            elif scenario == "boxed_top_right":
                sd.rectangle((700, 80, 1190, 250), outline=fg, width=3)
                sd.text((730, 110), f"MRP: {price_str}", fill=fg, font=_pick_font(latin_bold, 36))
                sd.text((730, 175), "(Inclusive of all taxes)", fill=fg, font=_pick_font(latin_path, 22))
            elif scenario == "boxed_bottom_left":
                sd.rectangle((80, 720, 640, 870), outline=fg, width=3)
                sd.text((105, 748), f"MRP: {price_str}", fill=fg, font=_pick_font(latin_bold, 36))
                sd.text((105, 810), "(incl. of all taxes)", fill=fg, font=_pick_font(latin_path, 22))
            elif scenario == "hindi_mix":
                sd.text((90, 420), f"MRP: {price_str}", fill=fg, font=_pick_font(latin_bold, 38))
                sd.text((90, 480), "(सभी करों सहित)", fill=fg, font=_pick_font(hindi_path, 28))
            elif scenario == "inline_tax":
                sd.text((90, 430), f"M.R.P.: {price_str} (incl. of all taxes)", fill=fg, font=_pick_font(latin_path, 34))
            else:
                sd.text((90, 430), f"MRP: {price_str}", fill=fg, font=_pick_font(latin_bold, mrp_font_sz))
                sd.text((90, 485), "(incl. of all taxes)", fill=fg, font=_pick_font(latin_path, max(18, mrp_font_sz - 10)))

        # Apply image-level challenges independently.
        panels_out = [("Front", front, "front.jpg"), ("Back", back, "back.jpg"), ("Side", side, "side.jpg")]
        img_entries = []
        for panel_name, img, fname in panels_out:
            cur_img = img
            quality_tag = "clean"
            if scenario == "glare" and panel_name == "Side":
                cur_img = _apply_glare(cur_img, rng)
                quality_tag = "glare"
            elif scenario == "low_contrast" and panel_name in ("Front", "Side"):
                cur_img = _apply_low_contrast(cur_img)
                quality_tag = "low_contrast"
            elif scenario == "rotated" and panel_name == "Side":
                cur_img = cur_img.rotate(rot_deg, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=bg)
                quality_tag = "tilt"
            elif scenario == "small_mrp" and panel_name == "Side":
                quality_tag = "small_print"
            if scenario == "glare" and panel_name == "Front":
                cur_img = cur_img.filter(ImageFilter.GaussianBlur(radius=0.5))

            out_path = sku_dir / fname
            cur_img.save(out_path, "JPEG", quality=92)
            rel_path = f"images/{pid}/{fname}"
            lang_tag = "eng+hin" if scenario == "hindi_mix" else "eng"
            manifest_rows.append(
                {
                    "product_id": pid,
                    "split": "test",
                    "category": cat,
                    "scenario": scenario,
                    "source": "synthetic_challenge_v2",
                    "path": rel_path,
                    "panel": panel_name,
                    "quality": quality_tag,
                    "width": cur_img.width,
                    "height": cur_img.height,
                    "rotation_deg": rot_deg if panel_name == "Side" else 0,
                    "language": lang_tag,
                    "sha256": _sha256(out_path),
                }
            )
            img_entries.append({"path": rel_path, "panel": panel_name, "quality": quality_tag})

        gt_items.append(
            {
                "product_id": pid,
                "source": "synthetic_challenge_v2",
                "category": cat,
                "split": "test",
                "scenario": scenario,
                "brand": brand,
                "origin": "India",
                "expected": expected,
                "absent": absent,
                "conflict": conflict,
                "images": img_entries,
            }
        )

    with (out_dir / "manifest.csv").open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(manifest_rows[0].keys()))
        writer.writeheader()
        writer.writerows(manifest_rows)

    (out_dir / "ground_truth.json").write_text(json.dumps(gt_items, indent=2, ensure_ascii=False))
    (out_dir / "README.md").write_text(
        "# LabelSure_Challenge_v2 (SYNTHETIC HELD-OUT)\n\n"
        "Independent synthetic challenge dataset generated by `benchmarks/generate_challenge_v2.py`.\n"
        "- 30 new SKUs, 90 panel JPEGs (Front, Back, Side)\n"
        "- All SKUs assigned `split=test` (frozen held-out; never tune on this dataset)\n"
        "- Varied fonts, MRP placements, currency styles, glare, rotation, low contrast,\n"
        "  Hindi declarations, multipack, multiple/offer prices, missing & conflicting fields.\n"
        "- **SYNTHETIC ONLY** — does not measure real commercial packaging photography.\n"
    )
    return {"products": len(gt_items), "images": len(manifest_rows), "out_dir": str(out_dir)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--seed", type=int, default=2026045)
    args = parser.parse_args()
    summary = generate(Path(args.out), seed=args.seed)
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
