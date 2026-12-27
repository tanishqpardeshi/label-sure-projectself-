"""Private OCR boundary. All coordinates are relative to the displayed full panel."""

from __future__ import annotations

import io
import math
import os
import re
import subprocess
import unicodedata
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError

from . import vision_currency as _vc
from .vision_codes import compare, decode
from .vision_fields import extract
from .vision_fields import extract as _parse_fields
from .vision_preprocess import (
    assess_quality,
    map_box_from_deskew,
    preprocess_for_ocr,
    preprocess_line_crop,
)

__all__ = ["SCRIPTS", "compare", "engine_status", "extract", "prepare", "recognize"]

SCRIPTS = {
    "eng": {"name": "English", "script": "Latin", "available": True},
    "hin": {"name": "Hindi", "script": "Devanagari", "available": True},
    "tam": {"name": "Tamil", "script": "Tamil", "available": False},
    "ben": {"name": "Bengali", "script": "Bengali", "available": False},
    "tel": {"name": "Telugu", "script": "Telugu", "available": False},
}
_MODEL_DIR = Path(__file__).with_name("vision_models")
_EXTENSIONS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_LATIN_RE = re.compile(r"[A-Za-z]")
_NUM_ANCHOR_RE = re.compile(r"[0-9०-९]+(?:[.,][0-9०-९]+)?")
_CRITICAL_KEYS = {
    "net_quantity",
    "mrp",
    "unit_price",
    "manufacture_date",
    "packing_date",
    "import_date",
    "best_before",
    "use_by",
    "batch",
    "fssai",
}


def _encode(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "PNG", compress_level=1)
    return buffer.getvalue()


def _area(size, crop):
    w, h = size
    if crop is None:
        return (0, 0, w, h)
    if (
        not isinstance(crop, list)
        or len(crop) != 4
        or not all(type(v) in (float, int) and 0 <= v <= 1 for v in crop)
    ):
        raise ValueError(
            "Select a rectangular crop within the image, or clear the crop."
        )
    x, y, width, height = crop
    x1, y1 = x + width, y + height
    if x1 > 1.0000001 or y1 > 1.0000001 or min(width * w, height * h) < 1:
        raise ValueError("Select a larger crop within the image, or clear the crop.")
    return (
        math.floor(x * w),
        math.floor(y * h),
        min(w, math.ceil(x1 * w)),
        min(h, math.ceil(y1 * h)),
    )


def _detect_script(text: str) -> str:
    has_dev = bool(_DEVANAGARI_RE.search(text))
    has_lat = bool(_LATIN_RE.search(text))
    if has_dev and has_lat:
        return "Mixed"
    if has_dev:
        return "Devanagari"
    if has_lat:
        return "Latin"
    return "Unknown"


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


def _rect_polygon(left: float, top: float, right: float, bottom: float) -> list[list[float]]:
    return [[left, top], [right, top], [right, bottom], [left, bottom]]


def prepare(
    data: bytes, filename: str, rotation: int = 0, crop: list | None = None
) -> tuple[bytes, dict]:
    """Reject mismatched types, truncated bodies, oversized and multi-frame images."""
    byte_limit = int(os.getenv("MAX_IMAGE_BYTES", "").strip() or "10485760")
    pixel_limit = int(os.getenv("MAX_PIXELS", "").strip() or "25000000")
    if len(data) > byte_limit:
        raise ValueError(
            f"Image exceeds {byte_limit / 1048576:g} MiB. Compress it and try again."
        )
    if rotation not in (0, 90, 180, 270):
        raise ValueError("Use a clockwise rotation of 0, 90, 180 or 270 degrees.")
    extension = Path(filename).suffix.lower()
    if extension not in _EXTENSIONS:
        raise ValueError(
            "Choose a JPEG or PNG image with a .jpg, .jpeg or .png extension."
        )
    try:
        with Image.open(io.BytesIO(data), formats=["JPEG", "PNG"]) as probe:
            if probe.width * probe.height > pixel_limit or max(probe.size) > 32767:
                raise Image.DecompressionBombError
            media = probe.format
            if media != _EXTENSIONS[extension]:
                raise ValueError(
                    "File content does not match its extension. Export it as JPEG or PNG."
                )
            if getattr(probe, "n_frames", 1) != 1:
                raise ValueError("Choose a single still picture per file.")
            if not data.endswith(
                b"\xff\xd9" if media == "JPEG" else b"\0\0\0\0IEND\xaeB\x60\x82"
            ):
                raise OSError
            probe.verify()
        with Image.open(io.BytesIO(data), formats=["JPEG", "PNG"]) as opened:
            opened.load()
            exif = opened.getexif().get(274, 1)
            img = ImageOps.exif_transpose(opened)
            if "A" in img.getbands() or "transparency" in img.info:
                rgba = img.convert("RGBA")
                img = Image.new("RGB", rgba.size, "white")
                img.paste(rgba, mask=rgba.getchannel("A"))
            elif img.mode != "RGB":
                img = img.convert("RGB")
            if rotation:
                img = img.rotate(-rotation, expand=True)
            _area(img.size, crop)
            img.info.clear()
            return _encode(img), {
                "width": img.width,
                "height": img.height,
                "format": media,
                "exif_orientation": exif if type(exif) is int else 1,
                "rotation": rotation,
                "crop": crop,
                "transforms": ["exif_transpose", "rotate_clockwise", "strip_metadata"]
                + (["crop_for_ocr"] if crop else []),
            }
    except Image.DecompressionBombError:
        raise ValueError(
            f"Resize below {pixel_limit:,} pixels and 32,767 pixels per side."
        ) from None
    except (
        OSError,
        UnidentifiedImageError,
        SyntaxError,
        TypeError,
        IndexError,
        OverflowError,
        RuntimeError,
    ) as err:
        raise ValueError(
            "Unreadable or damaged image. Export a fresh JPEG or PNG and retry."
        ) from err


def _score(value):
    if value is None:
        return None
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise RuntimeError("OCR produced a score outside the accepted 0–1 range.")
    return value


@lru_cache
def _version():
    return subprocess.check_output(
        ["tesseract", "--version"], timeout=5, text=True
    ).splitlines()[0]


def _configured_languages() -> list[str]:
    raw = os.getenv("OCR_LANGUAGES", "").strip() or "eng+hin"
    langs = [
        item.strip().lower()
        for item in raw.replace(",", "+").split("+")
        if item.strip()
    ]
    supported = [lang for lang in langs if SCRIPTS.get(lang, {}).get("available")]
    return supported or [k for k, v in SCRIPTS.items() if v["available"]]


def _resolve_paddle_dirs(lang: str) -> dict[str, str] | None:
    """Resolve det/rec/cls model directories for a language without downloading."""
    explicit_env = (
        "PADDLE_DEV_MODEL_DIR" if lang in ("devanagari", "hi", "hin") else "PADDLE_EN_MODEL_DIR"
    )
    override = os.getenv(explicit_env, "").strip()
    root_raw = os.getenv("PADDLE_MODEL_DIR", "").strip()
    roots = [Path(p) for p in (override, root_raw) if p]
    for root in roots:
        # Layout 1: separate per-language rec dir sharing root det/cls.
        lang_key = "devanagari" if lang in ("devanagari", "hi", "hin") else "en"
        det = root / lang_key / "det" if (root / lang_key / "det" / "inference.pdmodel").is_file() else root / "det"
        rec = root / lang_key / "rec"
        cls = root / lang_key / "cls" if (root / lang_key / "cls" / "inference.pdmodel").is_file() else root / "cls"
        if all((d / "inference.pdmodel").is_file() for d in (det, rec, cls)):
            return {"det_model_dir": str(det), "rec_model_dir": str(rec), "cls_model_dir": str(cls)}
        # Layout 2: legacy flat root/{det,rec,cls}.
        legacy = {f"{name}_model_dir": root / name for name in ("det", "rec", "cls")}
        if all((d / "inference.pdmodel").is_file() for d in legacy.values()):
            return {k: str(v) for k, v in legacy.items()}
    return None


def _paddle_status(languages: list[str]) -> dict:
    lang_key = "devanagari" if any(x in ("hin", "hi") for x in languages) else "en"
    en_ok = _resolve_paddle_dirs("en") is not None
    dev_ok = _resolve_paddle_dirs("devanagari") is not None
    models_ok = en_ok or (dev_ok if lang_key == "devanagari" else False)
    try:
        import numpy  # noqa: F401
        import paddleocr  # noqa: F401

        return {
            "status": "available" if models_ok else "unavailable",
            "engine": "paddle",
            "languages": languages,
            "models": {"en": en_ok, "devanagari": dev_ok},
        }
    except ImportError:
        return {
            "status": "unavailable",
            "engine": "paddle",
            "languages": languages,
            "models": {"en": en_ok, "devanagari": dev_ok},
        }


def _tesseract_status(languages: list[str]) -> dict:
    models_ok = all((_MODEL_DIR / f"{lang}.traineddata").is_file() for lang in languages)
    try:
        _version()
        return {
            "status": "available" if models_ok else "unavailable",
            "engine": "tesseract",
            "languages": languages,
        }
    except (OSError, subprocess.SubprocessError):
        return {"status": "unavailable", "engine": "tesseract", "languages": languages}


def engine_status() -> dict:
    """Non-sensitive OCR readiness check for /health and /api/readiness."""
    backend = os.getenv("OCR_ENGINE", "").strip().lower() or "tesseract"
    languages = _configured_languages()
    if backend == "paddle":
        return _paddle_status(languages)
    if backend == "tesseract":
        return _tesseract_status(languages)
    if backend == "hybrid":
        tess = _tesseract_status(languages)
        pad = _paddle_status(languages)
        any_ok = tess["status"] == "available" or pad["status"] == "available"
        return {
            "status": "available" if any_ok else "unavailable",
            "engine": "hybrid",
            "languages": languages,
            "components": {"tesseract": tess["status"], "paddle": pad["status"]},
        }
    return {"status": "unavailable", "engine": "invalid", "languages": languages}


def _run_tesseract_tsv(img: Image.Image, languages: str, psm: int = 6) -> tuple[str, list]:
    cmd = [
        "tesseract",
        "stdin",
        "stdout",
        "--tessdata-dir",
        str(_MODEL_DIR),
        "-l",
        languages,
        "--psm",
        str(psm),
        "-c",
        "tessedit_create_tsv=1",
    ]
    if not all(
        (_MODEL_DIR / f"{lang}.traineddata").is_file()
        for lang in languages.split("+")
    ):
        raise FileNotFoundError
    result = subprocess.run(
        cmd,
        input=_encode(img),
        capture_output=True,
        check=True,
        timeout=30,
        env={**os.environ, "OMP_THREAD_LIMIT": "1"},
    )
    if b"Failed loading language" in result.stderr:
        raise OSError
    version = _version()
    rows: dict[tuple[str, ...], list] = {}
    for row in result.stdout.decode("utf-8").splitlines():
        parts = row.split("\t", 11)
        if parts[0] != "5" or len(parts) != 12 or not parts[-1].strip():
            continue
        x, y, w, h = map(int, parts[6:10])
        score = _score(float(parts[10]) / 100)
        rows.setdefault(tuple(parts[1:5]), []).append(
            (x, y, x + w, y + h, parts[11], score)
        )
    lines = []
    for tokens in rows.values():
        xs, ys, xe, ye, words, scores = zip(*tokens, strict=False)
        lines.append((min(xs), min(ys), max(xe), max(ye), " ".join(words), min(scores)))
    return version, lines


def _tesseract(img: Image.Image, *, psm: int = 6, languages: str | None = None):
    langs = languages or "+".join(_configured_languages())
    try:
        version, lines = _run_tesseract_tsv(img, langs, psm=psm)
        engine = f"{version} • tessdata_fast 4.1.0 • {langs} • PSM {psm}"
    except (OSError, subprocess.SubprocessError) as err:
        raise RuntimeError(
            "OCR unavailable. Check Tesseract, language data and worker capacity. Retry."
        ) from err
    return engine, version, lines


@lru_cache
def _paddle_model(lang: str = "en"):
    # Optional offline PaddleOCR 2.10 CPU profile. Never download during an inspection.
    os.environ.setdefault("DISABLE_MODEL_SOURCE_CHECK", "True")
    dirs = _resolve_paddle_dirs(lang)
    if not dirs:
        raise RuntimeError("Install Paddle models before starting a worker.")
    import paddleocr

    threads = max(1, int(os.getenv("PADDLE_CPU_THREADS", "2").strip() or "2"))
    return paddleocr.__version__, paddleocr.PaddleOCR(
        lang=lang,
        use_gpu=False,
        use_angle_cls=True,
        show_log=False,
        cpu_threads=threads,
        **dirs,
    )


def _paddle_lang(hint_text: str = "") -> str:
    override = os.getenv("OCR_PADDLE_LANG", "").strip().lower()
    if override and not hint_text:
        return override
    if hint_text:
        return "devanagari" if _DEVANAGARI_RE.search(hint_text) else "en"
    langs = _configured_languages()
    return "devanagari" if "hin" in langs or "hi" in langs else "en"


def _paddle(img: Image.Image, lang: str | None = None):
    selected = lang or _paddle_lang()
    try:
        import numpy as np

        version, model = _paddle_model(selected)
        blocks = model.ocr(np.asarray(img)[:, :, ::-1].copy(), cls=True)
    except (ImportError, OSError, KeyError, RuntimeError, ValueError) as err:
        raise RuntimeError(
            "PaddleOCR unavailable. Check optional packages and PADDLE_MODEL_DIR."
        ) from err
    lines = []
    for block in blocks:
        for polygon, (text, confidence) in block or []:
            xs, ys = zip(*polygon, strict=False)
            lines.append(
                (
                    min(xs),
                    min(ys),
                    max(xs),
                    max(ys),
                    text,
                    _score(float(confidence)),
                    [[float(p[0]), float(p[1])] for p in polygon],
                )
            )
    return f"PaddleOCR {version} • PP-OCRv4 • {selected}", str(version), lines


def _extract_line_signature(text: str) -> tuple[str | None, str | None, str | None, str | None]:
    """Parse one OCR line using the conservative field extractor."""
    found = _parse_fields([{"lines": [{"id": "probe", "text": text, "confidence": 0.99}]}])
    if not found:
        return None, None, None, None
    f = found[0]
    return f["key"], f["value"], f["unit"], f["issue"]


def _numeric_anchors(text: str) -> list[str]:
    trans = text.translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    return _NUM_ANCHOR_RE.findall(trans)


def _box_iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    ix0, iy0 = max(a[0], b[0]), max(a[1], b[1])
    ix1, iy1 = min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0.0, ix1 - ix0), max(0.0, iy1 - iy0)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    aa = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    ab = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    return inter / max(1e-9, aa + ab - inter)


def _merge_psm3_lines(primary_rows: list, psm3_rows: list) -> list:
    """Append boxed/callout lines detected by PSM 3 that PSM 6 completely missed.

    Also allows an overlapping PSM 3 line to supersede an unparsed/corrupted critical
    PSM 6 line only when PSM 3 parses cleanly with matching numeric anchors.
    """
    merged = list(primary_rows)
    for cand in psm3_rows:
        cx0, cy0, cx1, cy1, ctext, cscore = cand
        if cx1 <= cx0 or cy1 <= cy0 or not ctext.strip():
            continue
        best_idx = -1
        best_iou = 0.0
        for idx, base in enumerate(merged):
            iou = _box_iou((cx0, cy0, cx1, cy1), (base[0], base[1], base[2], base[3]))
            if iou > best_iou:
                best_iou = iou
                best_idx = idx
        if best_iou < 0.25:
            # Check center containment so nested/tighter text boxes aren't duplicated.
            ccx, ccy = (cx0 + cx1) / 2.0, (cy0 + cy1) / 2.0
            inside = any(
                b[0] <= ccx <= b[2] and b[1] <= ccy <= b[3]
                for b in merged
            )
            if not inside:
                merged.append(cand)
        elif best_idx >= 0:
            base = merged[best_idx]
            orig_k, orig_v, _, orig_issue = _extract_line_signature(base[4])
            cand_k, cand_v, _, cand_issue = _extract_line_signature(ctext)
            if (
                cand_k in _CRITICAL_KEYS
                and cand_v
                and not cand_issue
                and (not orig_v or orig_issue or orig_k != cand_k)
            ):
                orig_nums = _numeric_anchors(base[4])
                cand_nums = _numeric_anchors(ctext)
                if cand_nums and (not orig_nums or all(n in cand_nums for n in orig_nums)):
                    merged[best_idx] = cand
    return merged


_PRICE_KW_RE = re.compile(
    r"\b(?:mrp|m\.?r\.?p\.?|price|incl(?:usive)?|tax(?:es)?|rs|inr)\b|₹|मूल्य|कर",
    re.IGNORECASE,
)
_AMOUNT_TAIL_RE = re.compile(r"([0-9]{1,7}(?:,[0-9]{2,3})*(?:\.[0-9]{1,2})?)")


def _needs_psm3(raw_rows: list) -> bool:
    """Run supplemental PSM 3 only when PSM 6 may have skipped boxed/callout zones."""
    if not raw_rows or len(raw_rows) < 4:
        return True
    confs = [r[5] for r in raw_rows if r[5] is not None]
    if confs and (sum(confs) / len(confs)) < 0.78:
        return True
    has_valid_mrp = False
    has_price_kw = False
    for r in raw_rows:
        txt = r[4]
        if _PRICE_KW_RE.search(txt):
            has_price_kw = True
        k, v, _, issue = _extract_line_signature(txt)
        if k == "mrp" and v and not issue:
            has_valid_mrp = True
    return has_price_kw and not has_valid_mrp


def _needs_recheck(text: str, score: float | None) -> tuple[bool, str]:
    """Decide whether a line deserves real pixel-level re-recognition."""
    key, value, unit, issue = _extract_line_signature(text)
    if key == "mrp" and not unit and re.search(r"(?:^|[:\s])(?:[¥¢€=~F]|रे|I!|If|R)\s*[0-9]", text):
        return True, "suspected_rupee_glyph"
    if key in _CRITICAL_KEYS and (not value or issue):
        return True, f"unparsed_{key}"
    if key in _CRITICAL_KEYS and score is not None and score < 0.85:
        return True, f"low_conf_{key}"
    # Specific pixel-level trigger: digit followed by isolated '6', '६', '9', 'm1', 'k9'
    # could be misread unit glyph on a net quantity declaration.
    if re.search(r"[0-9०-९]\s*(?:6|६|9|m1|k9)\s*$", text, re.IGNORECASE) and (
        key == "net_quantity" or re.search(r"\bnet\b", text, re.IGNORECASE)
    ):
        return True, "suspected_unit_glyph"
    return False, ""


def _prepare_mrp_crop(clean_img: Image.Image, box_px: tuple[int, int, int, int], *, scale: float = 1.5, pad: int = 12) -> Image.Image:
    """Crop an MRP line with horizontal headroom so leading '1'/'M' stay intact."""
    w, h = clean_img.size
    x0 = max(0, int(math.floor(box_px[0])) - pad)
    y0 = max(0, int(math.floor(box_px[1])) - max(6, pad // 2))
    x1 = min(w, int(math.ceil(box_px[2])) + pad)
    y1 = min(h, int(math.ceil(box_px[3])) + max(6, pad // 2))
    crop = clean_img.crop((x0, y0, max(x0 + 1, x1), max(y0 + 1, y1))).convert("RGB")
    if scale > 1.05:
        crop = crop.resize(
            (max(1, int(round(crop.width * scale))), max(1, int(round(crop.height * scale)))),
            Image.Resampling.LANCZOS,
        )
    bordered = ImageOps.expand(crop, border=16, fill="white")
    gray = bordered.convert("L")
    lo, hi = gray.getextrema()
    if 0 < hi - lo < 180:
        bordered = ImageOps.autocontrast(gray, cutoff=0.5).convert("RGB")
    return bordered


def _run_mrp_psm13(clean_img: Image.Image, box_px: tuple[int, int, int, int]) -> tuple[str, float, str] | None:
    """Read an MRP line with Tesseract PSM 13 (raw line) at 1.5x to recover leading digits."""
    crop = _prepare_mrp_crop(clean_img, box_px, scale=1.5, pad=14)
    try:
        _, rows = _run_tesseract_tsv(crop, "eng", psm=13)
    except (OSError, subprocess.SubprocessError):
        return None
    if not rows:
        return None
    text = " ".join(r[4] for r in rows).strip()
    confs = [r[5] for r in rows if r[5] is not None]
    if not text or not confs:
        return None
    return text, min(confs), "tesseract_crop_psm13_eng"


def _extract_last_amount(text: str) -> str | None:
    """Extract the trailing numeric price amount printed on an MRP line (never guessing decimals)."""
    trans = text.translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    # Strip trailing '(incl. of all taxes)' clause first so no stray digits appear.
    trans = re.sub(r"\(?\s*incl(?:usive)?\.?\s*(?:of\s+)?(?:all\s+)?taxes\s*\)?", "", trans, flags=re.IGNORECASE)
    matches = _AMOUNT_TAIL_RE.findall(trans)
    return matches[-1].replace(",", "") if matches else None


def _recheck_mrp_currency_ncc(
    clean_img: Image.Image,
    box_px: tuple[int, int, int, int],
    original_text: str,
    original_conf: float | None,
    alt_text: str | None,
    alt_conf: float | None,
    *,
    has_indian_ctx: bool,
) -> tuple[str, float, str, dict] | None:
    """Verify currency glyph pixels via NCC before normalizing a garbled MRP currency mark."""
    w, h = clean_img.size
    pad_x = max(8, int((box_px[3] - box_px[1]) * 0.30))
    pad_y = max(4, int((box_px[3] - box_px[1]) * 0.25))
    raw_crop = clean_img.crop(
        (
            max(0, int(math.floor(box_px[0])) - pad_x),
            max(0, int(math.floor(box_px[1])) - pad_y),
            min(w, int(math.ceil(box_px[2])) + pad_x),
            min(h, int(math.ceil(box_px[3])) + pad_y),
        )
    )
    orig_amt = _extract_last_amount(original_text)
    alt_amt = _extract_last_amount(alt_text) if alt_text else None
    chosen_amt = orig_amt
    chosen_conf = original_conf if original_conf is not None else 0.75
    amount_source = "primary"
    prefix_expanded = False
    if alt_amt and orig_amt:
        # Only adopt a longer amount from PSM 13/Paddle if its decimal/suffix matches orig
        # (prevents replacing an unrelated number; caps confidence below 0.85 for review).
        if alt_amt == orig_amt:
            chosen_amt = orig_amt
            chosen_conf = max(chosen_conf, alt_conf or 0.0)
            amount_source = "corroborated"
        elif (
            "." in orig_amt
            and "." in alt_amt
            and len(alt_amt) > len(orig_amt)
            and alt_amt.split(".")[1] == orig_amt.split(".")[1]
            and alt_amt.split(".")[0].endswith(orig_amt.split(".")[0][-1:])
        ):
            chosen_amt = alt_amt
            chosen_conf = min(alt_conf if alt_conf is not None else chosen_conf, 0.84)
            amount_source = "prefix_recovered"
            prefix_expanded = True
    elif alt_amt and not orig_amt:
        chosen_amt = alt_amt
        chosen_conf = min(alt_conf if alt_conf is not None else 0.75, 0.84)
        amount_source = "alt_ocr"
        prefix_expanded = True
    if not chosen_amt:
        return None
    # Reject bare 9+ digit integer without decimal (likely phone/code) or zero/truncated fragments ('00', '05').
    if len(re.sub(r"\D", "", chosen_amt)) >= 9 and "." not in chosen_amt:
        return None
    if re.fullmatch(r"0\d+", chosen_amt):
        return None
    try:
        if float(chosen_amt) <= 0:
            return None
    except ValueError:
        return None

    # 1) Try single-symbol '₹' NCC first.
    best_rupee = None
    for sym_crop in _vc.find_symbol_crops(raw_crop):
        res = _vc.classify_rupee_glyph(sym_crop, has_indian_context=has_indian_ctx)
        if res.get("is_rupee") and (best_rupee is None or res["rupee_ncc"] > best_rupee["rupee_ncc"]):
            best_rupee = res
    if best_rupee is not None:
        rncc = float(best_rupee["rupee_ncc"])
        rmargin = float(best_rupee.get("margin", 0.0))
        if amount_source == "corroborated" and rncc >= 0.85 and rmargin >= 0.20 and chosen_conf < 0.70:
            # Garbled ₹ glyph pulled down min(word_confs) even though two OCR passes agreed on
            # the exact amount and pixels verified ₹ strongly; cap at 0.84 so a human confirms.
            ncc_conf = min(0.84, rncc)
        else:
            ncc_conf = min(chosen_conf, rncc)
        if prefix_expanded:
            ncc_conf = min(ncc_conf, 0.84)
        return (
            f"MRP: ₹ {chosen_amt}",
            round(ncc_conf, 4),
            "currency_ncc_rupee",
            {
                "currency_evidence": best_rupee,
                "amount_source": amount_source,
                "prefix_expanded": prefix_expanded,
                "normalization_reason": "pixel_ncc_verified_rupee_glyph",
            },
        )

    # 2) Try multi-char currency word ('INR', 'Rs.', 'Rs') NCC.
    best_word = None
    for w_crop in _vc.find_currency_word_crops(raw_crop):
        res = _vc.classify_currency_word(w_crop)
        if res.get("is_inr") and (best_word is None or res["inr_ncc"] > best_word["inr_ncc"]):
            best_word = res
    if best_word is not None:
        wncc = float(best_word["inr_ncc"])
        wmargin = float(best_word.get("margin", 0.0))
        if amount_source == "corroborated" and wncc >= 0.85 and wmargin >= 0.25 and chosen_conf < 0.70:
            ncc_conf = min(0.84, wncc)
        else:
            ncc_conf = min(chosen_conf, wncc)
        if prefix_expanded:
            ncc_conf = min(ncc_conf, 0.84)
        tok = best_word["best_symbol"]
        return (
            f"MRP: {tok} {chosen_amt}",
            round(ncc_conf, 4),
            "currency_ncc_word",
            {
                "currency_evidence": best_word,
                "amount_source": amount_source,
                "prefix_expanded": prefix_expanded,
                "normalization_reason": f"pixel_ncc_verified_{tok}_word",
            },
        )

    return None


def _recheck_with_tesseract(
    clean_img: Image.Image, box_px: tuple[int, int, int, int], original_text: str, *, reason: str = ""
) -> tuple[str, float, str] | None:
    """Re-read one cropped line with Tesseract PSM 7 on clean upscaled pixels."""
    is_mrp = reason in ("suspected_rupee_glyph", "unparsed_mrp", "low_conf_mrp") or (
        _extract_line_signature(original_text)[0] == "mrp"
    )
    crop = preprocess_line_crop(clean_img, box_px, pad=14 if is_mrp else 12)
    use_hin = is_mrp or (
        bool(_DEVANAGARI_RE.search(original_text))
        and not re.search(r"^\s*net\b", original_text, re.IGNORECASE)
    )
    langs = "eng+hin" if use_hin else "eng"
    try:
        _, rows = _run_tesseract_tsv(crop, langs, psm=7)
    except (OSError, subprocess.SubprocessError):
        return None
    if not rows:
        return None
    text = " ".join(r[4] for r in rows).strip()
    conf = min(r[5] for r in rows if r[5] is not None) if any(r[5] is not None for r in rows) else None
    if conf is None or not text:
        return None
    return text, conf, f"tesseract_crop_psm7_{langs}"


def _recheck_with_paddle(
    clean_img: Image.Image, box_px: tuple[int, int, int, int], original_text: str
) -> tuple[str, float, str] | None:
    """Re-read one cropped line with PaddleOCR rec-only (det=False, cls=False) when supported."""
    is_mrp = _extract_line_signature(original_text)[0] == "mrp"
    crop = preprocess_line_crop(clean_img, box_px, pad=14 if is_mrp else 10, target_height=64)
    lang = "devanagari" if (_DEVANAGARI_RE.search(original_text) and not is_mrp) else "en"
    try:
        import numpy as np

        _, model = _paddle_model(lang)
        arr = np.asarray(crop)[:, :, ::-1].copy()
        try:
            blocks = model.ocr(arr, det=False, cls=False)
        except TypeError:
            blocks = model.ocr(arr, cls=True)
    except (ImportError, OSError, KeyError, RuntimeError, ValueError):
        return None
    texts: list[str] = []
    confs: list[float] = []
    for block in blocks or []:
        for entry in block or []:
            if (
                isinstance(entry, (list, tuple))
                and len(entry) == 2
                and isinstance(entry[0], str)
            ):
                txt, sc = entry[0], entry[1]
            elif (
                isinstance(entry, (list, tuple))
                and len(entry) == 2
                and isinstance(entry[1], (list, tuple))
                and len(entry[1]) == 2
            ):
                txt, sc = entry[1][0], entry[1][1]
            else:
                continue
            if txt and str(txt).strip():
                texts.append(str(txt).strip())
                confs.append(_score(float(sc)))
    if not texts or not confs:
        return None
    return " ".join(texts), min(confs), f"paddle_rec_{lang}"


_DATE_KEYS = {"manufacture_date", "packing_date", "import_date", "best_before", "use_by"}


def _reconcile_candidate(
    original_text: str,
    original_conf: float | None,
    candidate_text: str,
    candidate_conf: float,
    method: str,
    reason: str,
    extra_meta: dict | None = None,
) -> tuple[str, float | None, dict, bool]:
    """Compare original and re-read values by parsed structure, never blind max confidence."""
    orig_k, orig_v, orig_u, orig_issue = _extract_line_signature(original_text)
    cand_k, cand_v, cand_u, cand_issue = _extract_line_signature(candidate_text)

    recovery = {
        "method": method,
        "reason": reason,
        "original_text": original_text,
        "original_confidence": original_conf,
        "candidate_text": candidate_text,
        "candidate_confidence": candidate_conf,
        "adopted": False,
        "conflict": False,
    }
    if extra_meta:
        recovery.update(extra_meta)

    # Exact agreement on parsed critical declaration.
    if orig_k and cand_k == orig_k and orig_v and cand_v == orig_v and orig_u == cand_u and not orig_issue and not cand_issue:
        recovery["agreement"] = True
        return original_text, original_conf, recovery, False

    # Case 1: Original was unparsed / had issue; candidate parses cleanly AND matches numeric anchors.
    if (not orig_v or orig_issue) and cand_k and cand_v and not cand_issue:
        orig_nums = _numeric_anchors(original_text)
        cand_nums = _numeric_anchors(candidate_text)
        adopted_conf = candidate_conf
        anchor_ok = False
        if cand_k in _DATE_KEYS:
            # Dates must retain every numeric component seen in the primary read; if the
            # primary read was truncated/corrupted (<3 numeric tokens), cap confidence below
            # 0.85 so a guessed digit (e.g. 2027-03-z -> 2027-03-02) routes to human review.
            anchor_ok = bool(cand_nums) and (not orig_nums or all(n in cand_nums for n in orig_nums))
            if len(orig_nums) < 3:
                adopted_conf = min(candidate_conf, 0.84)
        elif orig_k == "batch" and cand_k == "batch" and not orig_v and candidate_conf >= 0.85:
            # Conservative space-split batch recovery (e.g. 'Batch: 1231 27' -> 'Batch: LX3127'):
            # require identical non-whitespace length and matching trailing 2+ digits; cap < 0.85.
            body = re.sub(r"^(?:batch(?:/lot)?|lot)(?:\s+(?:number|no\.?|code))?\s*[:;|]?\s*", "", original_text, flags=re.IGNORECASE)
            orig_compact = re.sub(r"\s+", "", body)
            if (
                len(orig_compact) == len(cand_v)
                and len(cand_v) >= 4
                and orig_compact[-2:] == cand_v[-2:]
                and orig_compact[-2:].isdigit()
            ):
                anchor_ok = True
                adopted_conf = min(candidate_conf, 0.84)
        else:
            anchor_ok = bool(cand_nums) and (cand_nums[0] in orig_nums or not orig_nums)
            # Special case: ₹ -> F/¥/रे or dropped leading digit on MRP (e.g. 96.50 -> 156.50,
            # 4.50 -> 134.50, 23.00 -> 123.00). Require matching decimal tail & cap < 0.85
            # whenever leading digits changed.
            if orig_k == "mrp" and cand_k == "mrp" and cand_u == "INR":
                if orig_v and cand_v == orig_v:
                    anchor_ok = True
                elif method.startswith("currency_ncc_"):
                    anchor_ok = True
                    if extra_meta and extra_meta.get("prefix_expanded"):
                        adopted_conf = min(candidate_conf, 0.84)
                elif not anchor_ok and orig_nums and cand_nums:
                    o_last, c_last = orig_nums[-1], cand_nums[-1]
                    if (
                        "." in o_last
                        and "." in c_last
                        and len(c_last) > len(o_last)
                        and c_last.split(".")[1] == o_last.split(".")[1]
                        and c_last.split(".")[0].endswith(o_last.split(".")[0][-1:])
                    ):
                        anchor_ok = True
                        adopted_conf = min(candidate_conf, 0.84)
                        recovery["prefix_expanded"] = True
        if anchor_ok and candidate_conf >= (0.58 if method.startswith("currency_ncc_") else 0.70):
            recovery["adopted"] = True
            recovery["adopted_confidence"] = adopted_conf
            return candidate_text, adopted_conf, recovery, False

    # Case 2: Both parsed cleanly to DIFFERENT values -> preserve conflict, do NOT pick blindly!
    if orig_k and cand_k == orig_k and orig_v and cand_v and (orig_v != cand_v or orig_u != cand_u):
        recovery["conflict"] = True
        return original_text, original_conf, recovery, True

    return original_text, original_conf, recovery, False


def _map_to_full_box(
    left: float,
    top: float,
    right: float,
    bottom: float,
    crop_offset: tuple[int, int, int, int],
    full_size: tuple[int, int],
    prep_meta: dict,
) -> list[float]:
    W, H = full_size
    x, y, r, b = crop_offset
    ocr_w, ocr_h = prep_meta["ocr_size"]
    pre_w, pre_h = prep_meta["pre_deskew_size"]
    base_w, base_h = prep_meta["base_size"]
    # Invert deskew if applied.
    if prep_meta["deskew_angle"]:
        left, top, right, bottom = map_box_from_deskew(
            (left, top, right, bottom),
            (pre_w, pre_h),
            (ocr_w, ocr_h),
            prep_meta["deskew_angle"],
        )
    # Invert optional upscaling back to crop coords.
    sx = (r - x) / max(1.0, float(base_w)) * (base_w / max(1.0, float(pre_w)))
    sy = (b - y) / max(1.0, float(base_h)) * (base_h / max(1.0, float(pre_h)))
    bx = max(0.0, min(1.0, (x + left * sx) / W))
    by = max(0.0, min(1.0, (y + top * sy) / H))
    bx2 = max(bx, min(1.0, (x + right * sx) / W))
    by2 = max(by, min(1.0, (y + bottom * sy) / H))
    return [bx, by, bx2 - bx, by2 - by]


_OCR_RESULT_CACHE: dict[str, dict] = {}


def recognize(display_png: bytes, image_id: str, metadata: dict) -> dict:
    import time

    started = time.perf_counter()
    backend = os.getenv("OCR_ENGINE", "").strip().lower() or "tesseract"
    if backend not in ("paddle", "tesseract", "hybrid"):
        raise RuntimeError("Unsupported OCR_ENGINE. Configure tesseract, paddle, or hybrid.")

    max_work_side = max(400, int(os.getenv("OCR_MAX_WORK_SIDE", "").strip() or "3000"))
    max_rechecks = int(os.getenv("OCR_MAX_RECHECKS", "").strip() or "0")
    use_cache = os.getenv("OCR_ENABLE_RESULT_CACHE", "0").strip() == "1"
    cache_key = None
    if use_cache:
        import copy
        import hashlib

        cache_sig = "|".join([
            backend,
            str(max_work_side),
            str(max_rechecks),
            os.getenv("OCR_LANGUAGES", ""),
            os.getenv("OCR_ENABLE_PSM3_FALLBACK", "1"),
            os.getenv("OCR_ENABLE_DESKEW", "1"),
            str(metadata.get("crop") or ""),
        ])
        cache_key = hashlib.sha256(cache_sig.encode() + b"\0" + display_png).hexdigest()
        hit = _OCR_RESULT_CACHE.get(cache_key)
        if hit is not None:
            cloned = copy.deepcopy(hit)
            cloned["image_id"] = image_id
            cloned["cache_hit"] = True
            return cloned

    telemetry = {
        "psm3_ran": False,
        "rechecks_run": 0,
        "rechecks_skipped_cap": 0,
        "rechecks_adopted": 0,
        "psm13_ran": 0,
        "currency_ncc_checks": 0,
        "currency_ncc_adopted": 0,
        "max_work_side": max_work_side,
        "max_rechecks": max_rechecks,
    }

    with Image.open(io.BytesIO(display_png)) as full:
        W, H = full.size
        x, y, r, b = _area(full.size, metadata.get("crop"))
        crop_img = full.crop((x, y, r, b))
        work_thumb = crop_img.copy()
        work_thumb.thumbnail((max_work_side, max_work_side), Image.Resampling.LANCZOS)
        codes = decode(work_thumb, image_id, (x / W, y / H, (r - x) / W, (b - y) / H))

        quality = assess_quality(work_thumb)
        allow_deskew = os.getenv("OCR_ENABLE_DESKEW", "1").strip() != "0"
        allow_persp = os.getenv("OCR_ENABLE_PERSPECTIVE", "0").strip() == "1"
        img, prep_meta = preprocess_for_ocr(
            work_thumb,
            quality=quality,
            allow_deskew=allow_deskew,
            allow_perspective=allow_persp,
        )
        # Keep un-thresholded clean image aligned with OCR frame for targeted line re-reads.
        clean_for_reocr = img

        primary = backend
        warnings: list[str] = []
        if backend == "hybrid":
            pref = os.getenv("OCR_HYBRID_PRIMARY", "tesseract").strip().lower()
            primary = "paddle" if pref == "paddle" else "tesseract"
            if primary == "paddle" and _paddle_status(_configured_languages())["status"] != "available":
                primary = "tesseract"
                warnings.append("Secondary engine (paddle) unavailable; ran tesseract only.")

        if primary == "tesseract":
            engine_label, engine_ver, raw_rows = _tesseract(img)
            # Selective supplemental PSM 3 pass recovers boxed/callout declarations (e.g. MRP badges)
            # without paying the latency cost on clean uniform panels that already parsed cleanly.
            psm3_mode = os.getenv("OCR_ENABLE_PSM3_FALLBACK", "1").strip().lower()
            should_psm3 = (
                psm3_mode not in ("0", "false", "off")
                and not quality["is_blank"]
                and (psm3_mode == "always" or _needs_psm3(raw_rows))
            )
            if should_psm3:
                telemetry["psm3_ran"] = True
                langs = "+".join(_configured_languages())
                try:
                    _, psm3_rows = _run_tesseract_tsv(img, langs, psm=3)
                    raw_rows = _merge_psm3_lines(raw_rows, psm3_rows)
                except (OSError, subprocess.SubprocessError):
                    pass
            rows = [
                (left, top, right, bottom, txt, sc, _rect_polygon(left, top, right, bottom))
                for left, top, right, bottom, txt, sc in raw_rows
            ]
            primary_name = "tesseract"
        else:
            engine_label, engine_ver, rows = _paddle(img)
            primary_name = "paddle"

        if backend == "hybrid":
            engine_label = f"hybrid({primary_name}) • {engine_label}"

        panel_indian_ctx = _vc.has_indian_mrp_context([row[4] for row in rows])
        enable_ncc = os.getenv("OCR_ENABLE_CURRENCY_NCC", "1").strip() != "0"

        lines = []
        conflicts = []
        for left, top, right, bottom, text, score, polygon in rows:
            if right <= left or bottom <= top:
                continue
            raw_text = text
            final_text = text
            final_score = score
            final_engine = primary_name
            recovery = None

            need, reason = _needs_recheck(text, score)
            if need and not quality["is_blank"] and max_rechecks > 0 and telemetry["rechecks_run"] >= max_rechecks:
                telemetry["rechecks_skipped_cap"] += 1
                need = False
            if need and not quality["is_blank"]:
                telemetry["rechecks_run"] += 1
                is_mrp = reason in ("suspected_rupee_glyph", "unparsed_mrp", "low_conf_mrp")
                cand = None
                extra_meta = None
                if backend == "hybrid":
                    if primary_name == "tesseract" and reason != "suspected_rupee_glyph":
                        cand = _recheck_with_paddle(clean_for_reocr, (left, top, right, bottom), text)
                        if cand is None:
                            warnings.append("Secondary engine (paddle) unavailable for uncertain region; used crop re-OCR.")
                            cand = _recheck_with_tesseract(clean_for_reocr, (left, top, right, bottom), text, reason=reason)
                    else:
                        cand = _recheck_with_tesseract(clean_for_reocr, (left, top, right, bottom), text, reason=reason)
                elif primary_name == "tesseract":
                    cand = _recheck_with_tesseract(clean_for_reocr, (left, top, right, bottom), text, reason=reason)
                elif primary_name == "paddle" and reason == "suspected_rupee_glyph":
                    cand = _recheck_with_tesseract(clean_for_reocr, (left, top, right, bottom), text, reason=reason)

                # For MRP lines that still lack a clean INR parse, try PSM 13 (raw line @ 1.5x)
                # to recover clipped leading digits (e.g. '4.50' -> '134.50', '96.50' -> '156.50').
                alt_text = cand[0] if cand else None
                alt_conf = cand[1] if cand else None
                cand_parsed_ok = False
                if cand is not None:
                    ck, cv, cu, ci = _extract_line_signature(cand[0])
                    cand_parsed_ok = bool(ck == "mrp" and cv and cu == "INR" and not ci)
                if is_mrp and not cand_parsed_ok and primary_name in ("tesseract", "paddle"):
                    telemetry["psm13_ran"] += 1
                    psm13_cand = _run_mrp_psm13(clean_for_reocr, (left, top, right, bottom))
                    if psm13_cand is not None:
                        p13_k, p13_v, p13_u, p13_i = _extract_line_signature(psm13_cand[0])
                        if p13_k == "mrp" and p13_v and p13_u == "INR" and not p13_i:
                            cand = psm13_cand
                            cand_parsed_ok = True
                        elif alt_text is None or (
                            _extract_last_amount(psm13_cand[0])
                            and len(_extract_last_amount(psm13_cand[0]) or "") > len(_extract_last_amount(alt_text) or "")
                        ):
                            alt_text, alt_conf = psm13_cand[0], psm13_cand[1]

                # If still missing a clean INR currency parse on an MRP line, verify actual
                # printed currency glyph/word pixels via NCC before normalizing.
                if is_mrp and not cand_parsed_ok and enable_ncc:
                    telemetry["currency_ncc_checks"] += 1
                    ncc_hit = _recheck_mrp_currency_ncc(
                        clean_for_reocr,
                        (left, top, right, bottom),
                        raw_text,
                        score,
                        alt_text,
                        alt_conf,
                        has_indian_ctx=panel_indian_ctx,
                    )
                    if ncc_hit is not None:
                        cand = (ncc_hit[0], ncc_hit[1], ncc_hit[2])
                        extra_meta = ncc_hit[3]

                if cand is not None:
                    cand_text, cand_conf, method = cand
                    final_text, final_score, recovery, is_conflict = _reconcile_candidate(
                        raw_text, score, cand_text, cand_conf, method, reason, extra_meta=extra_meta
                    )
                    if recovery.get("adopted"):
                        telemetry["rechecks_adopted"] += 1
                        if method.startswith("currency_ncc_"):
                            telemetry["currency_ncc_adopted"] += 1
                        final_engine = f"{primary_name}+{method.split('_')[0]}"
                    if is_conflict:
                        conflicts.append(
                            {
                                "image_id": image_id,
                                "original_text": raw_text,
                                "candidate_text": cand_text,
                                "method": method,
                                "reason": reason,
                            }
                        )

            box = _map_to_full_box(left, top, right, bottom, (x, y, r, b), (W, H), prep_meta)
            entry = {
                "id": uuid4().hex,
                "image_id": image_id,
                "text": final_text,
                "raw_text": raw_text,
                "normalized_text": _normalize_text(final_text),
                "box": box,
                "polygon": polygon,
                "script": _detect_script(final_text),
                "engine": final_engine,
                "engine_version": str(engine_ver),
                "confidence": final_score,
            }
            if recovery is not None:
                entry["recovery"] = recovery
            lines.append(entry)

        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        result = {
            "engine": engine_label,
            "engine_name": backend,
            "engine_version": str(engine_ver),
            "languages": _configured_languages(),
            "lines": lines,
            "codes": codes,
            "transforms": prep_meta["transforms"],
            "quality": quality,
            "preprocessing": {
                "deskew_angle": prep_meta["deskew_angle"],
                "perspective_applied": prep_meta["perspective_applied"],
                "scale": prep_meta["scale"],
            },
            "warnings": list(dict.fromkeys(warnings)),
            "conflicts": conflicts,
            "telemetry": telemetry,
            "elapsed_ms": elapsed_ms,
            "image_id": image_id,
            "ocr_size": list(img.size),
        }
        if use_cache and cache_key:
            import copy

            if len(_OCR_RESULT_CACHE) >= 64:
                _OCR_RESULT_CACHE.pop(next(iter(_OCR_RESULT_CACHE)))
            _OCR_RESULT_CACHE[cache_key] = copy.deepcopy(result)
        return result
