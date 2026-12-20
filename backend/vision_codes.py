"""Read codes as data. Only the local, synthetic GS1 fixture can be matched."""

import re
from datetime import UTC, datetime
from decimal import Decimal

import zxingcpp

_CATALOGUE = {
    "09506000134352": {
        "product_name": "Potato Chips",
        "net_quantity": "150",
        "unit": "g",
    }
}


def valid_gtin(code: str) -> bool:
    return bool(re.fullmatch(r"[0-9]{8}|[0-9]{12,14}", code)) and (
        sum(
            int(char) * (1 if i % 2 == 0 else 3)
            for i, char in enumerate(reversed(code))
        )
        % 10
        == 0
    )


def _identify(text: str, fmt: str):
    # Recognize a conservative GS1 Digital Link subset. No URL resolution.
    if re.fullmatch(r"[0-9]{8}|[0-9]{12,14}", text) or fmt in (
        "EAN-13",
        "EAN-8",
        "UPC-A",
    ):
        return text, valid_gtin(text)
    match = re.fullmatch(r"https://id\.gs1\.org/01/([0-9]{14})(?:[/?].*)?", text)
    if match:
        return match[1], valid_gtin(match[1])
    return None, False if text.startswith("https://id.gs1.org/01/") else None


def decode(img, image_id: str, transform: tuple) -> list[dict]:
    x, y, w, h = transform
    codes = []
    for barcode in zxingcpp.read_barcodes(img):
        corners = barcode.position
        pts = [
            corners.top_left,
            corners.top_right,
            corners.bottom_left,
            corners.bottom_right,
        ]
        xs = [min(max(p.x, 0), img.width) for p in pts]
        ys = [min(max(p.y, 0), img.height) for p in pts]
        box = [
            x + w * min(xs) / img.width,
            y + h * min(ys) / img.height,
            w * (max(xs) - min(xs)) / img.width,
            h * (max(ys) - min(ys)) / img.height,
        ]
        text, fmt = barcode.text, str(barcode.format)
        gtin, valid = _identify(text, fmt)
        codes.append(
            {
                "image_id": image_id,
                "box": box,
                "format": fmt,
                "code": text,
                "gtin": gtin,
                "valid": valid,
            }
        )
    return codes


def compare(results: list[dict], fields: list[dict]) -> list[dict]:
    comparisons = []
    for result in results:
        for raw in result.get("codes", []):
            code, valid = _identify(raw["code"], raw["format"])
            item = _CATALOGUE.get(code.zfill(14)) if code and valid else None
            record = {
                **raw,
                "identity": "Unverified",
                "valid": valid,
                "source": None,
                "retrieved_at": None,
                "details": "Readable code. No matching local catalogue entry. Identity is unverified.",
            }
            if valid is False:
                record["details"] = (
                    "Invalid GTIN format or check digit. Recapture and confirm with supplier."
                )
            if item:
                found = []
                mismatches = []
                evidence = []
                for key in ("product_name", "net_quantity"):
                    data = [f for f in fields if f["key"] == key]
                    if (
                        len(data) != 1
                        or data[0]["issue"]
                        or (data[0]["confidence"] or 0) < 0.85
                    ):
                        continue
                    field = data[0]
                    value = field["value"]
                    if key == "net_quantity":
                        factor = {"mg": "0.001", "g": "1", "kg": "1000"}.get(
                            field["unit"]
                        )
                        if factor is None or not re.fullmatch(
                            r"[0-9]+(?:\.[0-9]+)?", value
                        ):
                            continue
                        same = Decimal(value) * Decimal(factor) == Decimal(item[key])
                        comparison = (
                            f"{item[key]} {item['unit']} vs {value} {field['unit']}"
                        )
                    else:
                        same = item[key].casefold() == value.casefold()
                        comparison = f"{item[key]} vs {value}"
                    found.append(f"{key.replace('_', ' ')} ({comparison})")
                    evidence.extend(field["region_ids"])
                    if not same:
                        mismatches.append(key)
                if mismatches:
                    record["identity"] = "Discrepancy"
                elif len(found) == 2:
                    record["identity"] = "Matched in demo catalogue"
                note = (
                    ", ".join(found)
                    if found
                    else "insufficient reliable printed declarations"
                )
                record.update(
                    source="Local synthetic catalogue v1",
                    catalogue=item,
                    region_ids=evidence,
                    retrieved_at=datetime.now(UTC).isoformat(),
                    details=f"Demo catalogue vs print — {note}. Product identity remains unverified.",
                )
            comparisons.append(record)
    return comparisons
