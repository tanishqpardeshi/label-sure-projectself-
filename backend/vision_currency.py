"""Evidence-based pixel verification for Indian Rupee (₹) and INR/Rs. currency marks.

Pure Pillow + Python stdlib (zero extra dependencies; works in slim Docker).
Never blindly replaces '¥', '=', 'रे', '¢', 'INP', or '7' with '₹'/'INR'.
Instead, crops the actual printed currency pixels between the MRP keyword and
the numeric amount, normalizes them, and computes Normalized Cross-Correlation
(NCC) against reference glyphs rendered from installed system fonts.

Only confirms '₹' / 'INR' when:
  1. The Indian currency marker strictly beats every competing currency/symbol.
  2. NCC exceeds a strict threshold (0.58 with Indian context / 0.72 standalone for ₹;
     0.68 with margin >= 0.10 for multi-char 'INR'/'Rs.').
  3. Real competing currencies ($, €, £, ¥, ¢, USD, EUR, GBP, JPY) are rejected.
"""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

TEMPLATE_SIZE = 32
WORD_W = 64
WORD_H = 32
MIN_RUPEE_NCC = 0.58
STRONG_RUPEE_NCC = 0.72
MIN_MARGIN = 0.08
MIN_WORD_NCC = 0.68
MIN_WORD_MARGIN = 0.10

_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
)

# Competing single-char symbols that must beat or lose fairly to '₹' on pixel evidence.
_COMPETITORS = ("¥", "$", "€", "£", "¢", "=", "%", "~", "*", "7", "2", "F", "R", "I")
# Competing multi-char currency codes for pixel NCC check when Tesseract garbles 'INR'/'Rs.'.
_INR_WORDS = ("INR", "Rs.", "Rs")
_OTHER_WORDS = ("USD", "EUR", "GBP", "JPY", "AUD", "CAD", "AED", "SGD", "CNY")


def _font_has_glyph(font: ImageFont.FreeTypeFont, char: str) -> bool:
    """Confirm the font renders a non-empty bitmap distinct from a blank space."""
    img = Image.new("L", (64, 64), 255)
    ImageDraw.Draw(img).text((8, 8), char, fill=0, font=font)
    bbox = img.point(lambda p: 255 if p < 200 else 0).getbbox()
    if not bbox:
        return False
    if char != "\u0378":
        missing = Image.new("L", (64, 64), 255)
        ImageDraw.Draw(missing).text((8, 8), "\u0378", fill=0, font=font)
        if img.tobytes() == missing.tobytes():
            return False
    return True


def _otsu_threshold(gray: Image.Image) -> int:
    lo, hi = gray.getextrema()
    hist = gray.histogram()
    total = gray.width * gray.height
    sum_all = sum(i * c for i, c in enumerate(hist))
    sum_b = 0.0
    w_b = 0
    max_var = -1.0
    thr = (lo + hi) // 2
    for t in range(256):
        w_b += hist[t]
        if w_b == 0:
            continue
        w_f = total - w_b
        if w_f == 0:
            break
        sum_b += t * hist[t]
        m_b = sum_b / w_b
        m_f = (sum_all - sum_b) / w_f
        between = w_b * w_f * (m_b - m_f) ** 2
        if between > max_var:
            max_var = between
            thr = t
    return thr


def _normalize_bitmap(gray: Image.Image, target_w: int, target_h: int) -> list[float] | None:
    """Binarize dark ink, crop tight to ink bbox, center-fit on (target_w, target_h), unit vector."""
    lo, hi = gray.getextrema()
    if hi - lo < 20:
        return None
    total = gray.width * gray.height
    thr = _otsu_threshold(gray)
    bw = gray.point(lambda p: 255 if p <= thr else 0)
    data = bw.get_flattened_data() if hasattr(bw, "get_flattened_data") else bw.getdata()
    if sum(1 for v in data if v) > total * 0.60:
        bw = gray.point(lambda p: 255 if p > thr else 0)
    bbox = bw.getbbox()
    if not bbox:
        return None
    x0, y0, x1, y1 = bbox
    cw, ch = x1 - x0, y1 - y0
    if cw < 3 or ch < 4:
        return None
    ink = bw.crop(bbox)
    pad_x = max(2, target_w // 12)
    pad_y = max(2, target_h // 10)
    scale = min((target_w - 2 * pad_x) / cw, (target_h - 2 * pad_y) / ch)
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))
    resized = ink.resize((nw, nh), Image.Resampling.BILINEAR)
    canvas = Image.new("L", (target_w, target_h), 0)
    canvas.paste(resized, ((target_w - nw) // 2, (target_h - nh) // 2))
    raw = list(canvas.get_flattened_data() if hasattr(canvas, "get_flattened_data") else canvas.getdata())
    mean = sum(raw) / len(raw)
    vec = [v - mean for v in raw]
    norm = math.sqrt(sum(v * v for v in vec))
    if norm < 1e-6:
        return None
    return [v / norm for v in vec]


def _normalize_glyph(gray: Image.Image) -> list[float] | None:
    return _normalize_bitmap(gray, TEMPLATE_SIZE, TEMPLATE_SIZE)


def _ncc(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


@lru_cache(maxsize=1)
def _templates() -> dict[str, list[list[float]]]:
    loaded: dict[str, list[list[float]]] = {"₹": []}
    for sym in _COMPETITORS:
        loaded[sym] = []
    for fpath in _FONT_CANDIDATES:
        if not Path(fpath).is_file():
            continue
        try:
            font = ImageFont.truetype(fpath, 48)
        except OSError:
            continue
        for sym in ("₹", *_COMPETITORS):
            if not _font_has_glyph(font, sym):
                continue
            canvas = Image.new("L", (80, 80), 255)
            ImageDraw.Draw(canvas).text((12, 10), sym, fill=0, font=font)
            vec = _normalize_glyph(canvas)
            if vec is not None:
                loaded[sym].append(vec)
    return {k: v for k, v in loaded.items() if v}


@lru_cache(maxsize=1)
def _word_templates() -> dict[str, list[list[float]]]:
    loaded: dict[str, list[list[float]]] = {w: [] for w in (*_INR_WORDS, *_OTHER_WORDS)}
    for fpath in _FONT_CANDIDATES:
        if not Path(fpath).is_file():
            continue
        try:
            font = ImageFont.truetype(fpath, 40)
        except OSError:
            continue
        for word in (*_INR_WORDS, *_OTHER_WORDS):
            canvas = Image.new("L", (200, 72), 255)
            ImageDraw.Draw(canvas).text((8, 12), word, fill=0, font=font)
            vec = _normalize_bitmap(canvas, WORD_W, WORD_H)
            if vec is not None:
                loaded[word].append(vec)
    return {k: v for k, v in loaded.items() if v}


def _segment_words(line_img: Image.Image, gap_ratio: float = 0.22) -> tuple[Image.Image, list[tuple[int, int]]]:
    gray = line_img.convert("L")
    w, h = gray.size
    if w < 40 or h < 12:
        return gray, []
    lo, hi = gray.getextrema()
    if hi - lo < 20:
        return gray, []
    thr = _otsu_threshold(gray)
    bw = gray.point(lambda p: 1 if p <= thr else 0)
    px = bw.load()
    total_ink = sum(px[x, y] for y in range(h) for x in range(w))
    if total_ink > w * h * 0.55:
        bw = gray.point(lambda p: 1 if p > thr else 0)
        px = bw.load()
    col_sums = [sum(px[x, y] for y in range(h)) for x in range(w)]
    runs: list[tuple[int, int]] = []
    in_run = False
    start = 0
    for x, cnt in enumerate(col_sums):
        if cnt > 0 and not in_run:
            start = x
            in_run = True
        elif cnt == 0 and in_run:
            if x - start >= 2:
                runs.append((start, x))
            in_run = False
    if in_run and w - start >= 2:
        runs.append((start, w))
    if len(runs) < 3:
        return gray, []
    words: list[tuple[int, int]] = []
    ws, we = runs[0]
    gap_limit = max(3, int(h * gap_ratio))
    for rs, re_ in runs[1:]:
        if rs - we <= gap_limit:
            we = re_
        else:
            words.append((ws, we))
            ws, we = rs, re_
    words.append((ws, we))
    return gray, words


def find_symbol_crops(line_img: Image.Image) -> list[Image.Image]:
    """Return candidate single-symbol currency crops between keyword and amount."""
    candidates: list[Image.Image] = []
    seen: set[tuple[int, int]] = set()
    for ratio in (0.22, 0.14):
        gray, words = _segment_words(line_img, gap_ratio=ratio)
        w, h = gray.size
        # Keep non-punctuation tokens wide enough to be a character/word.
        meaningful = [(x0, x1) for x0, x1 in words if (x1 - x0) >= max(4, int(0.18 * h))]
        if len(meaningful) < 3:
            continue
        for cand_idx in (1, len(meaningful) - 2):
            if cand_idx <= 0 or cand_idx >= len(meaningful) - 1:
                continue
            sx0, sx1 = meaningful[cand_idx]
            sw = sx1 - sx0
            if 0.22 * h <= sw <= 1.25 * h:
                span = (max(0, sx0 - 2), min(w, sx1 + 2))
                if span not in seen:
                    seen.add(span)
                    candidates.append(gray.crop((span[0], 0, span[1], h)))
    return candidates


def find_symbol_crop(line_img: Image.Image) -> Image.Image | None:
    """Segment the currency token between the 'MRP:' prefix and the numeric price."""
    crops = find_symbol_crops(line_img)
    return crops[0] if crops else None


def find_currency_word_crops(line_img: Image.Image) -> list[Image.Image]:
    """Return candidate multi-character currency code crops (e.g. 'INR', 'Rs.')."""
    candidates: list[Image.Image] = []
    seen: set[tuple[int, int]] = set()
    for ratio in (0.22, 0.14):
        gray, words = _segment_words(line_img, gap_ratio=ratio)
        w, h = gray.size
        meaningful = [(x0, x1) for x0, x1 in words if (x1 - x0) >= max(4, int(0.18 * h))]
        if len(meaningful) < 3:
            continue
        sx0, sx1 = meaningful[1][0], meaningful[-2][1]
        sw = sx1 - sx0
        if 0.50 * h <= sw <= 3.0 * h:
            span = (max(0, sx0 - 2), min(w, sx1 + 2))
            if span not in seen:
                seen.add(span)
                candidates.append(gray.crop((span[0], 0, span[1], h)))
    return candidates


def find_currency_word_crop(line_img: Image.Image) -> Image.Image | None:
    """Segment a multi-character currency code (e.g. 'INR', 'Rs.') between MRP: and amount."""
    crops = find_currency_word_crops(line_img)
    return crops[0] if crops else None


def has_indian_mrp_context(texts: list[str]) -> bool:
    """Return True if the same panel contains corroborating Indian tax/MRP context."""
    joined = " ".join(texts).lower()
    markers = (
        "inclusive of all taxes",
        "incl. of all taxes",
        "incl of all taxes",
        "inclusive of all",
        "सभी करों सहित",
        "सभी कर सहित",
        "करों सहित",
        "country of origin: india",
        "made in india",
        "₹",
        "inr",
    )
    return any(m in joined for m in markers)


def classify_rupee_glyph(
    glyph_gray: Image.Image,
    *,
    has_indian_context: bool = False,
) -> dict:
    """Compare a cropped single currency-symbol bitmap against ₹ and competitors."""
    vec = _normalize_glyph(glyph_gray)
    if vec is None:
        return {"is_rupee": False, "reason": "empty_or_low_contrast_glyph"}
    tmpls = _templates()
    if "₹" not in tmpls:
        return {"is_rupee": False, "reason": "rupee_reference_font_unavailable"}

    scores: dict[str, float] = {
        sym: max(_ncc(vec, t) for t in vecs) for sym, vecs in tmpls.items()
    }
    rupee_ncc = scores["₹"]
    others = [(sym, sc) for sym, sc in scores.items() if sym != "₹"]
    runner_up, runner_ncc = max(others, key=lambda pair: pair[1])
    margin = rupee_ncc - runner_ncc
    best_symbol = "₹" if rupee_ncc >= runner_ncc else runner_up
    min_req = MIN_RUPEE_NCC if has_indian_context else STRONG_RUPEE_NCC
    is_rupee = best_symbol == "₹" and rupee_ncc >= min_req and margin >= MIN_MARGIN
    return {
        "is_rupee": is_rupee,
        "best_symbol": best_symbol,
        "rupee_ncc": round(rupee_ncc, 4),
        "runner_up": runner_up,
        "runner_up_ncc": round(runner_ncc, 4),
        "margin": round(margin, 4),
        "has_indian_context": has_indian_context,
        "method": "glyph_ncc_32x32",
        "reason": "verified_rupee_glyph" if is_rupee else "insufficient_glyph_evidence",
    }


def classify_currency_word(word_gray: Image.Image) -> dict:
    """Compare a cropped multi-char currency token against INR/Rs./Rs vs USD/EUR/GBP/JPY etc."""
    vec = _normalize_bitmap(word_gray, WORD_W, WORD_H)
    if vec is None:
        return {"is_inr": False, "reason": "empty_or_low_contrast_word"}
    tmpls = _word_templates()
    scores = {w: max(_ncc(vec, t) for t in vecs) for w, vecs in tmpls.items()}
    best_inr, inr_ncc = max(((w, scores[w]) for w in _INR_WORDS if w in scores), key=lambda p: p[1])
    best_other, other_ncc = max(((w, scores[w]) for w in _OTHER_WORDS if w in scores), key=lambda p: p[1])
    margin = inr_ncc - other_ncc
    is_inr = inr_ncc >= MIN_WORD_NCC and margin >= MIN_WORD_MARGIN
    return {
        "is_inr": is_inr,
        "best_symbol": best_inr if inr_ncc >= other_ncc else best_other,
        "inr_ncc": round(inr_ncc, 4),
        "runner_up": best_other,
        "runner_up_ncc": round(other_ncc, 4),
        "margin": round(margin, 4),
        "method": "currency_word_ncc_64x32",
        "reason": f"verified_{best_inr}_word" if is_inr else "insufficient_currency_word_evidence",
    }
