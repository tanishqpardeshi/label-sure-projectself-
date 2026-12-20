"""Rebuild the synthetic labels with Pillow, Noto Sans, Liberation Sans and qrcode."""

from pathlib import Path

import qrcode
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
INK, GOLD, PAPER, SEA = "#15263e", "#ffbd37", "#fffdf9", "#076b60"


def panel(h=740, label="FIELD SAMPLE    /    01"):
    img = Image.new("RGB", (900, h), PAPER)
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 900, 110), fill=SEA)
    for y in (0, h - 24):
        draw.rectangle((0, y, 900, y + 24), fill=GOLD)
        for x in range(0, 900, 10):
            draw.line((x, y, x, y + 24), "#ffca4b", width=2)
    render(img, label, 44, 29, "NotoSans-Bold", PAPER)
    return img


def render(img, text, y, size=48, face="LiberationSans-Regular", color=INK, x=60):
    ImageDraw.Draw(img).text(
        (x, y), text, color, ImageFont.truetype(face + ".ttf", size)
    )


def front(name, quantity):
    img = panel()
    render(img, "Sunfield", 139, 107, "NotoSans-Bold", SEA)
    render(img, "Product: Potato Chips", 327)
    render(img, f"Net Quantity: {quantity} g", 417)
    render(img, "Classic salted", 558, 39, "NotoSans-Bold", SEA)
    d = ImageDraw.Draw(img)
    for x, y in [(554, 575), (677, 545), (624, 587)]:
        d.ellipse((x, y, x + 163, y + 84), fill=GOLD, outline="#ed9e23", width=5)
        d.arc((x + 19, y + 12, x + 143, y + 70), 210, 310, "#ffe6a6", width=5)
    img.save(HERE / name)


def back(name, earlier=False):
    img = panel(765, "FIELD SAMPLE    /    02")
    render(img, "MRP: ₹ 40.00", 155, 38, "NotoSans-Regular")
    render(img, "Unit price: Rs. 0.33/g", 241, 48)
    render(img, "Manufactured: 2025-01-15", 327)
    render(img, "Use by: " + ("2024" if earlier else "2025") + "-06-15", 413)
    render(img, "Batch: K432", 499)
    render(img, "Country of origin: India", 585)
    img.save(HERE / name)


def extra(name, lines):
    img = panel(230 + 78 * len(lines), "FIELD SAMPLE    /    DETAILS")
    for i, text in enumerate(lines):
        if any(0x900 <= ord(c) <= 0x97F for c in text):
            render(img, text, 156 + i * 78, 50, "NotoSansDevanagari-Regular")
        else:
            render(img, text, 156 + i * 78)
    img.save(HERE / name)


if __name__ == "__main__":
    front("front.png", "120")
    front("zero.png", "0")
    back("back.png")
    back("warning.png", True)
    extra("conflict.png", ["MRP: Rs. 45.00"])
    extra("mixed.png", ["शुद्ध मात्रा: १२० ग्राम", "MRP: Rs. 40.00", "मूल देश: भारत"])
    extra(
        "nutrition.png",
        [
            "Serving size: 25 g",
            "Nutrition per 100 g",
            "Energy: 530 kcal",
            "Protein: 7 g",
            "Sugars: 5 g",
            "Fat: 25 g",
            "Saturated fat: 10 g",
            "Sodium: 500 mg",
        ],
    )
    for name, code in [
        ("mismatch.png", "https://id.gs1.org/01/09506000134352"),
        ("unknown.png", "https://example.invalid/sample"),
    ]:
        qr = qrcode.make(code, box_size=9, border=4).convert("RGB")
        p = panel(qr.height + 250, "FIELD SAMPLE    /    DIGITAL LABEL")
        p.paste(qr, ((p.width - qr.width) // 2, 150))
        p.save(HERE / name)
    Image.new("RGB", (920, 500), "white").save(HERE / "blank.png")

    # Different template and typography for a second synthetic product.
    alt = Image.new("RGB", (1100, 830), "white")
    for i, line in enumerate(
        [
            "Product: Cumin Crackers",
            "Net wt: 250 g",
            "MRP: INR 120.50",
            "Manufactured: 2026-08-19",
            "Use by: 2027-08-19",
            "Lot: B812",
            "Manufactured by: Demo Foods",
            "Address: 5 Model Street, Delhi",
            "Consumer care: care@example.invalid",
            "Ingredients: Wheat, cumin",
            "FSSAI Lic. No. 00000000000000",
        ]
    ):
        render(alt, line, 32 + i * 68, 42, "DejaVuSans")
    alt.save(HERE / "crackers.jpg", quality=94)

    # Mixed scripts in a single line.
    bilingual = Image.new("RGB", (920, 345), "white")
    render(bilingual, "शुद्ध मात्रा:", 61, 52, "NotoSansDevanagari-Regular")
    render(bilingual, "120 g", 56, 52, x=305)
    render(bilingual, "MRP: Rs. 40.00", 166)
    bilingual.save(HERE / "mixed_line.png")

    import zxingcpp as zxing

    barcode = zxing.create_barcode("9506000134352", zxing.BarcodeFormat.EAN13)
    rendered = zxing.write_barcode_to_image(barcode, scale=4, add_hrt=True)
    Image.frombytes("L", tuple(reversed(rendered.shape)), bytes(rendered)).save(
        HERE / "ean.png"
    )
