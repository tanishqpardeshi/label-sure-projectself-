"""Inactive candidate regulatory rules (R-01..R-13) and R-04 USP validation fixtures.

IMPORTANT:
None of the rules in CANDIDATE_RULES are legally approved or executed by
backend.engine.evaluate(). They exist solely as structured data definitions,
validation scaffolding, and test fixtures pending qualified domain sign-off
recorded in docs/LEGAL_REVIEW.csv.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Literal

CheckStatus = Literal["PASS", "FAIL", "WARNING", "UNVERIFIED"]

# Unit conversion factors to base SI units for deterministic USP math only.
_UNIT_BASE: dict[str, tuple[str, Decimal]] = {
    "g": ("g", Decimal("1")),
    "kg": ("g", Decimal("1000")),
    "mg": ("g", Decimal("0.001")),
    "ml": ("mL", Decimal("1")),
    "l": ("mL", Decimal("1000")),
    "cl": ("mL", Decimal("10")),
    "count": ("count", Decimal("1")),
}


@dataclass(frozen=True)
class CandidateRule:
    rule_id: str
    title: str
    scope: str
    required_fields: tuple[str, ...]
    severity: Literal["blocking", "advisory"]
    category_scope: tuple[str, ...]
    jurisdiction: str
    approval_status: Literal["Pending"]
    active: bool
    clause_ref: str
    correction_template: str


# All entries remain strictly inactive until qualified legal review is completed.
CANDIDATE_RULES: tuple[CandidateRule, ...] = (
    CandidateRule("R-01", "Generic product name", "P0", ("product_name",), "blocking", ("*",), "IN", "Pending", False, "LMPC PC-05 / FSSAI FS-01", "Confirm a recognisable generic commodity name appears on the pack."),
    CandidateRule("R-02", "Net quantity", "P0", ("net_quantity",), "blocking", ("*",), "IN", "Pending", False, "LMPC PC-06 / LM-01", "Check declared net quantity, standard unit, and placement."),
    CandidateRule("R-03", "Maximum retail price (MRP)", "P0", ("mrp",), "blocking", ("*",), "IN", "Pending", False, "LMPC PC-08", "Verify MRP value, currency, and tax-inclusive wording."),
    CandidateRule("R-04", "Unit sale price (USP)", "P0 (after review)", ("mrp", "net_quantity", "unit_price"), "advisory", ("*",), "IN", "Pending", False, "LMPC PC-12", "Verify printed unit sale price against MRP divided by net quantity."),
    CandidateRule("R-05", "Manufacture / packing / import date", "P0", ("manufacture_date",), "blocking", ("*",), "IN", "Pending", False, "LMPC PC-07 / FSSAI FS-09", "Verify full date declaration and format clarity."),
    CandidateRule("R-06", "Best-before / use-by date", "P0 candidate", ("use_by",), "advisory", ("Food",), "IN", "Pending", False, "FSSAI FS-09", "Check shelf-life or use-by wording for food packages."),
    CandidateRule("R-07", "Batch / lot identifier", "P0 candidate", ("batch",), "advisory", ("*",), "IN", "Pending", False, "FSSAI FS-08", "Verify batch or lot code legibility where applicable."),
    CandidateRule("R-08", "Responsible entity (mfr / packer / importer)", "P0", ("manufacturer",), "blocking", ("*",), "IN", "Pending", False, "LMPC PC-02 / PC-03", "Provide full name and address of manufacturer, packer, or importer."),
    CandidateRule("R-09", "Consumer care contact", "P0 candidate", ("consumer_contact",), "advisory", ("*",), "IN", "Pending", False, "LMPC PC-10", "Verify reachable phone, email, or address for consumer care."),
    CandidateRule("R-10", "Country of origin", "P0 candidate", ("origin",), "blocking", ("*",), "IN", "Pending", False, "LMPC PC-04 / FSSAI FS-10", "Confirm country of origin declaration for imported packages."),
    CandidateRule("R-11", "Placement, units, and font height", "P1 / limited P0", ("net_quantity", "mrp"), "advisory", ("*",), "IN", "Pending", False, "LMPC PC-13", "Measure font height physically; pixels alone cannot establish millimetres."),
    CandidateRule("R-12", "FSSAI licence and ingredients", "P1 / demo candidate", ("fssai", "ingredients"), "blocking", ("Food",), "IN", "Pending", False, "FSSAI FS-02 / FS-06", "Verify FSSAI licence number and ordered ingredient list."),
    CandidateRule("R-13", "Actual quantity / MPE", "P1", ("net_quantity",), "blocking", ("*",), "IN", "Pending", False, "LMPC / LM-03", "Use a calibrated weighing device and approved sampling tolerance."),
)


def _to_decimal(raw: object) -> Decimal | None:
    if raw is None or isinstance(raw, bool):
        return None
    try:
        val = Decimal(str(raw).strip().replace(",", ""))
    except (InvalidOperation, ValueError):
        return None
    return val if val.is_finite() else None


def _base_quantity(value: object, unit: object) -> tuple[str, Decimal] | None:
    qty = _to_decimal(value)
    if qty is None or qty <= 0 or not isinstance(unit, str):
        return None
    spec = _UNIT_BASE.get(unit.strip().lower())
    if not spec:
        return None
    base_unit, factor = spec
    return base_unit, qty * factor


def evaluate_usp_candidate(
    mrp_value: object,
    mrp_unit: object,
    net_qty_value: object,
    net_qty_unit: object,
    printed_usp_value: object,
    printed_usp_unit: object,
    confidence: float | None,
    min_confidence: float = 0.85,
    tolerance: Decimal = Decimal("0.01"),
) -> dict:
    """Deterministic INACTIVE candidate check for R-04 Unit Sale Price.

    Never treats missing, ambiguous, low-confidence, or mismatched-unit inputs
    as a confirmed violation — returns UNVERIFIED instead.
    """
    if confidence is None or confidence < min_confidence:
        return {
            "rule_id": "R-04",
            "active": False,
            "status": "UNVERIFIED",
            "reason": "OCR confidence is missing or below the review threshold.",
        }
    mrp = _to_decimal(mrp_value)
    if mrp is None or mrp <= 0 or str(mrp_unit or "").strip().upper() != "INR":
        return {
            "rule_id": "R-04",
            "active": False,
            "status": "UNVERIFIED",
            "reason": "MRP value or INR currency is unavailable for USP calculation.",
        }
    qty = _base_quantity(net_qty_value, net_qty_unit)
    if qty is None:
        return {
            "rule_id": "R-04",
            "active": False,
            "status": "UNVERIFIED",
            "reason": "Net quantity or standard unit is unavailable for USP calculation.",
        }
    printed = _to_decimal(printed_usp_value)
    if printed is None or printed <= 0 or not isinstance(printed_usp_unit, str):
        return {
            "rule_id": "R-04",
            "active": False,
            "status": "UNVERIFIED",
            "reason": "Printed unit sale price could not be parsed cleanly.",
        }
    unit_parts = printed_usp_unit.strip().split("/")
    if len(unit_parts) != 2 or unit_parts[0].strip().upper() != "INR":
        return {
            "rule_id": "R-04",
            "active": False,
            "status": "UNVERIFIED",
            "reason": "Printed USP unit must be INR/<unit> (e.g., INR/g).",
        }
    denom = _UNIT_BASE.get(unit_parts[1].strip().lower())
    if not denom or denom[0] != qty[0]:
        return {
            "rule_id": "R-04",
            "active": False,
            "status": "UNVERIFIED",
            "reason": "Printed USP unit dimension does not match net quantity unit.",
        }

    expected = (mrp / (qty[1] / denom[1])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    printed_rounded = printed.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    diff = abs(expected - printed_rounded)

    if diff <= tolerance:
        return {
            "rule_id": "R-04",
            "active": False,
            "status": "PASS",
            "expected": str(expected),
            "printed": str(printed_rounded),
            "unit": f"INR/{unit_parts[1].strip()}",
            "reason": "Candidate check only: printed USP matches calculated MRP/net quantity within rounding tolerance.",
        }
    return {
        "rule_id": "R-04",
        "active": False,
        "status": "WARNING",
        "expected": str(expected),
        "printed": str(printed_rounded),
        "unit": f"INR/{unit_parts[1].strip()}",
        "reason": "Candidate check only (inactive pending legal approval): printed USP differs from calculated value; review manually.",
    }
