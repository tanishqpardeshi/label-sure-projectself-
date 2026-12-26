"""Private report rendering. Data and image bytes come only from the saved analysis."""

from __future__ import annotations

import io
import os
import re
from collections.abc import Callable
from pathlib import Path
from threading import Lock

from PIL import Image
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont, shapeStr
from reportlab.pdfgen.canvas import Canvas

from .engine import DISCLAIMER, WATERMARK

WIDTH, HEIGHT = A4
MARGIN = 39
BODY = WIDTH - 2 * MARGIN
NAVY = "#102844"
SLATE = "#415970"
TEAL = "#00695E"
HAIRLINE = "#D8E2E9"
COLORS = {
    "Pass": TEAL,
    "Fail": "#A72729",
    "Warning": "#874900",
    "Unverified": "#5A5089",
}
FONT = "LS-Noto"
BOLD = "LS-Bold"
HINDI = "LS-Devanagari"
_RENDER_LOCK = Lock()  # ReportLab shares mutable TTFont objects across documents.


def _fonts() -> None:
    if HINDI in pdfmetrics.getRegisteredFontNames():
        return
    directory = Path(
        os.getenv("NOTO_FONT_DIR", "").strip() or "/usr/share/fonts/truetype/noto"
    )
    for name, face in (
        (FONT, "Sans-Regular"),
        (BOLD, "Sans-Bold"),
        (HINDI, "SansDevanagari-Regular"),
    ):
        pdfmetrics.registerFont(TTFont(name, str(directory / f"Noto{face}.ttf")))


def _runs(value: str, font: str, size: float):
    """Shape Indic runs separately even on lines beginning with Latin text."""
    for text in re.split(r"([\u0900-\u097F\u200c\u200d]+)", value):
        if not text:
            continue
        if "\u0900" <= text[0] <= "\u097f":
            name = HINDI
            text = shapeStr(text, name, size, force=True)
        else:
            name = font
        if hasattr(text, "__shapeData__"):
            width = sum(p.x_advance for p in text.__shapeData__) * size / 1000
        else:
            width = pdfmetrics.stringWidth(text, name, size)
        yield name, text, width


def _measure(text: str, font: str, size: float) -> float:
    return sum(w for _, _, w in _runs(text, font, size))


def _lines(value: object, width: float, font: str, size: float):
    """Word wrap with a binary split for long unbroken label strings."""
    line = ""
    for word in str(value).split():
        nxt = f"{line} {word}".lstrip()
        if _measure(nxt, font, size) <= width:
            line = nxt
            continue
        if line:
            yield line
        while _measure(word, font, size) > width:
            lo, hi = 1, len(word)
            while lo + 1 < hi:
                pivot = (lo + hi) // 2
                if _measure(word[:pivot], font, size) <= width:
                    lo = pivot
                else:
                    hi = pivot
            yield word[:lo]
            word = word[lo:]
        line = word
    if line:
        yield line


def _draw(
    c: Canvas,
    x: float,
    y: float,
    text: str,
    size: float = 10,
    color: str = NAVY,
    font: str = FONT,
) -> None:
    c.setFillColor(HexColor(color))
    for name, part, length in _runs(text, font, size):
        c.setFont(name, size)
        c.drawString(x, y, part)
        x += length


def _line(c: Canvas, y: float) -> None:
    c.setStrokeColor(HexColor(HAIRLINE))
    c.setLineWidth(0.65)
    c.line(MARGIN, y, WIDTH - MARGIN, y)


def _value(field: dict) -> str:
    value = field.get("value")
    if not value:
        return "Unavailable"
    if field.get("unit") == "INR":
        return f"₹{value}"
    return f"{value} {field.get('unit', '')}".strip()


def _score(value: float | None) -> str:
    return "Unavailable" if value is None else str(value)


class _Report:
    def __init__(self, snapshot: dict, buffer: io.BytesIO):
        self.s = snapshot
        self.c = Canvas(buffer, pagesize=A4, pageCompression=1, invariant=True)
        self.c.setCreator("LabelSure")
        self.c.setTitle("LabelSure | Screening report " + snapshot["id"])
        self.page_no = 0
        self.regions = {r["id"]: r for r in self.s["regions"]}
        self.references = {}
        self.panels = {p["id"]: p for p in self.s["images"]}
        self.ref_labels = {}
        for check in snapshot["checks"]:
            for rid in check["region_ids"]:
                if rid in self.regions:
                    self.references.setdefault(rid, f"E{len(self.references) + 1:02d}")
                    self.ref_labels.setdefault(rid, []).append(check["id"])
        self._page()

    def _page(self) -> None:
        if self.page_no:
            self.c.showPage()
        self.page_no += 1
        c = self.c
        top = HEIGHT - 39
        c.setFillColor(HexColor(TEAL))
        c.roundRect(MARGIN, top - 5, 20, 20, 5, fill=1, stroke=0)
        c.setStrokeColor(HexColor("#FFFFFF"))
        c.setLineWidth(1.8)
        c.line(MARGIN + 5, top + 5, MARGIN + 9, top + 1)
        c.line(MARGIN + 9, top + 1, MARGIN + 15, top + 9)
        _draw(c, MARGIN + 27, top, "LabelSure", 14, NAVY, BOLD)
        _draw(c, MARGIN + 108, top + 1, "SCREENING REPORT", 8, SLATE, BOLD)
        watermark = self.s.get("watermark", WATERMARK)
        _draw(
            c,
            WIDTH - MARGIN - _measure(watermark, BOLD, 9),
            top + 1,
            watermark,
            9,
            "#884703",
            BOLD,
        )
        _line(c, top - 17)
        self.y = top - 36
        _line(c, 80)
        for i, line in enumerate(_lines(DISCLAIMER, BODY, FONT, 8.5)):
            _draw(c, MARGIN, 63 - i * 12, line, 8.5, SLATE)
        label = f"{self.s['id']}    /    {self.s['mode'].upper()} v{self.s['version']}"
        _draw(c, MARGIN, 28, label, 8, SLATE, BOLD)
        _draw(c, WIDTH - MARGIN - 45, 28, f"Page {self.page_no}", 8, SLATE, BOLD)

    def room(self, height: float) -> None:
        if self.y - height < 86:
            self._page()

    def text(
        self,
        value: str,
        size: float = 9.5,
        color: str = NAVY,
        font: str = FONT,
        indent: float = 0,
        after: float = 3,
        width: float | None = None,
    ) -> None:
        height = size * 1.44
        for line in _lines(value, width or BODY - indent, font, size):
            self.room(height)
            _draw(self.c, MARGIN + indent, self.y - size, line, size, color, font)
            self.y -= height
        self.y -= after

    def label(self, name: str, value: str, color: str = NAVY) -> None:
        self.room(15)
        _draw(self.c, MARGIN, self.y - 9, name, 8.5, SLATE, BOLD)
        self.text(value or "Unavailable", 9, color, indent=88, after=1.5)

    def heading(self, text: str, space: int = 72) -> None:
        self.room(space)
        self.y -= 8
        self.text(text, 13, NAVY, BOLD, after=6)

    def summary(self) -> None:
        s = self.s
        context = s["context"]
        self.text(f"ANALYSIS    /    {s['id']}", 8.5, TEAL, BOLD)
        self.text(s.get("name") or "Untitled analysis", 19, NAVY, BOLD, after=4)
        self.text(
            f"Created {s['created_at']}    ·    Completed {s['completed_at']}",
            8.5,
            SLATE,
            after=10,
        )
        self.room(100)
        self.c.setFillColor(HexColor("#F1F6F7"))
        self.c.roundRect(MARGIN, self.y - 64, BODY, 64, 6, fill=1, stroke=0)
        outcome = s["outcome"]
        _draw(self.c, MARGIN + 13, self.y - 19, "OVERALL RESULT", 8, SLATE, BOLD)
        _draw(
            self.c,
            MARGIN + 13,
            self.y - 44,
            outcome,
            13,
            COLORS.get(outcome, NAVY),
            BOLD,
        )
        for i, (status, color) in enumerate(COLORS.items()):
            x = MARGIN + 185 + i * 81
            _draw(self.c, x, self.y - 19, status, 9, color, BOLD)
            _draw(self.c, x, self.y - 45, str(s["counts"][status]), 17, NAVY, BOLD)
        self.y -= 73
        unresolved = s["counts"]["Unverified"]
        checked = len(s["checks"]) - unresolved
        review = "Needs review" if s["needs_review"] else "No open uncertainty"
        self.text(
            f"{review}    ·    {checked} checked    ·    {unresolved} unresolved    ·    "
            f"{len(s['exclusions'])} excluded",
            9.5,
            SLATE,
            BOLD,
            after=8,
        )
        keys = ("category", "origin", "jurisdiction", "date", "region", "exception")
        context_text = "    ·    ".join(
            f"{key.capitalize()} {context[key]}" for key in keys if context.get(key)
        )
        self.label("Product context", context_text)
        self.label(
            "Scope",
            f"Selected declarations only    ·    Demo rule set v{s['version']}    ·    "
            f"Default confidence threshold {s['pack']['threshold']}",
        )
        self.label("Recognition", ", ".join(s["engines"]) or "Unavailable")
        for notice in s.get("notices", []):
            self.label("Notice", notice, "#884703")
        if s.get("parent_id"):
            self.label("Linked analysis", s["parent_id"])
        if s.get("revision"):
            r = s["revision"]
            before = ", ".join(_value(f) for f in r["before"]) or "Unavailable"
            self.label(
                "Review change",
                f"{r['field_key']} from {before} to {_value(r['after'])}. "
                f"Accepted by {r['actor']}. {r['reason']}",
            )

    def findings(self) -> None:
        if self.s["checks"]:
            self.heading("Check details", 156)
        for check in self.s["checks"]:
            self.room(169)
            _line(self.c, self.y)
            self.y -= 7
            status = check["outcome"]
            _draw(self.c, MARGIN, self.y - 11, status, 10, COLORS[status], BOLD)
            self.text(check["title"], 11, NAVY, BOLD, indent=88)
            self.label(
                "Rule / version",
                f"{check['id']}    ·    v{check.get('version', self.s['version'])}    ·    Demo pack only (draft simulation excluded)",
            )
            self.label(
                "Source",
                f"{check['source']}   /   {check['clause']}    ·    {check['severity'].capitalize()}",
            )
            self.label("Applicability", check["applicability"])
            self.label("Condition", check["condition"])
            self.label(
                "Confidence",
                f"{_score(check['confidence'])}    ·    Minimum {check['threshold']}",
            )
            for field in check["inputs"]:
                refs = ", ".join(
                    self.references[r]
                    for r in field["region_ids"]
                    if r in self.references
                )
                text = (
                    f"{field['label']}    ·    {_value(field)}    ·    "
                    f"{'Reviewer' if field['source'] == 'reviewer' else 'OCR'}    ·    "
                    f"Confidence {_score(field.get('confidence'))}"
                )
                if field.get("raw"):
                    text += f"    ·    “{field['raw']}”"
                self.label(
                    refs if len(refs) <= 14 else "Evidence",
                    text if len(refs) <= 14 else f"{refs}    ·    {text}",
                )
            if not check["inputs"]:
                self.label("Evidence", "No readable linked input.")
            self.label("Rationale", check["reason"])
            self.label("Human review", "Required" if status != "Pass" else "Optional (demo check)")
            self.label("Next step", check["correction"], TEAL)
            self.y -= 7
        if self.s["exclusions"]:
            self.heading("Excluded checks (non-applicable / exempt)")
            for entry in self.s["exclusions"]:
                self.label(entry["id"], f"{entry['title']}    ·    {entry['reason']}")

    def evidence(self, get_image) -> None:
        """Crop the exact oriented evidence panel once per image, bounded in output size."""
        if not self.references:
            return
        self.heading("Evidence from the supplied panels", 130)
        for image_id, panel in self.panels.items():
            ids = [
                r for r in self.references if self.regions[r]["image_id"] == image_id
            ]
            if not ids:
                continue
            with Image.open(io.BytesIO(get_image(image_id))) as image:
                w, h = image.size
                for rid in ids:
                    region = self.regions[rid]
                    x, y, dx, dy = region["box"]
                    left = max(0, int(x * w) - 5)
                    top = max(0, int(y * h) - 5)
                    right = min(w, int((x + dx) * w) + 6)
                    bottom = min(h, int((y + dy) * h) + 6)
                    if left >= right or top >= bottom:
                        raise ValueError("The saved evidence crop is invalid.")
                    crop = image.crop((left, top, right, bottom))
                    crop.thumbnail((1300, 240))
                    scale = min((BODY - 88) / crop.width, 64 / crop.height, 1.0)
                    width, height = crop.width * scale, crop.height * scale
                    self.room(height + 50)
                    _line(self.c, self.y)
                    self.y -= 7
                    detail = (
                        f"{panel['panel'].capitalize()} panel    ·    {', '.join(self.ref_labels[rid])}"
                        f"    ·    OCR confidence {_score(region.get('confidence'))}"
                    )
                    self.label(self.references[rid], detail)
                    self.c.drawImage(
                        ImageReader(crop),
                        MARGIN + 88,
                        self.y - height - 2,
                        width,
                        height,
                    )
                    self.y -= height + 7
                    self.text(region.get("text", ""), 9, SLATE, indent=88, after=12)

    def observations(self) -> None:
        used = {f["key"] for check in self.s["checks"] for f in check["inputs"]}
        fields = [f for f in self.s["fields"] if f["key"] not in used]
        if fields:
            self.heading("Other observed declarations")
            self.text(
                "These readings fall outside the evaluated checks.", 9, SLATE, after=7
            )
            for field in fields:
                self.room(38)
                self.text(field["label"], 9.5, NAVY, BOLD, after=1)
                self.text(
                    f"{_value(field)}    ·    Confidence {_score(field.get('confidence'))}"
                    f"    ·    {field.get('issue') or ''}".rstrip(" ·"),
                    9,
                    SLATE,
                    after=6,
                )
        if self.s.get("codes"):
            self.heading("Code comparison")
            self.text(
                "A readable code alone does not establish product identity.", 9, SLATE
            )
            for code in self.s["codes"]:
                self.label(
                    "Identity",
                    f"{code['format']}    ·    {code['identity']}    ·    {code['details']}",
                )


def render(snapshot: dict, get_image: Callable[[str], bytes]) -> bytes:
    """No live lookups, network fetches, HTML interpretation or client-specified paths."""
    if snapshot["mode"] != "demo":
        raise ValueError("No reviewed screening pack is available.")
    with _RENDER_LOCK:
        _fonts()
        stream = io.BytesIO()
        document = _Report(snapshot, stream)
        document.summary()
        document.findings()
        document.evidence(get_image)
        document.observations()
        if snapshot.get("india"):
            context = snapshot["context"]
            document.heading("India reference checklist")
            document.label(
                "Guidance only",
                f"{context['perspective']} / {context['package']} / {context['guidance_version']}. Unreviewed references. No legal determination.",
            )
            for rule in snapshot["india"]:
                document.label(
                    rule["title"],
                    f"{rule['status']} · {rule['framework']} {rule['clause']} · {rule['action']}",
                )
            for note in context["reference_notes"]:
                document.label(note["rule"], note["citation"] + " · " + note["text"])
        document.c.save()
        return stream.getvalue()
