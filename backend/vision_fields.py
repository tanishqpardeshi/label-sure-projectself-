"""Field-specific, conservative extraction. Never assign a screening outcome here."""

from __future__ import annotations

import math
import re
from collections import Counter
from datetime import date, datetime
from decimal import Decimal

# Match explicit declaration labels in reading order. More-specific labels precede
# generic ones so e.g. 'Manufactured by' cannot become a manufacturing date.
_LABELS = {
    "product_name": r"(?:product|common|commodity)\s+name|name of (?:the )?(?:product|commodity)|product(?=\s*:)|उत्पाद का नाम",
    "net_quantity": r"net\s*(?:wt|weight|qty|quantity|vol(?:ume)?|contents?)\.?|शुद्ध\s*(?:मात्रा|वजन|भार)",
    "mrp": r"m\.?\s*r\.?\s*p\.?|maximum retail price|अधिकतम खुदरा मूल्य|एम\.?आर\.?पी\.?",
    "unit_price": r"unit (?:sale )?price|price per unit|इकाई मूल्य",
    "manufacturer_address": r"manufacturer(?:'s)? address",
    "packer_address": r"packer(?:'s)? address",
    "importer_address": r"importer(?:'s)? address",
    "manufacturer": r"(?:manufactured|mfd\.?|mfg\.?) by|^manufacturer|manufacturer(?=\s*:)|निर्माता",
    "packer": r"packed by|^packer|packer(?=\s*:)",
    "importer": r"imported by|^importer|importer(?=\s*:)",
    "manufacture_date": r"(?:date of )?(?:manufacture[d]?|mfg\.?|mfd\.?)(?: (?:date|on))?|निर्माण तिथि",
    "packing_date": r"date of packing|packed(?: on)?|pkd\.?|packing date",
    "import_date": r"date of import|imported(?: on)?|import date",
    "best_before": r"best[ -]before|best by",
    "use_by": r"use[ -]by|expiry(?: date)?|expires(?: on)?|exp\.?|उपयोग की अंतिम तिथि",
    "batch": r"(?:batch(?:/lot)?|lot)(?: (?:number|no\.?|code))?|बैच नंबर",
    "origin": r"country of origin|made in|मूल देश",
    "consumer_contact": r"consumer (?:care|contact|help(?:line)?)|customer care|helpline|e-?mail|tel|phone",
    "ingredients": r"ingredients?|सामग्री",
    "fssai": r"fssai(?: lic(?:en[sc]e)?\.?)?(?: no\.?)?",
}
_MARK = re.compile(
    r"(?<!\w)(?:" + "|".join(f"(?P<{k}>{v})" for k, v in _LABELS.items()) + r")(?!\w)",
    re.IGNORECASE,
)
_TITLES = {
    "mrp": "MRP",
    "fssai": "FSSAI licence text",
    "origin": "Country of origin",
    "use_by": "Use by",
    "batch": "Batch or lot",
}
_UNITS = {
    "g": "g",
    "gm": "g",
    "gms": "g",
    "gram": "g",
    "grams": "g",
    "ग्राम": "g",
    "kg": "kg",
    "kgs": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "किग्रा": "kg",
    "कि.ग्रा": "kg",
    "किलोग्राम": "kg",
    "l": "L",
    "ltr": "L",
    "litre": "L",
    "litres": "L",
    "liter": "L",
    "लीटर": "L",
    "ml": "mL",
    "millilitres": "mL",
    "मिली": "mL",
    "cl": "cL",
    "mg": "mg",
    "mm": "mm",
    "cm": "cm",
    "m": "m",
    "count": "count",
    "nos": "count",
    "pcs": "count",
    "pieces": "count",
}
_NUM = r"-?(?:[0-9]{1,18}|[0-9]{1,3}(?:,[0-9]{2}){0,6},[0-9]{3}|[0-9]{1,3}(?:,[0-9]{3}){1,5})(?:\.[0-9]{1,9})?"
_CURRENCY = r"(?:₹|rs\.?|inr|रु\.?)"
_DATES = {"manufacture_date", "packing_date", "import_date", "best_before", "use_by"}
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_PRICE = re.compile(
    rf"(?:{_CURRENCY})?\s*({_NUM})(?:\s*{_CURRENCY})?(?:\s*/-)?", re.IGNORECASE
)
_UNIT_PRICE = re.compile(
    rf"(?:{_CURRENCY})?\s*({_NUM})\s*(?:/|per)\s*(?:1\s*)?(\S+)", re.IGNORECASE
)


def _calendar(raw):
    ymd = re.fullmatch(r"([0-9]{4})([-/.])([0-9]{1,2})\2([0-9]{1,2})", raw)
    dmy = re.fullmatch(r"([0-9]{1,2})([-/.])([0-9]{1,2})\2([0-9]{4})", raw)
    if ymd:
        return date(int(ymd[1]), int(ymd[3]), int(ymd[4])).isoformat()
    if dmy:
        a, b = int(dmy[1]), int(dmy[3])
        if a == b or max(a, b) > 12:
            return date(int(dmy[4]), min(a, b), max(a, b)).isoformat()
    if re.fullmatch(r"[0-9]{1,2}[- /][a-zA-Z]{3,9}[- /][0-9]{4}", raw):
        parts = re.split("[- /]", raw)
        pattern = "%d %b %Y" if len(parts[1]) == 3 else "%d %B %Y"
        return datetime.strptime(" ".join(parts), pattern).date().isoformat()
    raise ValueError


def _normalize(key, raw):
    literal = raw.translate(_DIGITS)
    if key in _DATES:
        if key in ("best_before", "use_by") and re.match(
            r"[0-9]+\s*(?:days?|months?|weeks?|years?)\b", literal, re.IGNORECASE
        ):
            return "shelf_life", literal, "", ""
        try:
            return key, _calendar(literal), "", ""
        except ValueError:
            return key, "", "", "Confirm the full calendar date and date convention."
    if key == "net_quantity":
        match = re.fullmatch(rf"({_NUM})\s*(\S+)\.?", literal)
        unit = _UNITS.get(match[2].casefold().rstrip(".")) if match else None
        if match and unit:
            return key, match[1].replace(",", ""), unit, ""
        return key, "", "", "Confirm the quantity digits and unit on the pack."
    if key in ("mrp", "unit_price"):
        value = re.sub(
            r"\(?\s*(?:incl(?:usive)?\.?\s*(?:of )?(?:all )?taxes)\s*\)?",
            "",
            literal,
            flags=re.IGNORECASE,
        ).strip(" :")
        match = (_PRICE if key == "mrp" else _UNIT_PRICE).fullmatch(value)
        if match:
            amount = match[1].replace(",", "")
            if key == "mrp":
                # The demo checks INR amounts only. Preserve the number even
                # when a currency cannot be independently read.
                if not re.search(_CURRENCY, literal, re.IGNORECASE):
                    return (
                        key,
                        amount,
                        "",
                        "Confirm the currency against the printed MRP.",
                    )
                return key, amount, "INR", ""
            unit = _UNITS.get(match[2].casefold().rstrip("."))
            if unit and re.search(_CURRENCY, literal, re.IGNORECASE):
                return key, amount, f"INR/{unit}", ""
        return key, "", "", "Check the printed price, currency and unit."
    if key == "batch" and not re.fullmatch(r"[\w./-]+", literal):
        return key, "", "", "Confirm the batch or lot identifier."
    return key, raw, "", "" if raw else "Capture a readable value."


def _candidate(key, value, region):
    key, normalized, unit, issue = _normalize(key, value)
    score = region.get("confidence")
    if score is not None and (
        type(score) not in (float, int)
        or not math.isfinite(score)
        or not 0 <= score <= 1
    ):
        raise ValueError("OCR confidence outside 0–1.")
    return {
        "key": key,
        "label": _TITLES.get(key, key.replace("_", " ").capitalize()),
        "raw": region["text"],
        "value": normalized,
        "unit": unit,
        "confidence": score,
        "region_ids": [region["id"]],
        "source": "ocr",
        "issue": issue,
    }


def _read(lines):
    entity = None
    for line in lines:
        raw = line["text"]
        # A relative shelf-life clause refers to manufacturing or packing
        # without declaring a second date.
        marks = [
            m
            for m in _MARK.finditer(raw)
            if not (
                m.lastgroup in _DATES
                and re.search(
                    r"(?:days?|weeks?|months?|years?) from (?:the )?$",
                    raw[: m.start()],
                    re.IGNORECASE,
                )
            )
        ]
        if not marks:
            if entity and re.search(
                r"(?:^address\b|\b(?:road|street|lane|avenue|plot|sector|district|pin|city|nagar)\b|\b[0-9]{6}\b)",
                raw,
                re.IGNORECASE,
            ):
                yield _candidate(
                    entity + "_address",
                    re.sub(r"^address\s*:?\s*", "", raw, flags=re.IGNORECASE),
                    line,
                )
            entity = None
            continue
        entity = None
        for idx, match in enumerate(marks):
            key = match.lastgroup
            end = marks[idx + 1].start() if idx + 1 < len(marks) else len(raw)
            value = raw[match.end() : end].strip(" \t:|#;")
            if idx + 1 < len(marks):
                value = value.removesuffix(",")
            if key in {"manufacturer", "packer", "importer"}:
                pieces = re.split(
                    r"(?:\s+address\s*:?\s*|,\s*(?=\d|plot\b|sector\b))",
                    value,
                    maxsplit=1,
                    flags=re.IGNORECASE,
                )
                value = pieces[0].strip(", ")
                if len(pieces) > 1:
                    yield _candidate(key + "_address", pieces[1], line)
                else:
                    entity = key
            yield _candidate(key, value, line)


def extract(results: list[dict]) -> list[dict]:
    """Merge equivalent readings across panels and preserve distinct candidates."""
    grouped = {}
    for result in results:
        for item in _read(result["lines"]):
            key, value, unit = item["key"], item["value"], item["unit"]
            normalized = (
                Decimal(value) if unit and value else (value or item["raw"]).casefold()
            )
            if key == "net_quantity" and unit:
                dimension, factor = {
                    "g": ("mass", "1"),
                    "kg": ("mass", "1000"),
                    "mg": ("mass", "0.001"),
                    "L": ("volume", "1000"),
                    "mL": ("volume", "1"),
                    "cL": ("volume", "10"),
                    "m": ("length", "1000"),
                    "cm": ("length", "10"),
                    "mm": ("length", "1"),
                    "count": ("count", "1"),
                }[unit]
                normalized, unit = normalized * Decimal(factor), dimension
            identity = (key, normalized, unit, item["issue"])
            if identity in grouped:
                old = grouped[identity]
                old["region_ids"] = list(
                    dict.fromkeys(old["region_ids"] + item["region_ids"])
                )
                scores = (old["confidence"], item["confidence"])
                old["confidence"] = None if None in scores else min(scores)
            else:
                grouped[identity] = item
    counts = Counter(item["key"] for item in grouped.values())
    for item in grouped.values():
        if counts[item["key"]] > 1:
            issue = "Conflicting readings. Compare panels and confirm they belong to one product."
            item["issue"] = (issue + " " + item["issue"]).strip()
    return list(grouped.values())
