# Structured Field Extraction & Edge Cases (Phase 4)

Implemented in [`backend/vision_fields.py`](../backend/vision_fields.py). Extraction only
reads visible declarations and never establishes legal applicability or compliance.

## Supported Declaration Fields

| Group | Keys | Notes |
|---|---|---|
| Product Identity | `product_name`, `brand`, `generic_name`, `product_category`, `variant` | New keys strictly gated on explicit labels (e.g., `Brand:`, `Variant:`) so bare title lines are never guessed |
| Quantity | `net_quantity` | Supports `g`, `kg`, `mg`, `mL`, `L`, `cL`, `m`, `cm`, `mm`, `count`, Devanagari digits/units, multipack `N x M unit` (`details.multipack`) |
| Pricing | `mrp`, `unit_price` | Supports `₹`, `Rs.`, `INR`, `रु.`, `details.tax_inclusive`, Indian & international comma grouping (`1,23,456.00`) |
| Dates | `manufacture_date`, `packing_date`, `import_date`, `best_before`, `use_by`, `shelf_life` | ISO `YYYY-MM-DD`, unambiguous `DD/MM/YYYY`, `DD Mon YYYY`, relative shelf-life clauses |
| Traceability | `batch`, `product_id`, `barcode_text` | Barcode pixel decoding remains in `backend/vision_codes.py` (`zxing-cpp`) |
| Business Details | `manufacturer`, `manufacturer_address`, `packer`, `packer_address`, `importer`, `importer_address`, `origin` | Multi-line address continuation preserved |
| Customer Care | `consumer_contact`, `postal_code` | Parses `details.email`, `details.phone`, `details.pin_code` without duplicating unlabelled keys |
| Food Information | `fssai`, `ingredients`, `allergens`, `nutrition_serving_size`, `nutrition_info` | Checks 14-digit FSSAI syntax in `details.valid_format`; does **not** verify government licence validity |

## Conservative Confusion Handling (No Blind Rewrites)

| Failure / Ambiguity Case | Behavior |
|---|---|
| `250 6`, `250 ६`, `500 m1`, `1 k9` | Real pixel crop re-OCR (`tesseract_crop_psm7_eng` or Paddle crop) attempted first. If still unparsed, returns `value=""` with `details.suspected_unit_confusion` and issue `"Possible unit character confusion..."`. Never blindly replaces `6`/`६` with `g`. |
| `MRP: Rs. 4O.OO` (`O`/`0`, `I`/`1`) | Returns `value=""`, `details.suspected_char_confusion=true`, issue prompting manual verification. |
| `MRP: Rs. 100,00` (decimal comma) | Returns `value=""`, `details.suspected_decimal_comma=true` while preserving valid Indian grouping (`₹1,23,456.00`). |
| `MRP: Rs. 60.00 Offer Rs. 50.00` | Returns `value=""`, `details.multiple_prices=["60.00","50.00"]`, issue `"Multiple prices found..."`. |
| `Net wt: 200 g + 50 g extra` | Returns `value=""`, `unit="g"`, `details.promo_extra="50 g"`, issue prompting confirmation (Bug fix verified: `extract()` guards `unit and value` so no `TypeError` occurs). |
| `Net Quantity: 12० g` (mixed scripts) | Translates numeral for display candidate, sets `details.mixed_numeral_scripts=true`, attaches warning issue so it cannot pass silently. |
| `Mfd: 03/05/2026` (ambiguous DMY/MDY) | Returns `value=""`, `details.ambiguous_format="DMY_vs_MDY"`, issue prompting confirmation. |
| `Mfd: 05/2026` (month/year only) | Returns `value=""`, `details.precision="month_year"`, issue prompting confirmation. |
| Conflicting readings across panels / engines | Preserved as separate candidates / `recovery.conflict=true`; flagged for human review. |

## Known Remaining Label Regex Edge Case

- `"Product: Imported Pasta"` triggers the `import_date` marker on `"Imported"` inside the product name value (`p4_decimal_comma.png` in the Phase 4 synthetic benchmark). Tracked in [KNOWN_OCR_LIMITATIONS.md](KNOWN_OCR_LIMITATIONS.md).
