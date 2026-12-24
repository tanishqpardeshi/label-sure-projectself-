"""Conditional image quality assessment and preprocessing for OCR.

Uses Pillow in the slim runtime and opportunistically uses OpenCV if installed
for optional 4-corner perspective correction. Never mutates original images and
always returns exact coordinate mapping metadata back to the source crop frame.
"""

from __future__ import annotations

import math

from PIL import Image, ImageFilter, ImageOps, ImageStat


def _percentile(hist: list[int], total: int, q: float) -> int:
    if total <= 0:
        return 0
    target = total * q
    seen = 0
    for idx, count in enumerate(hist):
        seen += count
        if seen >= target:
            return idx
    return 255


def _laplacian_variance(gray: Image.Image) -> float:
    sample = gray.copy()
    sample.thumbnail((900, 900), Image.Resampling.BILINEAR)
    if sample.width < 6 or sample.height < 6:
        return 0.0
    lap = sample.filter(
        ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128)
    )
    # PIL Kernel leaves the 1px outer border unfiltered; crop it out so blank images score 0.
    interior = lap.crop((1, 1, lap.width - 1, lap.height - 1))
    return float(ImageStat.Stat(interior).var[0])


def _glare_patch_ratio(gray: Image.Image) -> float:
    """Detect localized specular blowouts on non-white packaging without flagging clean cards."""
    thumb = gray.copy()
    thumb.thumbnail((320, 320), Image.Resampling.BILINEAR)
    w, h = thumb.size
    if w < 32 or h < 32:
        return 0.0
    cols, rows = 8, 8
    cw, ch = max(1, w // cols), max(1, h // rows)
    stats = []
    for r in range(rows):
        row = []
        for c in range(cols):
            tile = thumb.crop((c * cw, r * ch, min(w, (c + 1) * cw), min(h, (r + 1) * ch)))
            st = ImageStat.Stat(tile)
            hist = tile.histogram()
            clipped = sum(hist[252:]) / max(1, tile.width * tile.height)
            row.append((st.mean[0], st.stddev[0], clipped))
        stats.append(row)
    # Clean white synthetic cards have background pixels <= 245-250 across most corners,
    # whereas specular glare produces saturated >=252 flat interior hotspots inside a darker frame.
    dark_or_mid = sum(1 for row in stats for mean, _, _ in row if mean < 200)
    if dark_or_mid < (rows * cols) * 0.25:
        return 0.0
    glare_tiles = 0
    for r in range(1, rows - 1):
        for c in range(1, cols - 1):
            mean, std, clipped = stats[r][c]
            if mean < 248 or std > 8 or clipped < 0.70:
                continue
            neighbors = [
                stats[nr][nc]
                for nr in range(r - 1, r + 2)
                for nc in range(c - 1, c + 2)
                if (nr, nc) != (r, c)
            ]
            # Specular hotspot transitions into lower-brightness printed/background tiles.
            if any(nm < 195 and ns > 12 for nm, ns, _ in neighbors):
                glare_tiles += 1
    ratio = glare_tiles / ((rows - 2) * (cols - 2))
    return round(ratio, 4) if ratio >= 0.05 else 0.0


def _edge_clip_count(gray: Image.Image) -> int:
    """Flag borders where dark/light ink strokes alternate across the edge (not solid frames)."""
    thumb = gray.copy()
    thumb.thumbnail((480, 480), Image.Resampling.BILINEAR)
    w, h = thumb.size
    if w < 24 or h < 24:
        return 0
    strips = [
        ("h", thumb.crop((0, 0, w, 3))),
        ("h", thumb.crop((0, h - 3, w, h))),
        ("v", thumb.crop((0, 0, 3, h))),
        ("v", thumb.crop((w - 3, 0, w, h))),
    ]
    clipped = 0
    for orient, strip in strips:
        st = ImageStat.Stat(strip)
        if st.stddev[0] < 38 or st.mean[0] > 235:
            continue
        # Sample 1D centerline along the strip and count strong ink transitions.
        if orient == "h":
            line = [strip.getpixel((x, 1)) for x in range(0, strip.width, 2)]
        else:
            line = [strip.getpixel((1, y)) for y in range(0, strip.height, 2)]
        transitions = sum(1 for a, b in zip(line, line[1:], strict=False) if abs(a - b) > 55)
        if transitions >= 6:
            clipped += 1
    return clipped


def estimate_skew_angle(gray: Image.Image, max_angle: float = 10.0) -> float:
    """Estimate small document tilt in degrees via horizontal projection variance."""
    small = gray.copy()
    small.thumbnail((420, 420), Image.Resampling.BILINEAR)
    # Binarize dark ink vs bright background around the 25th–50th percentile midpoint.
    hist = small.histogram()
    total = small.width * small.height
    p10 = _percentile(hist, total, 0.10)
    p90 = _percentile(hist, total, 0.90)
    if p90 - p10 < 55:
        return 0.0
    threshold = int(p10 + (p90 - p10) * 0.55)
    bw = small.point(lambda p: 255 if p < threshold else 0)
    bw_data = bw.get_flattened_data() if hasattr(bw, "get_flattened_data") else bw.getdata()
    if sum(bw_data) < 255 * 20:
        return 0.0

    def score(angle: float) -> float:
        rot = bw.rotate(angle, resample=Image.Resampling.NEAREST, expand=False, fillcolor=0)
        px = rot.load()
        rw, rh = rot.size
        # Sample every 2nd pixel horizontally for speed.
        counts = []
        for y in range(0, rh, 2):
            s = 0
            for x in range(0, rw, 2):
                if px[x, y]:
                    s += 1
            counts.append(s)
        mean = sum(counts) / len(counts)
        return sum((c - mean) ** 2 for c in counts) / len(counts)

    base = score(0.0)
    best_angle, best_score = 0.0, base
    for step in (-10, -8, -6, -4, -2, 2, 4, 6, 8, 10):
        if abs(step) > max_angle:
            continue
        sc = score(float(step))
        if sc > best_score:
            best_score, best_angle = sc, float(step)
    if best_angle == 0.0 or best_score < base * 1.12:
        return 0.0
    # Fine refinement around best coarse angle.
    lo, hi = max(-max_angle, best_angle - 1.5), min(max_angle, best_angle + 1.5)
    for half in (-1.0, -0.5, 0.5, 1.0):
        cand = best_angle + half
        if lo <= cand <= hi:
            sc = score(cand)
            if sc > best_score:
                best_score, best_angle = sc, cand
    return round(best_angle, 2)


def assess_quality(img: Image.Image) -> dict:
    """Inspect sharpness, exposure, contrast, glare, resolution, clipping, and tilt."""
    w, h = img.size
    gray = img.convert("L")
    stat = ImageStat.Stat(gray)
    hist = gray.histogram()
    total = w * h
    mean = float(stat.mean[0])
    std = float(stat.stddev[0])
    p5 = _percentile(hist, total, 0.05)
    p95 = _percentile(hist, total, 0.95)
    dynamic_range = p95 - p5
    lo, hi = gray.getextrema()
    sharpness = _laplacian_variance(gray)
    glare_ratio = _glare_patch_ratio(gray)
    edge_clips = _edge_clip_count(gray)
    dark_ink_ratio = sum(hist[:90]) / max(1, total)
    is_blank = std < 2.5 and dark_ink_ratio < 0.002

    issues: list[str] = []
    feedback: list[str] = []
    score = 1.0

    if is_blank:
        issues.append("blank_or_uniform")
        feedback.append("No visible label text detected. Capture the printed label clearly.")
        score = 0.0
    else:
        if min(w, h) < 240 or max(w, h) < 420:
            issues.append("low_resolution")
            feedback.append("Move closer to the label so small text is readable.")
            score -= 0.25
        if sharpness < 35:
            issues.append("blurry")
            feedback.append("Image is blurry. Hold steady and tap to focus on the text.")
            score -= 0.35
        elif sharpness < 110:
            issues.append("slightly_soft")
            feedback.append("Text looks slightly soft. Move closer or steady the camera if fields are unclear.")
            score -= 0.12
        if mean < 68 or p95 < 115:
            issues.append("low_light")
            feedback.append("Retake the image in better lighting.")
            score -= 0.25
        if dynamic_range < 95:
            issues.append("low_contrast")
            feedback.append("Increase lighting contrast so ink stands out from the pack.")
            score -= 0.2
        if glare_ratio > 0.0:
            issues.append("glare")
            feedback.append("Reduce reflected light or tilt the package slightly away from the lamp.")
            score -= 0.25
        if edge_clips >= 2:
            issues.append("partial_label")
            feedback.append("Part of the label may be cut off. Step back slightly to capture all edges.")
            score -= 0.15

    quality_score = round(max(0.0, min(1.0, score)), 3)
    severe = {"blank_or_uniform", "blurry", "low_resolution"}
    suitable = not any(tag in severe for tag in issues)

    return {
        "width": w,
        "height": h,
        "sharpness": round(sharpness, 2),
        "brightness_mean": round(mean, 2),
        "brightness_std": round(std, 2),
        "dynamic_range": int(dynamic_range),
        "extrema": [int(lo), int(hi)],
        "glare_ratio": glare_ratio,
        "edge_clips": edge_clips,
        "is_blank": is_blank,
        "issues": issues,
        "feedback": feedback,
        "quality_score": quality_score,
        "suitable": suitable,
    }


def _try_perspective_correction(img: Image.Image) -> tuple[Image.Image, bool]:
    """Optional OpenCV 4-point label rectification; no-op if cv2/numpy absent or no quad."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return img, False

    arr = np.asarray(img)
    h, w = arr.shape[:2]
    if min(w, h) < 200:
        return img, False
    scale = min(1.0, 900.0 / max(w, h))
    small = cv2.resize(arr, (int(w * scale), int(h * scale)))
    gray = cv2.cvtColor(small, cv2.COLOR_RGB2GRAY)
    edges = cv2.Canny(cv2.GaussianBlur(gray, (5, 5), 0), 60, 180)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return img, False
    area_img = small.shape[0] * small.shape[1]
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if not (0.25 * area_img <= area <= 0.90 * area_img):
            continue
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
        if len(approx) != 4:
            continue
        pts = approx.reshape(4, 2).astype("float32") / scale
        s = pts.sum(axis=1)
        diff = np.diff(pts, axis=1)
        tl, br = pts[np.argmin(s)], pts[np.argmax(s)]
        tr, bl = pts[np.argmin(diff)], pts[np.argmax(diff)]
        # Skip if already nearly axis-aligned.
        if (
            abs(tl[1] - tr[1]) < 0.03 * h
            and abs(bl[1] - br[1]) < 0.03 * h
            and abs(tl[0] - bl[0]) < 0.03 * w
            and abs(tr[0] - br[0]) < 0.03 * w
        ):
            return img, False
        max_w = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
        max_h = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
        if max_w < 100 or max_h < 100:
            return img, False
        src = np.array([tl, tr, br, bl], dtype="float32")
        dst = np.array(
            [[0, 0], [max_w - 1, 0], [max_w - 1, max_h - 1], [0, max_h - 1]],
            dtype="float32",
        )
        mat = cv2.getPerspectiveTransform(src, dst)
        warped = cv2.warpPerspective(arr, mat, (max_w, max_h))
        return Image.fromarray(warped), True
    return img, False


def _apply_gamma(img: Image.Image, gamma: float) -> Image.Image:
    lut = [min(255, int(round((i / 255.0) ** gamma * 255.0))) for i in range(256)]
    if img.mode == "L":
        return img.point(lut)
    return img.point(lut * len(img.getbands()))


def adaptive_binarize(img: Image.Image) -> Image.Image:
    """Fallback local-threshold view for uneven lighting or glare retry passes."""
    try:
        import cv2
        import numpy as np

        gray = np.asarray(img.convert("L"))
        bw = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15
        )
        return Image.fromarray(bw).convert("RGB")
    except ImportError:
        gray = img.convert("L")
        bg = gray.filter(ImageFilter.GaussianBlur(radius=16))
        g_bytes = gray.tobytes()
        b_bytes = bg.tobytes()
        out = bytes(255 if g + 12 >= b else 0 for g, b in zip(g_bytes, b_bytes, strict=True))
        return Image.frombytes("L", gray.size, out).convert("RGB")


def map_box_from_deskew(
    box_px: tuple[float, float, float, float],
    src_size: tuple[int, int],
    rot_size: tuple[int, int],
    angle_deg: float,
) -> tuple[float, float, float, float]:
    """Map a bounding box from a deskewed (PIL expand=True CCW) image back to src_size."""
    if not angle_deg:
        return box_px
    left, top, right, bottom = box_px
    sw, sh = src_size
    rw, rh = rot_size
    # Inverse rotation of PIL rotate(+angle_deg, expand=True) maps rotated coords
    # back to source coords using angle_deg rotated clockwise in image coords.
    rad = math.radians(angle_deg)
    cos_a, sin_a = math.cos(rad), math.sin(rad)
    scx, scy = sw / 2.0, sh / 2.0
    rcx, rcy = rw / 2.0, rh / 2.0
    xs, ys = [], []
    for x, y in ((left, top), (right, top), (right, bottom), (left, bottom)):
        dx, dy = x - rcx, y - rcy
        sx = dx * cos_a - dy * sin_a + scx
        sy = dx * sin_a + dy * cos_a + scy
        xs.append(max(0.0, min(float(sw), sx)))
        ys.append(max(0.0, min(float(sh), sy)))
    return (min(xs), min(ys), max(xs), max(ys))


def preprocess_for_ocr(
    img: Image.Image,
    quality: dict | None = None,
    *,
    allow_deskew: bool = True,
    allow_perspective: bool = False,
) -> tuple[Image.Image, dict]:
    """Apply minimal conditional enhancements based on measured image quality."""
    quality = quality or assess_quality(img)
    out = img.copy()
    transforms: list[str] = []
    if max(out.size) > 3000:
        out.thumbnail((3000, 3000), Image.Resampling.LANCZOS)
    transforms.append("limit_long_edge_3000")

    base_size = out.size
    scale_x = 1.0
    scale_y = 1.0

    # Small crops benefit from gentle upscaling before line detection.
    if not quality["is_blank"] and max(out.size) < 700 and min(out.size) < 400:
        target = (out.width * 2, out.height * 2)
        out = out.resize(target, Image.Resampling.LANCZOS)
        scale_x = out.width / base_size[0]
        scale_y = out.height / base_size[1]
        transforms.append("upscale_2x")

    pre_geom_size = out.size
    perspective_applied = False
    if allow_perspective and not quality["is_blank"]:
        out, perspective_applied = _try_perspective_correction(out)
        if perspective_applied:
            transforms.append("perspective_correction")

    deskew_angle = 0.0
    rot_size = out.size
    if (
        allow_deskew
        and not perspective_applied
        and not quality["is_blank"]
        and min(out.size) >= 120
    ):
        skew = estimate_skew_angle(out.convert("L"))
        if abs(skew) >= 2.0:
            fill = (255, 255, 255)
            out = out.rotate(
                skew, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=fill
            )
            deskew_angle = skew
            rot_size = out.size
            transforms.append(f"deskew_{skew:+.2f}deg")

    issues = set(quality["issues"])
    lo, hi = quality["extrema"]

    if "low_light" in issues:
        # Lift dark shadows gently without blowing out highlights.
        out = _apply_gamma(out, 0.65)
        transforms.append("gamma_lift")

    if "low_contrast" in issues or (0 < hi - lo < 128):
        out = ImageOps.autocontrast(out.convert("L"), cutoff=1).convert("RGB")
        transforms.append("autocontrast")

    if "blurry" in issues or "slightly_soft" in issues:
        out = out.filter(ImageFilter.UnsharpMask(radius=1.2, percent=110, threshold=3))
        transforms.append("unsharp_mask")

    if "glare" in issues and quality["sharpness"] < 350:
        # Gentle median filter reduces harsh specular sparkle on noisy captures;
        # never apply it to crisp glyphs where thin descenders like 'g' get erased.
        out = out.filter(ImageFilter.MedianFilter(size=3))
        transforms.append("median_denoise")

    return out, {
        "transforms": transforms,
        "quality": quality,
        "base_size": list(base_size),
        "pre_deskew_size": list(pre_geom_size),
        "ocr_size": list(out.size),
        "scale": [scale_x, scale_y],
        "deskew_angle": deskew_angle,
        "rot_size": list(rot_size),
        "perspective_applied": perspective_applied,
    }


def preprocess_line_crop(
    img: Image.Image,
    box_px: tuple[int, int, int, int],
    *,
    pad: int = 12,
    target_height: int = 96,
    max_scale: float = 4.0,
) -> Image.Image:
    """Crop one text line cleanly with quiet white margin and upscale for single-line OCR."""
    w, h = img.size
    x0 = max(0, int(math.floor(box_px[0])) - pad)
    y0 = max(0, int(math.floor(box_px[1])) - pad)
    x1 = min(w, int(math.ceil(box_px[2])) + pad)
    y1 = min(h, int(math.ceil(box_px[3])) + pad)
    crop = img.crop((x0, y0, max(x0 + 1, x1), max(y0 + 1, y1))).convert("RGB")
    scale = min(max_scale, max(1.0, target_height / max(1, crop.height)))
    if scale > 1.05:
        crop = crop.resize(
            (max(1, int(round(crop.width * scale))), max(1, int(round(crop.height * scale)))),
            Image.Resampling.LANCZOS,
        )
    # Add uniform quiet border so Tesseract PSM 7 / Paddle rec keep edge glyphs intact.
    bordered = ImageOps.expand(crop, border=16, fill="white")
    gray = bordered.convert("L")
    lo, hi = gray.getextrema()
    if 0 < hi - lo < 160:
        bordered = ImageOps.autocontrast(gray, cutoff=0.5).convert("RGB")
    return bordered
