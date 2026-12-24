"""Private OCR boundary. All coordinates are relative to the displayed full panel."""

from __future__ import annotations

import io
import math
import os
import subprocess
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError

from .vision_codes import compare, decode
from .vision_fields import extract

__all__ = ["SCRIPTS", "compare", "extract", "prepare", "recognize"]

SCRIPTS = {
    "eng": {"name": "English", "script": "Latin", "available": True},
    "hin": {"name": "Hindi", "script": "Devanagari", "available": True},
    "tam": {"name": "Tamil", "script": "Tamil", "available": False},
    "ben": {"name": "Bengali", "script": "Bengali", "available": False},
    "tel": {"name": "Telugu", "script": "Telugu", "available": False},
}
_MODEL_DIR = Path(__file__).with_name("vision_models")
_EXTENSIONS = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG"}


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


def engine_status() -> dict:
    """Non-sensitive OCR readiness check for /health and /api/readiness."""
    backend = os.getenv("OCR_ENGINE", "").strip().lower() or "tesseract"
    languages = _configured_languages()
    if backend == "paddle":
        root = os.getenv("PADDLE_MODEL_DIR", "").strip()
        if not root:
            return {"status": "unavailable", "engine": "paddle", "languages": languages}
        p = Path(root)
        models_ok = all((p / name / "inference.pdmodel").is_file() for name in ("det", "rec", "cls"))
        try:
            import numpy  # noqa: F401
            import paddleocr  # noqa: F401
            return {
                "status": "available" if models_ok else "unavailable",
                "engine": "paddle",
                "languages": languages,
            }
        except ImportError:
            return {"status": "unavailable", "engine": "paddle", "languages": languages}
    if backend == "tesseract":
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
    return {"status": "unavailable", "engine": "invalid", "languages": languages}


def _tesseract(img):
    # One engine pass lets Tesseract choose a language per word on mixed lines.
    languages = "+".join(_configured_languages())
    cmd = [
        "tesseract",
        "stdin",
        "stdout",
        "--tessdata-dir",
        str(_MODEL_DIR),
        "-l",
        languages,
        "--psm",
        "6",
        "-c",
        "tessedit_create_tsv=1",
    ]
    try:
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
        engine = f"{_version()} • tessdata_fast 4.1.0 • {languages} • PSM 6"
    except (OSError, subprocess.SubprocessError) as err:
        raise RuntimeError(
            "OCR unavailable. Check Tesseract, language data and worker capacity. Retry."
        ) from err
    rows = {}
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
    return engine, lines


@lru_cache
def _paddle_model(lang: str = "en"):
    # Optional offline PaddleOCR 2.10 CPU profile. Never download during an inspection.
    root = Path(os.environ["PADDLE_MODEL_DIR"])
    dirs = {f"{name}_model_dir": str(root / name) for name in ("det", "rec", "cls")}
    if not all((Path(d) / "inference.pdmodel").is_file() for d in dirs.values()):
        raise RuntimeError("Install Paddle models before starting a worker.")
    import paddleocr

    return paddleocr.__version__, paddleocr.PaddleOCR(
        lang=lang,
        use_gpu=False,
        use_angle_cls=True,
        show_log=False,
        cpu_threads=1,
        **dirs,
    )


def _paddle_lang() -> str:
    override = os.getenv("OCR_PADDLE_LANG", "").strip().lower()
    if override:
        return override
    langs = _configured_languages()
    return "devanagari" if "hin" in langs or "hi" in langs else "en"


def _paddle(img):
    lang = _paddle_lang()
    try:
        import numpy as np

        version, model = _paddle_model(lang)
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
                (min(xs), min(ys), max(xs), max(ys), text, _score(float(confidence)))
            )
    return f"PaddleOCR {version} • PP-OCRv4 • {lang}", lines


def recognize(display_png: bytes, image_id: str, metadata: dict) -> dict:
    backend = os.getenv("OCR_ENGINE", "").strip().lower() or "tesseract"
    if backend not in ("paddle", "tesseract"):
        raise RuntimeError("Unsupported OCR_ENGINE. Configure tesseract or paddle.")
    with Image.open(io.BytesIO(display_png)) as full:
        W, H = full.size
        x, y, r, b = _area(full.size, metadata.get("crop"))
        img = full.crop((x, y, r, b))
        img.thumbnail((3000, 3000), Image.Resampling.LANCZOS)
        codes = decode(img, image_id, (x / W, y / H, (r - x) / W, (b - y) / H))
        luminance = img.convert("L")
        lo, hi = luminance.getextrema()
        transforms = ["limit_long_edge_3000"]
        if 0 < hi - lo < 128:
            img = ImageOps.autocontrast(luminance).convert("RGB")
            transforms.append("autocontrast")
        engine, rows = (_tesseract if backend == "tesseract" else _paddle)(img)
        sx, sy = (r - x) / img.width, (b - y) / img.height
        lines = []
        for left, top, right, bottom, text, score in rows:
            if right <= left or bottom <= top:
                continue
            box = [
                (x + left * sx) / W,
                (y + top * sy) / H,
                (right - left) * sx / W,
                (bottom - top) * sy / H,
            ]
            lines.append(
                {
                    "id": uuid4().hex,
                    "image_id": image_id,
                    "text": text,
                    "box": box,
                    "confidence": score,
                }
            )
        return {
            "engine": engine,
            "lines": lines,
            "codes": codes,
            "transforms": transforms,
            "image_id": image_id,
            "ocr_size": list(img.size),
        }
