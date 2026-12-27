"""Field-specific, conservative extraction. Never assign a screening outcome here.

Preserves original raw OCR text alongside normalized values, detects common OCR
confusion patterns (unit glyphs, O/0, I/1, decimal separators, multiple prices,
ambiguous dates, promotional/multipack quantities) without blind character
replacement, and gates new declaration fields on explicit printed labels so
unlabelled lines are never guessed.
"""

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
    "brand": r"brand(?:\s+name)?(?=\s*:)|ब्रांड(?=\s*:)",
    "generic_name": r"generic\s+name(?=\s*:)",
    "product_category": r"(?:product\s+)?category(?=\s*:)",
    "variant": r"(?:variant|flavour|flavor)(?=\s*:)",
    "product_id": r"(?:product|item|sku)\s*(?:id|code|no\.?)(?=\s*:)",
    "net_quantity": r"net\s*(?:wt|weight|qty|quantity|vol(?:ume)?|contents?)\.?|शुद्ध\s*(?:मात्रा|वजन|भार)",
    "mrp": r"m\.?\s*r\.?\s*p\.?|maximum retail price|अधिकतम खुदरा मूल्य|एम\.?आर\.?पी\.?",
    "unit_price": r"unit (?:sale )?price|price per unit|इकाई मूल्य",
    "manufacturer_address": r"manufacturer(?:'s)? address",
    "packer_address": r"packer(?:'s)? address",
    "importer_address": r"importer(?:'s)? address",
    "manufacturer": r"(?:manufactured|mfd\.?|mfg\.?) by|^manufacturer|manufacturer(?=\s*:)|निर्माता",
    "packer": r"packed by|^packer|packer(?=\s*:)",
    "importer": r"imported by|^importer|importer(?=\s*:)",
    "manufacture_date": r"(?:date of )?(?:manufacture[d]?|mfg\.?|mfd\.?)(?:\s+(?:date|on)|(?=\s*[:;/-]|\s+[0-9०-९]))|निर्माण तिथि",
    "packing_date": r"date of packing|packed(?:\s+on|(?=\s*[:;/-]|\s+[0-9०-९]))|pkd\.?|packing date",
    "import_date": r"date of import|imported(?:\s+on|(?=\s*[:;/-]|\s+[0-9०-९]))|import date",
    "best_before": r"best[ -]before|best by",
    "use_by": r"use[ -]by|expiry(?: date)?|expires(?: on)?|exp\.?|उपयोग की अंतिम तिथि",
    "batch": r"(?:batch(?:/lot)?|lot)(?: (?:number|no\.?|code))?|बैच नंबर",
    "origin": r"country of origin|made in|मूल देश",
    "consumer_contact": r"consumer (?:care|contact|help(?:line)?)|customer care|helpline|e-?mail|tel|phone",
    "postal_code": r"(?:pin(?:\s*code)?|postal\s*code)(?=\s*:)",
    "allergens": r"allergens?(?:\s+info(?:rmation)?)?(?=\s*:)|contains(?=\s*:)",
    "nutrition_serving_size": r"serving\s+size(?=\s*:)",
    "nutrition_info": r"nutrition(?:al)?\s*(?:facts|information)(?=\s*:)",
    "barcode_text": r"(?:barcode|ean|gtin)(?=\s*:)",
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
    "product_id": "Product ID",
    "nutrition_serving_size": "Serving size",
    "nutrition_info": "Nutrition information",
    "barcode_text": "Barcode text",
    "postal_code": "PIN code",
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
    "milliliters": "mL",
    "मिली": "mL",
    "cl": "cL",
    "mg": "mg",
    "mm": "mm",
    "cm": "cm",
    "m": "m",
    "count": "count",
    "nos": "count",
    "no": "count",
    "unit": "count",
    "units": "count",
    "pcs": "count",
    "pieces": "count",
}
_NUM = r"-?(?:[0-9]{1,3}(?:,[0-9]{2}){0,6},[0-9]{3}|[0-9]{1,3}(?:,[0-9]{3}){1,5}|[0-9]{1,18})(?:\.[0-9]{1,9})?"
_CURRENCY = r"(?:₹|rs\.?|inr|रु\.?)"
_DATES = {"manufacture_date", "packing_date", "import_date", "best_before", "use_by"}
_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
_DEV_DIGITS_RE = re.compile(r"[०-९]")
_LAT_DIGITS_RE = re.compile(r"[0-9]")
_PRICE = re.compile(
    rf"(?:{_CURRENCY})?\s*({_NUM})(?:\s*{_CURRENCY})?(?:\s*/-)?", re.IGNORECASE
)
_ALL_PRICES = re.compile(
    rf"(?<![0-9,])(?:{_CURRENCY}\s*)?({_NUM})(?:\s*{_CURRENCY})?(?![0-9,])",
    re.IGNORECASE,
)
_UNIT_PRICE = re.compile(
    rf"(?:{_CURRENCY})?\s*({_NUM})\s*(?:/|per)\s*(?:1\s*)?(\S+)", re.IGNORECASE
)
_MULTIPACK_RE = re.compile(
    rf"(?:pack\s+of\s+)?([0-9]+)\s*[x×*]\s*({_NUM})\s*([^\s+]+)",
    re.IGNORECASE,
)
_PROMO_QTY_RE = re.compile(
    rf"({_NUM})\s*([^\s+]+)\s*\+\s*([0-9]+(?:\.[0-9]+)?\s*(?:%|[a-zA-Z\u0900-\u097F.]+))\s*(?:extra|free|bonus)?",
    re.IGNORECASE,
)
_CONFUSED_UNITS = {"6", "६", "9", "m1", "ml1", "m|", "k9", "kg9", "1", "l1", "gm6"}
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?91[\s-]?)?[0-9][0-9\s-]{6,14}[0-9]")
_PIN_RE = re.compile(r"\b([1-9][0-9]{5})\b")
_INCL_TAX_RE = re.compile(
    r"\(?\s*(?:incl(?:usive)?\.?\s*(?:of\s+)?(?:all\s+)?taxes|सभी\s+करों?\s+सहित)\s*\)?",
    re.IGNORECASE,
)
_OFFER_PRICE_RE = re.compile(
    r"\b(?:offer|sale|discount(?:ed)?|special|now|save|you\s+pay)\b",
    re.IGNORECASE,
)


def _calendar(raw: str) -> str:
    ymd = re.fullmatch(r"([0-9]{4})([-/.])([0-9]{1,2})\2([0-9]{1,2})", raw)
    dmy = re.fullmatch(r"([0-9]{1,2})([-/.])([0-9]{1,2})\2([0-9]{4})", raw)
    if ymd:
        return date(int(ymd[1]), int(ymd[3]), int(ymd[4])).isoformat()
    if dmy:
        a, b = int(dmy[1]), int(dmy[3])
        if a == b or max(a, b) > 12:
            return date(int(dmy[4]), min(a, b), max(a, b)).isoformat()
        raise ValueError("ambiguous_day_month")
    if re.fullmatch(r"[0-9]{1,2}[- /][a-zA-Z]{3,9}[- /][0-9]{4}", raw):
        parts = re.split("[- /]", raw)
        pattern = "%d %b %Y" if len(parts[1]) == 3 else "%d %B %Y"
        return datetime.strptime(" ".join(parts), pattern).date().isoformat()
    raise ValueError("unrecognized_date")


def _has_mixed_digits(raw: str) -> bool:
    return bool(_DEV_DIGITS_RE.search(raw) and _LAT_DIGITS_RE.search(raw))


def _normalize(key: str, raw: str) -> tuple[str, str, str, str, dict]:
    literal = raw.translate(_DIGITS)
    details: dict = {}

    if _has_mixed_digits(raw) and key in ({"net_quantity", "mrp", "unit_price", "fssai"} | _DATES):
        details["mixed_numeral_scripts"] = True

    if key in _DATES:
        if key in ("best_before", "use_by") and re.match(
            r"[0-9]+\s*(?:days?|months?|weeks?|years?)\b", literal, re.IGNORECASE
        ):
            return "shelf_life", literal, "", "", details
        if re.fullmatch(r"(?:0?[1-9]|1[0-2])[- /][0-9]{4}", literal):
            details["precision"] = "month_year"
            return (
                key,
                "",
                "",
                "Only month and year were read; confirm the exact day if required.",
                details,
            )
        try:
            iso = _calendar(literal)
            if details.get("mixed_numeral_scripts"):
                return (
                    key,
                    iso,
                    "",
                    "Mixed numeral scripts detected; confirm the printed date.",
                    details,
                )
            return key, iso, "", "", details
        except ValueError as err:
            if str(err) == "ambiguous_day_month":
                details["ambiguous_format"] = "DMY_vs_MDY"
                return (
                    key,
                    "",
                    "",
                    "Ambiguous date format (DD/MM vs MM/DD). Confirm against the package.",
                    details,
                )
            return key, "", "", "Confirm the full calendar date and date convention.", details

    if key == "net_quantity":
        promo = _PROMO_QTY_RE.search(literal)
        if promo:
            base_num = promo[1].replace(",", "")
            base_unit = _UNITS.get(promo[2].casefold().rstrip("."), "")
            details["promo_extra"] = promo[3].strip()
            details["base_quantity"] = f"{base_num} {base_unit}".strip()
            return (
                key,
                "",
                base_unit,
                "Promotional extra quantity declared; confirm net quantity excluding/including free offer.",
                details,
            )
        multi = _MULTIPACK_RE.fullmatch(literal.strip())
        if multi:
            count = int(multi[1])
            each = Decimal(multi[2].replace(",", ""))
            unit = _UNITS.get(multi[3].casefold().rstrip("."))
            if unit and count > 0:
                total = each * count
                total_str = format(total.normalize(), "f")
                details["multipack"] = {
                    "count": count,
                    "each": str(each),
                    "unit": unit,
                    "total": total_str,
                }
                issue = (
                    "Mixed numeral scripts detected; confirm the printed digits."
                    if details.get("mixed_numeral_scripts")
                    else ""
                )
                return key, total_str, unit, issue, details
        match = re.fullmatch(rf"({_NUM})\s*(\S+)\.?", literal)
        if match:
            raw_unit = match[2].casefold().rstrip(".")
            unit = _UNITS.get(raw_unit)
            if unit:
                issue = (
                    "Mixed numeral scripts detected; confirm the printed digits."
                    if details.get("mixed_numeral_scripts")
                    else ""
                )
                return key, match[1].replace(",", ""), unit, issue, details
            if raw_unit in _CONFUSED_UNITS or match[2].rstrip(".") in _CONFUSED_UNITS:
                details["suspected_unit_confusion"] = match[2]
                return (
                    key,
                    "",
                    "",
                    "Possible unit character confusion (verify g/kg/mL/L against the pack).",
                    details,
                )
        return key, "", "", "Confirm the quantity digits and unit on the pack.", details

    if key in ("mrp", "unit_price"):
        tax_incl = bool(_INCL_TAX_RE.search(literal))
        if tax_incl:
            details["tax_inclusive"] = True
        value = _INCL_TAX_RE.sub("", literal).strip(" :")
        if key == "mrp":
            if _OFFER_PRICE_RE.search(value):
                details["multiple_prices_context"] = True
                price_tokens = [
                    m[1].replace(",", "")
                    for m in _ALL_PRICES.finditer(value)
                    if re.search(r"[0-9]", m[1])
                ]
                if price_tokens:
                    details["multiple_prices"] = price_tokens
                return (
                    key,
                    "",
                    "",
                    "Multiple or promotional price terms found on the same line; confirm the printed MRP.",
                    details,
                )
            # Strip known currency tokens BEFORE checking letter/digit confusions
            # so 'Rs. 50' never false-triggers on 'S' before '5'.
            amt_check = re.sub(_CURRENCY, " ", value, flags=re.IGNORECASE).strip()
            if re.search(
                r"[0-9][OoIl|SBsb][0-9.]|[OoIl|SBsb]\.[Oo0]{2}|[0-9]\.[OoIlSBsb]{2}|[SBsb][0-9]",
                amt_check,
            ):
                details["suspected_char_confusion"] = True
                return (
                    key,
                    "",
                    "",
                    "Check the printed price digits (possible letter/digit confusion such as O/0, I/1, S/5 or B/8).",
                    details,
                )
            # Detect multiple distinct price tokens on a single line (e.g., MRP vs Offer).
            price_tokens = [
                m[1].replace(",", "")
                for m in _ALL_PRICES.finditer(value)
                if re.search(r"[0-9]", m[1])
            ]
            if len(set(price_tokens)) > 1:
                details["multiple_prices"] = price_tokens
                return (
                    key,
                    "",
                    "",
                    "Multiple prices found on the same line; confirm the printed MRP.",
                    details,
                )
            # Detect European-style decimal comma (e.g., 100,00) without silently rewriting,
            # while allowing valid Indian/international digit grouping like 1,23,456.00.
            if re.search(r"(?:^|[^0-9,])[0-9]+,[0-9]{2}(?:\s*(?:/-|[A-Za-z₹रु]|$))", value) and not re.search(
                r"[0-9],[0-9]{2},[0-9]{3}", value
            ):
                details["suspected_decimal_comma"] = True
                return (
                    key,
                    "",
                    "",
                    "Check decimal separator on the printed price.",
                    details,
                )
        match = (_PRICE if key == "mrp" else _UNIT_PRICE).fullmatch(value)
        if match:
            amount = match[1].replace(",", "")
            if key == "mrp":
                issues = []
                if details.get("mixed_numeral_scripts"):
                    issues.append("Mixed numeral scripts detected; confirm the printed price.")
                if not re.search(_CURRENCY, literal, re.IGNORECASE):
                    # Bare 10+ digit number with no currency symbol is likely a phone/code, not MRP.
                    if len(re.sub(r"\D", "", amount)) >= 9 and "." not in amount:
                        return key, "", "", "Check the printed price, currency and unit.", details
                    issues.append("Confirm the currency against the printed MRP.")
                    return key, amount, "", " ".join(issues), details
                return key, amount, "INR", " ".join(issues), details
            unit = _UNITS.get(match[2].casefold().rstrip("."))
            if unit and re.search(_CURRENCY, literal, re.IGNORECASE):
                issue = (
                    "Mixed numeral scripts detected; confirm the printed unit price."
                    if details.get("mixed_numeral_scripts")
                    else ""
                )
                return key, amount, f"INR/{unit}", issue, details
        return key, "", "", "Check the printed price, currency and unit.", details

    if key == "fssai":
        digits_only = re.sub(r"[\s-]", "", literal)
        if re.fullmatch(r"[0-9]{14}", digits_only):
            details["valid_format"] = True
            return key, raw, "", "", details
        details["valid_format"] = False
        return (
            key,
            raw,
            "",
            "Confirm the 14-digit FSSAI licence number on the package.",
            details,
        )

    if key == "nutrition_serving_size" and re.fullmatch(r"[0-9]+(?:[.,][0-9]+)?\s+[0-9]+", literal.strip()):
        return key, raw, "", "Confirm the serving size and its printed unit.", details

    if key == "consumer_contact":
        email = _EMAIL_RE.search(literal)
        phone = _PHONE_RE.search(literal)
        pin = _PIN_RE.search(literal)
        if email:
            details["email"] = email.group(0)
        if phone:
            details["phone"] = phone.group(0).strip()
        if pin:
            details["pin_code"] = pin.group(1)

    if key == "postal_code":
        pin = _PIN_RE.fullmatch(literal.strip())
        if pin:
            return key, pin.group(1), "", "", details
        return key, "", "", "Confirm the 6-digit PIN code.", details

    if key == "batch" and not re.fullmatch(r"[\w./-]+", literal):
        return key, "", "", "Confirm the batch or lot identifier.", details

    return key, raw, "", "" if raw else "Capture a readable value.", details


def _candidate(key: str, value: str, region: dict) -> dict:
    key, normalized, unit, issue, details = _normalize(key, value)
    score = region.get("confidence")
    if score is not None and (
        type(score) not in (float, int)
        or not math.isfinite(score)
        or not 0 <= score <= 1
    ):
        raise ValueError("OCR confidence outside 0–1.")
    item = {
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
    if details:
        item["details"] = details
    return item


def _read(lines):
    entity = None
    pending_key = None
    pending_line = None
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
            if pending_key == "mrp" and _PRICE.fullmatch(_INCL_TAX_RE.sub("", raw.translate(_DIGITS)).strip(" :")):
                combined = {
                    **line,
                    "text": f"{pending_line['text']} {raw}".strip(),
                    "confidence": (
                        None
                        if None in (pending_line.get("confidence"), line.get("confidence"))
                        else min(pending_line["confidence"], line["confidence"])
                    ),
                }
                yield _candidate("mrp", raw, combined)
                pending_key = pending_line = None
                continue
            if pending_key == "product_name" and raw.strip() and not re.fullmatch(r"[\W\d_]+", raw.strip()):
                combined = {
                    **line,
                    "text": f"{pending_line['text']} {raw}".strip(),
                    "confidence": (
                        None
                        if None in (pending_line.get("confidence"), line.get("confidence"))
                        else min(pending_line["confidence"], line["confidence"])
                    ),
                }
                yield _candidate("product_name", raw.strip(), combined)
                pending_key = pending_line = None
                continue
            pending_key = pending_line = None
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
        pending_key = pending_line = None
        entity = None
        for idx, match in enumerate(marks):
            key = match.lastgroup
            end = marks[idx + 1].start() if idx + 1 < len(marks) else len(raw)
            raw_span = raw[match.end() : end].strip()
            value = raw_span.strip(" \t:|#;")
            if key in _DATES and re.search(r"[-/.][0-9०-९][:;|#]+$", raw_span):
                value = raw_span.lstrip(" \t:|#;")
            if idx + 1 < len(marks):
                value = value.removesuffix(",")
            if not value and idx == len(marks) - 1 and key in {"mrp", "product_name"}:
                pending_key = key
                pending_line = line
                continue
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


_LICENCE_LABEL = r"lic(?:en[cs]e)?\.?\s*(?:no\.?|number)?\s*[:#-]?\s*"
_LICENCE_NUMBER = r"(?P<number>[0-9](?:[ -]?[0-9]){13})"
_LICENCE_HEADER = r"(?P<header>fssai|fssat)\s*[:#-]?\s*"
_INLINE_LICENCE = re.compile(_LICENCE_HEADER + _LICENCE_LABEL + _LICENCE_NUMBER, re.I)
_SPLIT_LICENCE = re.compile(_LICENCE_LABEL + _LICENCE_NUMBER, re.I)


def _review_lines(lines):
    """Experimental review path. Never pair regions from different panels."""
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        text = line["text"].strip()
        header = re.fullmatch(_LICENCE_HEADER, text, re.I)
        match = _INLINE_LICENCE.fullmatch(text)
        if header and i < len(lines) and line.get("image_id") == lines[i].get("image_id"):
            match = _SPLIT_LICENCE.fullmatch(lines[i]["text"].strip())
        if not match:
            yield line
            continue
        parts = [line]
        if header:
            parts.append(lines[i])
            i += 1
        scores = [part.get("confidence") for part in parts]
        yield {
            **line,
            "text": "FSSAI: " + match["number"],
            "confidence": None if None in scores else min(scores),
            "_licence_regions": parts,
            "_ambiguous_header": (header or match)["header"].lower() != "fssai",
        }


def extract(results: list[dict], *, review_licences: bool = False) -> list[dict]:
    """Merge equivalent readings across panels and preserve distinct candidates."""
    grouped = {}
    for result in results:
        lines = result["lines"]
        if review_licences:
            lines = list(_review_lines(lines))
        evidence = {line["id"]: line for line in lines if "_licence_regions" in line}
        for item in _read(lines):
            region = evidence.get(item["region_ids"][0])
            if region and item["key"] == "fssai":
                parts = region["_licence_regions"]
                item["raw"] = "\n".join(part["text"] for part in parts)
                item["region_ids"] = [part["id"] for part in parts]
                if region["_ambiguous_header"] or len(parts) > 1:
                    item["issue"] = "Confirm the licence label and number against the original panel."
            key, value, unit = item["key"], item["value"], item["unit"]
            normalized = (
                Decimal(value) if unit and value else (value or item["raw"]).casefold()
            )
            if key == "net_quantity" and unit and value:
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
