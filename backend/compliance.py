"""Deterministic Phase 5 regulatory compliance engine, applicability selector,
R-01..R-13 draft rules, and isolated regulatory sandbox simulator.

SAFEGUARDS:
- Never executes arbitrary config as code (controlled operators only).
- Keeps OCR confidence, evidence sufficiency, applicability, rule outcome,
  approval status, and human review status strictly separate.
- Draft / unapproved rules NEVER run inside backend.engine.evaluate() and NEVER
  emit an official 'Compliant' determination or confirmed 'Fail' in normal reports.
- Physical font height (R-11) and actual weight/MPE (R-13) ALWAYS stay Unverified
  unless valid calibrated scale/device measurements are supplied.
"""

from __future__ import annotations

import csv
import re
from copy import deepcopy
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal

from .engine import UNITS
from .engine_candidates import evaluate_usp_candidate

SANDBOX_BANNER = (
    "DRAFT REGULATORY SIMULATION — NOT AN OFFICIAL COMPLIANCE DETERMINATION"
)
SOURCE_STATUSES = ("SOURCE_PENDING", "SOURCE_IDENTIFIED", "SOURCE_VERIFIED")
IMPL_STATUSES = ("IMPLEMENTED_DRAFT", "TESTED_DRAFT")
APPROVAL_STATUSES = (
    "PENDING_HUMAN_REVIEW",
    "APPROVED",
    "ACTIVE",
    "SUPERSEDED",
    "REJECTED",
)
APPLICABILITY_STATES = (
    "APPLICABLE",
    "NOT_APPLICABLE",
    "EXEMPT",
    "CONTEXT_REQUIRED",
    "SOURCE_PENDING",
)
OUTCOMES = ("Pass", "Fail", "Warning", "Unverified")

CONTROLLED_OPERATORS = (
    "product_identity",
    "net_quantity",
    "mrp_declaration",
    "usp_decimal_check",
    "date_declaration",
    "shelf_life_order",
    "batch_identifier",
    "responsible_entity",
    "consumer_care",
    "country_of_origin",
    "physical_placement",
    "food_specific_fssai",
    "hardware_mpe",
    "presence",
    "numeric_gt",
    "pattern_match",
)

LegalFramework = Literal["LMPC", "LM_ACT", "FSSAI", "CP_ECOM", "BIS", "STATE"]

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?91[\s-]?)?[0-9][0-9\s-]{6,14}[0-9]")
_PIN_RE = re.compile(r"\b[1-9][0-9]{5}\b")
_FSSAI_RE = re.compile(r"^[0-9]{14}$")
_INCL_TAX_RE = re.compile(
    r"(?:incl(?:usive)?\.?\s*(?:of\s+)?(?:all\s+)?taxes|सभी\s+करों?\s+सहित)",
    re.IGNORECASE,
)


def _iso(val: object) -> date | None:
    if not isinstance(val, str) or not val.strip():
        return None
    s = val.strip()
    try:
        parsed = date.fromisoformat(s)
        return parsed if parsed.isoformat() == s else None
    except ValueError:
        return None


def _dec(val: object) -> Decimal | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        d = Decimal(str(val).strip().replace(",", ""))
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError):
        return None


def _base_qty_kg_or_l(val: object, unit: object) -> tuple[str, Decimal] | None:
    d = _dec(val)
    if d is None or d <= 0 or not isinstance(unit, str):
        return None
    u = unit.strip().lower()
    if u == "kg":
        return ("mass_kg", d)
    if u == "g":
        return ("mass_kg", d / Decimal("1000"))
    if u == "mg":
        return ("mass_kg", d / Decimal("1000000"))
    if u == "l":
        return ("vol_l", d)
    if u == "ml":
        return ("vol_l", d / Decimal("1000"))
    if u == "cl":
        return ("vol_l", d / Decimal("100"))
    return None


def load_legal_review_csv(path: Path | None = None) -> list[dict]:
    """Load the 45-entry regulatory review register from docs/LEGAL_REVIEW.csv."""
    csv_path = path or Path(__file__).resolve().parents[1] / "docs" / "LEGAL_REVIEW.csv"
    with csv_path.open(encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


# Complete technical definitions for all 13 rule families (R-01..R-13).
# ALL remain draft / PENDING_HUMAN_REVIEW / active=False until qualified human approval.
DRAFT_REGULATORY_RULES: tuple[dict, ...] = (
    {
        "rule_id": "R-01",
        "version": 1,
        "title": "Product identity & generic commodity name",
        "description": "Checks for a generic or common commodity name separate from a standalone brand mark.",
        "legal_framework": "LMPC",
        "regulatory_reference": "Rule 6(1)(b), LMPC Rules 2011 / Reg 5(1), FSSAI L&D 2020",
        "source_code": "PC-05",
        "source_url": "https://consumeraffairs.gov.in/pages/legal-metrology-act",
        "gazette_ref": "G.S.R. 202(E) dated 7 Mar 2011",
        "amendment_ref": "G.S.R. 629(E) (2017)",
        "effective_from": "2011-04-01",
        "effective_to": "",
        "operator": "product_identity",
        "required_inputs": ["product_name"],
        "optional_inputs": ["generic_name", "brand"],
        "severity": "blocking",
        "confidence_threshold": 0.85,
        "applicability": {
            "category": "*",
            "origin": "*",
            "package_types": ["Retail"],
            "prepackaged": True,
            "jurisdiction": "IN",
        },
        "exemptions": ["Industrial/institutional packs", "Bulk packs > 25 kg or > 25 L"],
        "rationale_template": "Generic or common commodity name is missing, ambiguous, or brand-only.",
        "correction_template": "Declare the recognisable generic/common commodity name clearly on the principal display panel.",
        "source_status": "SOURCE_VERIFIED",
        "implementation_status": "TESTED_DRAFT",
        "approval_status": "PENDING_HUMAN_REVIEW",
        "review_status": "PENDING_HUMAN_REVIEW",
        "active": False,
        "interpretation_limitations": "OCR cannot confirm whether a trademarked phrase functions as a generic commodity name without domain review.",
    },
    {
        "rule_id": "R-02",
        "version": 1,
        "title": "Net quantity & standard units",
        "description": "Validates positive numeric declared quantity, standard SI unit, and multipack totals.",
        "legal_framework": "LMPC",
        "regulatory_reference": "Rule 6(1)(c) & Rule 13, LMPC Rules 2011; LM Act 2009 s.4–8, 11",
        "source_code": "PC-06",
        "source_url": "https://consumeraffairs.gov.in/pages/legal-metrology-act",
        "gazette_ref": "G.S.R. 202(E) dated 7 Mar 2011",
        "amendment_ref": "G.S.R. 629(E) (2017)",
        "effective_from": "2011-04-01",
        "effective_to": "",
        "operator": "net_quantity",
        "required_inputs": ["net_quantity"],
        "optional_inputs": [],
        "severity": "blocking",
        "confidence_threshold": 0.85,
        "applicability": {
            "category": "*",
            "origin": "*",
            "package_types": ["Retail", "Wholesale"],
            "prepackaged": True,
            "jurisdiction": "IN",
        },
        "exemptions": ["Exemptions under LMPC Rules 3 and 26"],
        "rationale_template": "Net quantity is zero, negative, missing, or uses an unrecognised unit.",
        "correction_template": "Declare a positive net quantity in a standard metric unit (g, kg, mL, L, cm, m, count).",
        "source_status": "SOURCE_VERIFIED",
        "implementation_status": "TESTED_DRAFT",
        "approval_status": "PENDING_HUMAN_REVIEW",
        "review_status": "PENDING_HUMAN_REVIEW",
        "active": False,
        "interpretation_limitations": "Promotional extra clauses and non-standard pack size notices require human legal verification.",
    },
    {
        "rule_id": "R-03",
        "version": 1,
        "title": "Maximum Retail Price (MRP)",
        "description": "Validates positive MRP in INR, tax-inclusive wording where captured, and flags multiple/promotional prices.",
        "legal_framework": "LMPC",
        "regulatory_reference": "Rule 6(1)(e) & Rule 18, LMPC Rules 2011",
        "source_code": "PC-08",
        "source_url": "https://consumeraffairs.gov.in/pages/legal-metrology-act",
        "gazette_ref": "G.S.R. 202(E) dated 7 Mar 2011",
        "amendment_ref": "G.S.R. 779(E) (2021) / G.S.R. 226(E) (2022)",
        "effective_from": "2011-04-01",
        "effective_to": "",
        "operator": "mrp_declaration",
        "required_inputs": ["mrp"],
        "optional_inputs": [],
        "severity": "blocking",
        "confidence_threshold": 0.85,
        "applicability": {
            "category": "*",
            "origin": "*",
            "package_types": ["Retail"],
            "prepackaged": True,
            "jurisdiction": "IN",
        },
        "exemptions": ["Industrial/institutional packs", "Bulk packs > 25 kg or > 25 L"],
        "rationale_template": "MRP is zero/negative, missing INR currency, missing tax-inclusive wording, or shows multiple prices.",
        "correction_template": "Print a single positive MRP in Indian currency (₹/INR/Rs.) with 'inclusive of all taxes' wording.",
        "source_status": "SOURCE_VERIFIED",
        "implementation_status": "TESTED_DRAFT",
        "approval_status": "PENDING_HUMAN_REVIEW",
        "review_status": "PENDING_HUMAN_REVIEW",
        "active": False,
        "interpretation_limitations": "Tax-revision stickers and e-commerce price breakups require separate transitional review.",
    },
    {
        "rule_id": "R-04",
        "version": 1,
        "title": "Unit Sale Price (USP)",
        "description": "Decimal arithmetic check comparing printed unit sale price against MRP / net quantity using ROUND_HALF_UP.",
        "legal_framework": "LMPC",
        "regulatory_reference": "Rule 6(11), LMPC Rules 2011 (inserted via G.S.R. 779(E))",
        "source_code": "PC-12",
        "source_url": "https://consumeraffairs.gov.in/public/upload/files/230946_1732871433.pdf",
        "gazette_ref": "G.S.R. 779(E) dated 2 Nov 2021",
        "amendment_ref": "Deferred via G.S.R. 226(E) dated 28 Mar 2022 (w.e.f. 1 Oct 2022)",
        "effective_from": "2022-10-01",
        "effective_to": "",
        "operator": "usp_decimal_check",
        "required_inputs": ["mrp", "net_quantity", "unit_price"],
        "optional_inputs": [],
        "severity": "advisory",
        "confidence_threshold": 0.85,
        "applicability": {
            "category": "*",
            "origin": "*",
            "package_types": ["Retail"],
            "prepackaged": True,
            "jurisdiction": "IN",
        },
        "exemptions": ["RSP equals unit sale price", "Small/exempt packs under Rule 26"],
        "rationale_template": "Printed unit sale price differs from calculated MRP / net quantity beyond rounding tolerance.",
        "correction_template": "Verify the reference unit (<1 kg per g, ≥1 kg per kg, etc.) and printed rounding against Rule 6(11).",
        "source_status": "SOURCE_VERIFIED",
        "implementation_status": "TESTED_DRAFT",
        "approval_status": "PENDING_HUMAN_REVIEW",
        "review_status": "PENDING_HUMAN_REVIEW",
        "active": False,
        "interpretation_limitations": "Exact statutory rounding rules and RSP==USP exemptions require qualified legal confirmation; no universal basis assumed.",
    },
    {
        "rule_id": "R-05",
        "version": 1,
        "title": "Manufacture / packing / import date",
        "description": "Validates presence, calendar validity, precision, and ambiguity handling for date of manufacture, packing, or import.",
        "legal_framework": "LMPC",
        "regulatory_reference": "Rule 6(1)(d), LMPC Rules 2011 / Reg 5(10), FSSAI L&D 2020",
        "source_code": "PC-07",
        "source_url": "https://consumeraffairs.gov.in/pages/legal-metrology-act",
        "gazette_ref": "G.S.R. 202(E) dated 7 Mar 2011",
        "amendment_ref": "G.S.R. 629(E) (2017)",
        "effective_from": "2011-04-01",
        "effective_to": "",
        "operator": "date_declaration",
        "required_inputs": ["manufacture_date"],
        "optional_inputs": ["packing_date", "import_date"],
        "severity": "blocking",
        "confidence_threshold": 0.85,
        "applicability": {
            "category": "*",
            "origin": "*",
            "package_types": ["Retail"],
            "prepackaged": True,
            "jurisdiction": "IN",
        },
        "exemptions": ["Sector-specific date rules where notified under other law"],
        "rationale_template": "Manufacture, packing, or import date is missing, invalid, month/year-only, or format-ambiguous.",
        "correction_template": "Print an unambiguous date of manufacture, packing, or import (e.g., YYYY-MM-DD or DD MMM YYYY).",
        "source_status": "SOURCE_VERIFIED",
        "implementation_status": "TESTED_DRAFT",
        "approval_status": "PENDING_HUMAN_REVIEW",
        "review_status": "PENDING_HUMAN_REVIEW",
        "active": False,
        "interpretation_limitations": "DD/MM vs MM/DD ambiguous stamps and month/year-only declarations route to human review.",
    },
    {
        "rule_id": "R-06",
        "version": 1,
        "title": "Best-before / use-by date sequence",
        "description": "Checks food shelf-life / use-by wording and verifies use-by / best-before is not earlier than manufacture date.",
        "legal_framework": "FSSAI",
        "regulatory_reference": "Reg 5(10), FSSAI (Labelling and Display) Regulations 2020",
        "source_code": "FS-09",
        "source_url": "https://www.fssai.gov.in/docs/food-law/regulations/Comp_Labelling_Display_Version_IX_04_12_2026.pdf",
        "gazette_ref": "F. No. 1-94/FSSAI/SP(Labelling)/2014(Pt-2) dated 17 Nov 2020",
        "amendment_ref": "Version IX (4 Dec 2026)",
        "effective_from": "2022-07-01",
        "effective_to": "",
        "operator": "shelf_life_order",
        "required_inputs": ["manufacture_date", "use_by"],
        "optional_inputs": ["best_before", "shelf_life"],
        "severity": "advisory",
        "confidence_threshold": 0.85,
        "applicability": {
            "category": "Food",
            "origin": "*",
            "package_types": ["Retail"],
            "prepackaged": True,
            "jurisdiction": "IN",
        },
        "exemptions": ["Non-food commodities", "Reg 5(10) listed food exemptions"],
        "rationale_template": "Use-by / best-before date precedes manufacture date or is unverified relative to reference date.",
        "correction_template": "Confirm both printed dates and shelf-life wording against production records.",
        "source_status": "SOURCE_VERIFIED",
        "implementation_status": "TESTED_DRAFT",
        "approval_status": "PENDING_HUMAN_REVIEW",
        "review_status": "PENDING_HUMAN_REVIEW",
        "active": False,
        "interpretation_limitations": "Relative shelf-life phrases require confirmed manufacture/packing date; never assumes current system clock.",
    },
    {
        "rule_id": "R-07",
        "version": 1,
        "title": "Batch / lot identification",
        "description": "Checks presence and legibility of batch, lot, or traceability identifier where applicable.",
        "legal_framework": "FSSAI",
        "regulatory_reference": "Reg 5(9), FSSAI (Labelling and Display) Regulations 2020",
        "source_code": "FS-08",
        "source_url": "https://www.fssai.gov.in/docs/food-law/regulations/Comp_Labelling_Display_Version_IX_04_12_2026.pdf",
        "gazette_ref": "F. No. 1-94/FSSAI/SP(Labelling)/2014(Pt-2) dated 17 Nov 2020",
        "amendment_ref": "Version IX (4 Dec 2026)",
        "effective_from": "2022-07-01",
        "effective_to": "",
        "operator": "batch_identifier",
        "required_inputs": ["batch"],
        "optional_inputs": [],
        "severity": "advisory",
        "confidence_threshold": 0.85,
        "applicability": {
            "category": "Food",
            "origin": "*",
            "package_types": ["Retail"],
            "prepackaged": True,
            "jurisdiction": "IN",
        },
        "exemptions": ["Non-food outside sector mandates", "Very small packs if exempted"],
        "rationale_template": "No readable batch or lot code was detected for traceability.",
        "correction_template": "Print a legible batch, lot, or production code enabling recall traceability.",
        "source_status": "SOURCE_VERIFIED",
        "implementation_status": "TESTED_DRAFT",
        "approval_status": "PENDING_HUMAN_REVIEW",
        "review_status": "PENDING_HUMAN_REVIEW",
        "active": False,
        "interpretation_limitations": "Dot-matrix inkjet lot stamps remain unverified on real commercial packaging photos.",
    },
    {
        "rule_id": "R-08",
        "version": 1,
        "title": "Responsible business entity (mfr / packer / importer)",
        "description": "Checks role-appropriate name and address details for manufacturer, packer, or importer.",
        "legal_framework": "LMPC",
        "regulatory_reference": "Rule 6(1)(a), LMPC Rules 2011 / Reg 5(6), FSSAI L&D 2020",
        "source_code": "PC-02",
        "source_url": "https://consumeraffairs.gov.in/pages/legal-metrology-act",
        "gazette_ref": "G.S.R. 202(E) dated 7 Mar 2011",
        "amendment_ref": "G.S.R. 629(E) (2017)",
        "effective_from": "2011-04-01",
        "effective_to": "",
        "operator": "responsible_entity",
        "required_inputs": ["manufacturer"],
        "optional_inputs": ["manufacturer_address", "packer", "packer_address", "importer", "importer_address"],
        "severity": "blocking",
        "confidence_threshold": 0.85,
        "applicability": {
            "category": "*",
            "origin": "*",
            "package_types": ["Retail"],
            "prepackaged": True,
            "jurisdiction": "IN",
        },
        "exemptions": ["Industrial/institutional packs"],
        "rationale_template": "Responsible entity name or address is missing for the declared origin role (domestic manufacturer/packer or importer).",
        "correction_template": "Print the full name and postal address of the manufacturer/packer (or Indian importer for imported goods).",
        "source_status": "SOURCE_VERIFIED",
        "implementation_status": "TESTED_DRAFT",
        "approval_status": "PENDING_HUMAN_REVIEW",
        "review_status": "PENDING_HUMAN_REVIEW",
        "active": False,
        "interpretation_limitations": "Entity role vs brand-owner distinctions require corporate/customs verification.",
    },
    {
        "rule_id": "R-09",
        "version": 1,
        "title": "Consumer care contact details",
        "description": "Checks consumer care declarations for phone, email, and/or postal PIN format.",
        "legal_framework": "LMPC",
        "regulatory_reference": "Rule 6(2), LMPC Rules 2011; Consumer Protection (E-Commerce) Rules 2020 r.4",
        "source_code": "PC-10",
        "source_url": "https://consumeraffairs.gov.in/pages/legal-metrology-act",
        "gazette_ref": "G.S.R. 202(E) dated 7 Mar 2011",
        "amendment_ref": "G.S.R. 629(E) (2017); E-Commerce G.S.R. 789(E) (w.e.f. 1 Jan 2027)",
        "effective_from": "2011-04-01",
        "effective_to": "",
        "operator": "consumer_care",
        "required_inputs": ["consumer_contact"],
        "optional_inputs": ["postal_code"],
        "severity": "advisory",
        "confidence_threshold": 0.85,
        "applicability": {
            "category": "*",
            "origin": "*",
            "package_types": ["Retail"],
            "prepackaged": True,
            "jurisdiction": "IN",
        },
        "exemptions": ["Industrial/institutional packs"],
        "rationale_template": "Consumer care details are missing a valid telephone number, email address, or contact line.",
        "correction_template": "Declare consumer care contact name/designation, address, telephone number, and email where applicable.",
        "source_status": "SOURCE_VERIFIED",
        "implementation_status": "TESTED_DRAFT",
        "approval_status": "PENDING_HUMAN_REVIEW",
        "review_status": "PENDING_HUMAN_REVIEW",
        "active": False,
        "interpretation_limitations": "Live reachability and complaint SLA cannot be verified from a static label image.",
    },
    {
        "rule_id": "R-10",
        "version": 3,
        "title": "Country of origin",
        "description": "Checks country of origin declaration specifically for imported pre-packaged commodities.",
        "legal_framework": "LMPC",
        "regulatory_reference": "Rule 6(1)(aa), LMPC Rules 2011 / Reg 5(12) for imported food, FSSAI L&D 2020",
        "source_code": "PC-04",
        "source_url": "https://consumeraffairs.gov.in/public/upload/files/8%28xii%29_0_1732871346.pdf",
        "gazette_ref": "G.S.R. 629(E), 23 June 2017, para 4(i)(b)",
        "amendment_ref": "Insertion verified, subsequent scope pending review",
        "effective_from": "2018-01-01",
        "effective_to": "",
        "operator": "country_of_origin",
        "required_inputs": ["origin"],
        "optional_inputs": [],
        "severity": "blocking",
        "confidence_threshold": 0.85,
        "applicability": {
            "category": "*",
            "origin": "imported",
            "package_types": ["Retail"],
            "prepackaged": True,
            "jurisdiction": "IN",
        },
        "exemptions": ["Domestic products excluded in this draft rule pending legal confirmation"],
        "rationale_template": "Country of origin declaration is missing or ambiguous for an imported commodity.",
        "correction_template": "Declare the country of origin clearly on the package and confirm consistency with customs records.",
        "source_status": "SOURCE_IDENTIFIED",
        "implementation_status": "TESTED_DRAFT",
        "approval_status": "PENDING_HUMAN_REVIEW",
        "review_status": "PENDING_HUMAN_REVIEW",
        "active": False,
        "interpretation_limitations": "Exact Rule 6(1)(aa) Gazette insertion notification and domestic applicability await qualified legal verification.",
    },
    {
        "rule_id": "R-11",
        "version": 1,
        "title": "Placement, visibility & physical font height",
        "description": "Infrastructure for checking physical declaration height/placement ONLY when a calibrated scale (mm/px) is supplied.",
        "legal_framework": "LMPC",
        "regulatory_reference": "Rules 7, 8 and 9, LMPC Rules 2011",
        "source_code": "PC-13",
        "source_url": "https://consumeraffairs.gov.in/pages/legal-metrology-act",
        "gazette_ref": "G.S.R. 202(E) dated 7 Mar 2011",
        "amendment_ref": "G.S.R. 778(E) dated 23 Oct 2025 (Medical Devices Rules proviso)",
        "effective_from": "2011-04-01",
        "effective_to": "",
        "operator": "physical_placement",
        "required_inputs": ["net_quantity", "mrp"],
        "optional_inputs": [],
        "severity": "advisory",
        "confidence_threshold": 0.85,
        "applicability": {
            "category": "*",
            "origin": "*",
            "package_types": ["Retail"],
            "prepackaged": True,
            "jurisdiction": "IN",
        },
        "exemptions": ["Medical Devices Rules 2017 proviso (G.S.R. 778(E))"],
        "rationale_template": "Physical millimetre dimensions cannot be verified from pixels alone without a calibrated reference scale.",
        "correction_template": "Measure numeral/letter height with a calibrated physical ruler or reference fiducial matching Rules 7–9.",
        "source_status": "SOURCE_VERIFIED",
        "implementation_status": "IMPLEMENTED_DRAFT",
        "approval_status": "PENDING_HUMAN_REVIEW",
        "review_status": "PENDING_HUMAN_REVIEW",
        "active": False,
        "interpretation_limitations": "NEVER converts raw image pixels to millimetres without explicit calibrated mm_per_pixel metadata.",
    },
    {
        "rule_id": "R-12",
        "version": 2,
        "title": "Food-specific declarations (FSSAI)",
        "description": "Separate FSSAI rule family checking 14-digit licence format, ingredients list, allergens, and nutrition panel presence.",
        "legal_framework": "FSSAI",
        "regulatory_reference": "Reg 5(2), 5(3), 5(7), 5(14), FSSAI (Labelling and Display) Regulations 2020",
        "source_code": "FS-06",
        "source_url": "https://www.fssai.gov.in/docs/food-law/regulations/Comp_Labelling_Display_Version_IX_04_12_2026.pdf",
        "gazette_ref": "F. No. 1-94/FSSAI/SP(Labelling)/2014(Pt-2) dated 17 Nov 2020",
        "amendment_ref": "Version IX (4 Dec 2026); 24 Mar 2026 NRC sweetener amdt",
        "effective_from": "2022-07-01",
        "effective_to": "",
        "operator": "food_specific_fssai",
        "required_inputs": ["fssai", "ingredients"],
        "optional_inputs": ["allergens", "nutrition_info", "nutrition_serving_size"],
        "severity": "blocking",
        "confidence_threshold": 0.85,
        "applicability": {
            "category": "Food",
            "origin": "*",
            "package_types": ["Retail"],
            "prepackaged": True,
            "jurisdiction": "IN",
        },
        "exemptions": ["Non-food products excluded entirely", "Single-ingredient food exemptions for ingredients"],
        "rationale_template": "Food-specific FSSAI licence number (14 digits) or ingredients declaration is missing or malformed.",
        "correction_template": "Print a valid 14-digit FSSAI licence number and complete ordered ingredients/allergen declarations.",
        "source_status": "SOURCE_VERIFIED",
        "implementation_status": "TESTED_DRAFT",
        "approval_status": "PENDING_HUMAN_REVIEW",
        "review_status": "PENDING_HUMAN_REVIEW",
        "active": False,
        "interpretation_limitations": "Format check cannot confirm licence active status on FoSCoS; nutrition scoring remains disabled pending approved rubric.",
    },
    {
        "rule_id": "R-13",
        "version": 1,
        "title": "Actual quantity & Maximum Permissible Error (MPE)",
        "description": "Hardware-dependent check comparing calibrated net weight against declared net quantity plus uncertainty & MPE tolerance.",
        "legal_framework": "LM_ACT",
        "regulatory_reference": "LM Act 2009 s.24; LM (General) Rules 2011 r.27",
        "source_code": "LM-03",
        "source_url": "https://consumeraffairs.gov.in/public/upload/files/2025.12.18%20Gen%20Rules%207th%20Amendment%202%20yr%20verification%20period_1766504014.pdf",
        "gazette_ref": "Act No. 1 of 2010; G.S.R. 71(E) (7 Feb 2011)",
        "amendment_ref": "7th Amdt Rules 2025 (18 Dec 2025, 24-month r.27(2)(a))",
        "effective_from": "2011-04-01",
        "effective_to": "",
        "operator": "hardware_mpe",
        "required_inputs": ["net_quantity"],
        "optional_inputs": [],
        "severity": "blocking",
        "confidence_threshold": 0.85,
        "applicability": {
            "category": "*",
            "origin": "*",
            "package_types": ["Retail", "Wholesale"],
            "prepackaged": True,
            "jurisdiction": "IN",
        },
        "exemptions": ["Physical weighing unavailable in image-only inspection"],
        "rationale_template": "Actual net weight measured on a calibrated verified instrument is required to evaluate MPE.",
        "correction_template": "Supply gross/tare/net weight, calibration stamp status, uncertainty, and approved MPE schedule tolerance.",
        "source_status": "SOURCE_VERIFIED",
        "implementation_status": "TESTED_DRAFT",
        "approval_status": "PENDING_HUMAN_REVIEW",
        "review_status": "PENDING_HUMAN_REVIEW",
        "active": False,
        "interpretation_limitations": "NEVER infers actual product weight from an image. Sampling plans & MPE tables require qualified metrology sign-off.",
    },
)


def evaluate_applicability(rule: dict, context: dict, fields: list[dict] | None = None, *, region_index: dict | None = None) -> tuple[str, str]:
    """Select applicability state without assuming unknown context or calling exempt rules Pass."""
    if rule.get("source_status") == "SOURCE_PENDING":
        return "SOURCE_PENDING", "Authoritative regulatory source is still pending verification."

    app = rule.get("applicability") or {}
    needed: list[str] = []
    basis: list[str] = []

    # Optional amendment constraints apply only to the draft carrying them.
    if app.get("channel"):
        channel = str(context.get("channel") or "").strip().casefold()
        if channel not in {"online", "physical"}:
            return "CONTEXT_REQUIRED", "Confirm online or physical sale."
        if channel != str(app["channel"]).casefold():
            return "NOT_APPLICABLE", "Outside the specified sale channel."

    # 1. Category / food vs non-food check.
    rule_cat = str(app.get("category") or "*").strip().casefold()
    actual_cat = str(context.get("category") or "").strip().casefold()
    if rule_cat != "*":
        if actual_cat in ("", "unknown"):
            needed.append("category")
        elif actual_cat != rule_cat:
            return "NOT_APPLICABLE", f"Applies to category '{app.get('category')}' only (got '{context.get('category')}')."
        else:
            basis.append(f"category={app.get('category')}")

    if app.get("excluded_categories"):
        if actual_cat in ("", "unknown"):
            return "CONTEXT_REQUIRED", "Confirm category before applying exemptions."
        if actual_cat in {c.casefold() for c in app["excluded_categories"]}:
            return "EXEMPT", "Excluded category for this rule version."

    # 2. Domestic vs imported check.
    rule_origin = str(app.get("origin") or "*").strip().casefold()
    actual_origin = str(context.get("origin") or "").strip().casefold()
    if rule_origin != "*":
        if actual_origin in ("", "unknown"):
            needed.append("origin")
        elif actual_origin != rule_origin:
            return "NOT_APPLICABLE", f"Applies to {rule_origin} packages only (got '{actual_origin}')."
        else:
            basis.append(f"origin={rule_origin}")

    # 3. Package type (Retail / Wholesale / Industrial / Institutional).
    pkg_types = [p.casefold() for p in (app.get("package_types") or []) if p]
    actual_pkg = str(context.get("package") or context.get("package_type") or "").strip().casefold()
    if pkg_types:
        if actual_pkg in ("", "unknown"):
            needed.append("package")
        elif actual_pkg in ("industrial", "institutional") and actual_pkg not in pkg_types:
            return "EXEMPT", f"Exempt under LMPC Rule 3 ({actual_pkg} consumer package)."
        elif actual_pkg not in pkg_types:
            return "NOT_APPLICABLE", f"Applies to {', '.join(app.get('package_types') or [])} packs only (got '{actual_pkg}')."
        else:
            basis.append(f"package={actual_pkg}")

    # 4. Pre-packaged flag.
    if app.get("prepackaged") is True:
        pre = context.get("prepackaged")
        if pre is False:
            return "NOT_APPLICABLE", "Non-pre-packaged commodity is outside pre-packaged rules."
        if pre is not True:
            return "CONTEXT_REQUIRED", "Confirm pre-packaged status."

        basis.append("prepackaged=true")

    # 5. Bulk > 25 kg / > 25 L exemption (LMPC Rule 3(a)) for retail LMPC rules.
    if rule.get("legal_framework") == "LMPC" and actual_cat not in ("cement", "fertiliser", "fertilizer"):
        quantities = _field_lookup(fields or [], "net_quantity")
        for f in quantities:
            if f.get("key") == "net_quantity" and f.get("value"):
                norm_q = _base_qty_kg_or_l(f["value"], f.get("unit", ""))
                if norm_q and norm_q[1] > Decimal("25"):
                    if actual_pkg != "retail" or actual_cat in ("", "unknown") or len(quantities) != 1:
                        return "CONTEXT_REQUIRED", "Confirm retail scope and quantity."
                    _, issues, _, _ = _check_evidence(
                        quantities, ["net_quantity"], region_index if region_index is not None else dict.fromkeys(f.get("region_ids") or []),
                        float(rule.get("confidence_threshold", 0.85)),
                    )
                    if issues:
                        return "CONTEXT_REQUIRED", "Verify quantity before applying a bulk exemption."
                    return "EXEMPT", f"Declared quantity ({f['value']} {f.get('unit')}) exceeds 25 kg/L retail threshold (LMPC Rule 3(a) check)."

    # 6. Jurisdiction.
    rule_jur = str(app.get("jurisdiction") or "*").strip().casefold()
    actual_jur = str(context.get("jurisdiction") or "").strip().casefold()
    if rule_jur != "*":
        if actual_jur in ("", "unknown"):
            needed.append("jurisdiction")
        elif actual_jur != rule_jur:
            return "NOT_APPLICABLE", f"Applies to jurisdiction '{app.get('jurisdiction')}' only."
        else:
            basis.append(f"jurisdiction={app.get('jurisdiction')}")

    # 7. Effective-date boundary check (never use system clock silently).
    raw_date = context.get("date")
    assess_date = _iso(raw_date)
    if raw_date and assess_date is None:
        needed.append("valid assessment date")
    elif assess_date is None:
        needed.append("assessment date")
    else:
        eff_from = _iso(rule.get("effective_from"))
        eff_to = _iso(rule.get("effective_to"))
        if eff_from and assess_date < eff_from:
            return "NOT_APPLICABLE", f"Assessment date {assess_date.isoformat()} precedes effective_from {eff_from.isoformat()}."
        if eff_to and assess_date > eff_to:
            return "NOT_APPLICABLE", f"Assessment date {assess_date.isoformat()} is after effective_to {eff_to.isoformat()}."
        basis.append(f"date={assess_date.isoformat()}")

    # 8. Explicit recorded exemption.
    exc = str(context.get("exception") or "").strip()
    if exc and exc.casefold() not in ("none", "unknown", ""):
        return "EXEMPT", f"Recorded exemption applies: {exc}."

    if needed:
        return "CONTEXT_REQUIRED", "Context required for: " + ", ".join(needed) + "."
    return "APPLICABLE", "Applicable (" + ", ".join(basis) + ")."


def _field_lookup(fields: list[dict], key: str) -> list[dict]:
    return [f for f in fields if f.get("key") == key]


def _check_evidence(
    fields: list[dict],
    keys: list[str],
    region_index: dict,
    min_conf: float,
) -> tuple[dict[str, dict], list[str], float | None, list[str]]:
    by_key: dict[str, dict] = {}
    problems: list[str] = []
    region_ids: list[str] = []
    confs: list[float] = []
    for k in keys:
        cands = _field_lookup(fields, k)
        if not cands:
            problems.append(f"Missing readable '{k}' declaration.")
            continue
        if len(cands) > 1:
            problems.append(f"Conflicting/multiple '{k}' candidates ({len(cands)}).")
            continue
        c = cands[0]
        by_key[k] = c
        rids = [rid for rid in (c.get("region_ids") or []) if rid in region_index]
        region_ids.extend(rids)
        conf = c.get("confidence")
        if conf is not None:
            confs.append(float(conf))
        if c.get("issue") or not str(c.get("value") or "").strip():
            problems.append(f"Uncertain '{k}': {c.get('issue') or 'value empty.'}")
        elif not rids:
            problems.append(f"'{k}' lacks linked image evidence.")
        elif c.get("source") != "reviewer":
            if conf is None:
                problems.append(f"OCR confidence unavailable for '{k}'.")
            elif float(conf) < min_conf:
                problems.append(f"OCR confidence for '{k}' ({float(conf):.2f}) is below {min_conf:.2f}.")
    min_c = min(confs) if confs else None
    return by_key, problems, min_c, list(dict.fromkeys(region_ids))


def _evaluate_operator(
    rule: dict,
    by_key: dict[str, dict],
    fields: list[dict],
    context: dict,
    hardware: dict | None,
) -> tuple[str, str, dict]:
    """Pure controlled operator evaluation returning (outcome, rationale, details)."""
    op = rule["operator"]
    details: dict = {}

    if op == "product_identity":
        pn = str(by_key["product_name"].get("value") or "").strip()
        generic = _field_lookup(fields, "generic_name")
        brand = _field_lookup(fields, "brand")
        if not pn:
            return "Unverified", "Product name is empty.", details
        if brand and not generic and pn.casefold() == str(brand[0].get("value") or "").strip().casefold():
            return "Warning", "Declaration appears to be brand-only without a separate generic commodity name.", {"brand_only": True}
        return "Pass", f"Product identity declared ('{pn}').", details

    if op == "net_quantity":
        f = by_key["net_quantity"]
        val = _dec(f.get("value"))
        unit = str(f.get("unit") or "").strip()
        if unit not in UNITS:
            return "Unverified", f"Unit '{unit or 'missing'}' is not a recognised standard metric unit.", details
        if val is None or val <= 0:
            return "Fail", "Declared net quantity is zero or negative.", details
        return "Pass", f"Positive net quantity {val} {unit}.", {"unit": unit}

    if op == "mrp_declaration":
        f = by_key["mrp"]
        val = _dec(f.get("value"))
        unit = str(f.get("unit") or "").strip().upper()
        if unit != "INR":
            return "Unverified", "INR currency could not be confirmed for MRP.", details
        if val is None or val <= 0:
            return "Fail", "Declared MRP is zero or negative.", details
        raw = str(f.get("raw") or "")
        tax_incl = bool((f.get("details") or {}).get("tax_inclusive") or _INCL_TAX_RE.search(raw))
        details["tax_inclusive"] = tax_incl
        if not tax_incl:
            return "Warning", "Positive MRP found, but 'inclusive of all taxes' wording was not verified on the same line.", details
        return "Pass", f"Positive MRP ₹{val} with tax-inclusive wording.", details

    if op == "usp_decimal_check":
        mrp = by_key["mrp"]
        qty = by_key["net_quantity"]
        usp = by_key["unit_price"]
        res = evaluate_usp_candidate(
            mrp.get("value"),
            mrp.get("unit"),
            qty.get("value"),
            qty.get("unit"),
            usp.get("value"),
            usp.get("unit"),
            confidence=min(
                float(mrp.get("confidence") or 0),
                float(qty.get("confidence") or 0),
                float(usp.get("confidence") or 0),
            ),
            min_confidence=float(rule.get("confidence_threshold", 0.85)),
        )
        mapped = {"PASS": "Pass", "FAIL": "Fail", "WARNING": "Warning", "UNVERIFIED": "Unverified"}[res["status"]]
        return mapped, res["reason"], {k: v for k, v in res.items() if k not in ("rule_id", "active", "status", "reason")}

    if op == "date_declaration":
        d = _iso(by_key["manufacture_date"].get("value"))
        if d is None:
            return "Unverified", "Date could not be parsed as an unambiguous ISO calendar date.", details
        return "Pass", f"Valid calendar manufacture date ({d.isoformat()}).", {"iso": d.isoformat()}

    if op == "shelf_life_order":
        mfg = _iso(by_key["manufacture_date"].get("value"))
        exp = _iso(by_key["use_by"].get("value"))
        if mfg is None or exp is None:
            return "Unverified", "Manufacture or use-by date is not an unambiguous calendar date.", details
        if exp < mfg:
            return "Warning", f"Use-by date ({exp.isoformat()}) precedes manufacture date ({mfg.isoformat()}).", {"mfg": mfg.isoformat(), "use_by": exp.isoformat()}
        return "Pass", f"Use-by date ({exp.isoformat()}) is on or after manufacture date ({mfg.isoformat()}).", details

    if op == "batch_identifier":
        b = str(by_key["batch"].get("value") or "").strip()
        if not b:
            return "Warning", "Batch/lot identifier is empty.", details
        return "Pass", f"Batch/lot identifier present ('{b}').", details

    if op == "responsible_entity":
        origin = str(context.get("origin") or "").strip().casefold()
        if origin == "imported":
            imp = _field_lookup(fields, "importer")
            if not imp or not str(imp[0].get("value") or "").strip():
                return "Warning", "Imported package lacks an importer name/address declaration.", {"role": "importer"}
            return "Pass", "Importer identity present for imported package.", {"role": "importer"}
        mfr = str(by_key["manufacturer"].get("value") or "").strip()
        if not mfr:
            return "Fail", "Manufacturer identity is empty.", details
        return "Pass", f"Responsible entity declared ('{mfr}').", {"role": "manufacturer"}

    if op == "consumer_care":
        raw = str(by_key["consumer_contact"].get("value") or "") + " " + str(by_key["consumer_contact"].get("raw") or "")
        has_phone = bool(_PHONE_RE.search(raw))
        has_email = bool(_EMAIL_RE.search(raw))
        has_pin = bool(_PIN_RE.search(raw))
        details.update({"has_phone": has_phone, "has_email": has_email, "has_pin": has_pin})
        if has_phone or has_email:
            return "Pass", "Consumer care contact contains a telephone or email channel.", details
        return "Warning", "Consumer care line lacks a recognisable telephone number or email address.", details

    if op == "country_of_origin":
        orig = str(by_key["origin"].get("value") or "").strip()
        if not orig:
            return "Fail", "Country of origin is empty for an imported package.", details
        return "Pass", f"Country of origin declared ('{orig}').", details

    if op == "physical_placement":
        scale = (hardware or {}).get("mm_per_pixel")
        height_mm = (hardware or {}).get("measured_font_height_mm")
        min_mm = (hardware or {}).get("required_min_font_mm")
        if scale is None and height_mm is None:
            return "Unverified", "Physical millimetre measurement requires a calibrated scale reference (pixels alone cannot establish mm).", details
        hm = _dec(height_mm)
        mm = _dec(min_mm)
        if hm is None or mm is None:
            return "Unverified", "Supplied physical height/threshold metadata is incomplete.", details
        details.update({"measured_mm": str(hm), "required_min_mm": str(mm)})
        if hm >= mm:
            return "Pass", f"Measured font height ({hm} mm) meets supplied minimum ({mm} mm).", details
        return "Warning", f"Measured font height ({hm} mm) is below supplied minimum ({mm} mm).", details

    if op == "food_specific_fssai":
        lic = re.sub(r"[\s-]", "", str(by_key["fssai"].get("value") or ""))
        ing = str(by_key["ingredients"].get("value") or "").strip()
        evidence = {"registry_status": "UNVERIFIED", "registry_lookup_performed": False}
        if not _FSSAI_RE.fullmatch(lic):
            return "Warning", "FSSAI licence number does not match the 14-digit numeric format.", {**evidence, "format_valid": False}
        if not ing:
            return "Warning", "Ingredients list is empty.", {**evidence, "format_valid": True}
        return "Pass", "14-digit FSSAI licence format and ingredients text present (active registry status not checked offline).", {**evidence, "format_valid": True}

    if op == "hardware_mpe":
        if not hardware:
            return "Unverified", "Calibrated weighing device measurement unavailable; actual weight cannot be inferred from an image.", details
        if hardware.get("calibrated") is not True:
            return "Unverified", "Weighing device calibration/verification status is not confirmed.", details
        gross = _dec(hardware.get("gross_weight_g"))
        tare = _dec(hardware.get("tare_weight_g"))
        net = _dec(hardware.get("net_weight_g"))
        if net is None and gross is not None and tare is not None:
            net = gross - tare
        declared = _base_qty_kg_or_l(by_key["net_quantity"].get("value"), by_key["net_quantity"].get("unit"))
        mpe = _dec(hardware.get("mpe_tolerance_g"))
        unc = _dec(hardware.get("uncertainty_g")) or Decimal("0")
        if net is None or declared is None or declared[0] != "mass_kg" or mpe is None or mpe < 0:
            return "Unverified", "Incomplete calibrated net/tare/declared/MPE values for actual-quantity evaluation.", details
        decl_g = declared[1] * Decimal("1000")
        diff = net - decl_g
        details.update({"net_g": str(net), "declared_g": str(decl_g), "diff_g": str(diff), "uncertainty_g": str(unc), "mpe_g": str(mpe)})
        if diff + unc >= -mpe:
            return "Pass", f"Measured net ({net} g) is within supplied MPE tolerance (-{mpe} g, uncertainty ±{unc} g).", details
        return "Fail", f"Measured net ({net} g) is below declared ({decl_g} g) beyond supplied MPE (-{mpe} g, uncertainty ±{unc} g).", details

    if op == "presence":
        first = rule["required_inputs"][0]
        if str(by_key[first].get("value") or "").strip():
            return "Pass", f"Required declaration '{first}' is present.", details
        return "Warning", f"Required declaration '{first}' is empty.", details

    if op == "numeric_gt":
        first = rule["required_inputs"][0]
        v = _dec(by_key[first].get("value"))
        if v is None:
            return "Unverified", f"Numeric value unavailable for '{first}'.", details
        return ("Pass", f"{first} > 0.", details) if v > 0 else ("Fail", f"{first} is zero or negative.", details)

    if op == "pattern_match":
        first = rule["required_inputs"][0]
        pat = str(rule.get("pattern") or "").strip()
        if not pat:
            return "Unverified", "Pattern not configured.", details
        val = str(by_key[first].get("value") or "")
        return ("Pass", "Matches configured pattern.", details) if re.fullmatch(pat, val) else ("Warning", "Does not match configured pattern.", details)

    return "Unverified", f"Unsupported operator '{op}'.", details


def evaluate_sandbox(
    rules: list[dict] | tuple[dict, ...] | None,
    fields: list[dict],
    context: dict,
    regions: list[dict],
    *,
    hardware: dict | None = None,
    mode: Literal["draft_simulation", "approved_only"] = "draft_simulation",
) -> dict:
    """Evaluate draft or approved rules with strict separation of simulation vs official findings."""
    active_rules = list(DRAFT_REGULATORY_RULES if rules is None else rules)
    region_index = {r["id"]: r for r in regions if isinstance(r, dict) and r.get("id")}

    verified_findings: list[dict] = []
    unverified_declarations: list[dict] = []
    missing_context: list[dict] = []
    exempt_or_non_applicable: list[dict] = []
    draft_simulation_findings: list[dict] = []

    approved_applicable_count = 0
    for rule in active_rules:
        app_status = rule.get("approval_status", "PENDING_HUMAN_REVIEW")
        is_approved_active = app_status in ("APPROVED", "ACTIVE") and bool(rule.get("active"))
        if mode == "approved_only" and not is_approved_active:
            exempt_or_non_applicable.append(
                {
                    "rule_id": rule["rule_id"],
                    "title": rule["title"],
                    "applicability_status": "NOT_APPLICABLE",
                    "approval_status": app_status,
                    "reason": "Rule is not approved/active; excluded from official evaluation.",
                }
            )
            continue

        sel_state, sel_reason = evaluate_applicability(rule, context, fields, region_index=region_index)
        base_entry = {
            "rule_id": rule["rule_id"],
            "version": rule.get("version", 1),
            "title": rule["title"],
            "legal_framework": rule.get("legal_framework", ""),
            "regulatory_reference": rule.get("regulatory_reference", ""),
            "source_url": rule.get("source_url", ""),
            "severity": rule.get("severity", "advisory"),
            "applicability_status": sel_state,
            "applicability_reason": sel_reason,
            "approval_status": app_status,
            "active": is_approved_active,
            "simulation_only": not is_approved_active,
        }

        if sel_state in ("NOT_APPLICABLE", "EXEMPT"):
            exempt_or_non_applicable.append({**base_entry, "reason": sel_reason})
            continue
        if sel_state == "CONTEXT_REQUIRED":
            missing_context.append({**base_entry, "outcome": "Unverified", "reason": sel_reason, "human_review_required": True})
            continue
        if sel_state == "SOURCE_PENDING":
            unverified_declarations.append({**base_entry, "outcome": "Unverified", "reason": sel_reason, "human_review_required": True})
            continue

        if is_approved_active:
            approved_applicable_count += 1

        req_keys = list(rule.get("required_inputs") or [])
        min_conf = float(rule.get("confidence_threshold", 0.85))
        by_key, problems, min_c, rids = _check_evidence(fields, req_keys, region_index, min_conf)

        if problems:
            entry = {
                **base_entry,
                "ocr_confidence": min_c,
                "evidence_sufficient": False,
                "region_ids": rids,
                "outcome": "Unverified",
                "reason": " ".join(problems),
                "correction": rule.get("correction_template", ""),
                "human_review_required": True,
                "details": {},
            }
            if is_approved_active:
                unverified_declarations.append(entry)
            else:
                draft_simulation_findings.append(entry)
            continue

        outcome, rationale, details = _evaluate_operator(rule, by_key, fields, context, hardware)
        # Confirmed FAIL requires approved active rule + sufficient reliable evidence + required context.
        if outcome == "Fail" and not is_approved_active:
            details["demoted_from_fail_because_unapproved"] = True
            outcome = "Warning"

        entry = {
            **base_entry,
            "ocr_confidence": min_c,
            "evidence_sufficient": True,
            "region_ids": rids,
            "outcome": outcome,
            "reason": rationale,
            "correction": "No action suggested." if outcome == "Pass" else rule.get("correction_template", ""),
            "human_review_required": (not is_approved_active) or outcome != "Pass",
            "details": details,
        }
        if is_approved_active:
            if outcome == "Unverified":
                unverified_declarations.append(entry)
            else:
                verified_findings.append(entry)
        else:
            draft_simulation_findings.append(entry)

    # Overall status: NEVER emit 'Compliant' when zero approved applicable rules exist.
    if approved_applicable_count == 0:
        overall = "No approved applicable rules"
    else:
        outcomes_official = [f["outcome"] for f in verified_findings + unverified_declarations]
        if "Fail" in outcomes_official:
            overall = "Fail"
        elif "Unverified" in outcomes_official or missing_context:
            overall = "Unverified"
        elif "Warning" in outcomes_official:
            overall = "Warning"
        else:
            overall = "Pass"

    return deepcopy(
        {
            "mode": mode,
            "banner": SANDBOX_BANNER if mode == "draft_simulation" else "APPROVED RULES ONLY",
            "simulation_only": mode == "draft_simulation" or approved_applicable_count == 0,
            "overall_outcome": overall,
            "approved_applicable_count": approved_applicable_count,
            "counts": {
                "verified_findings": len(verified_findings),
                "unverified_declarations": len(unverified_declarations),
                "missing_context": len(missing_context),
                "exempt_or_non_applicable": len(exempt_or_non_applicable),
                "draft_simulation_findings": len(draft_simulation_findings),
            },
            "verified_findings": verified_findings,
            "unverified_declarations": unverified_declarations,
            "missing_context": missing_context,
            "exempt_or_non_applicable": exempt_or_non_applicable,
            "draft_simulation_findings": draft_simulation_findings,
        }
    )


def build_rule_fixtures(rule_id: str | None = None) -> list[dict]:
    """Build deterministic synthetic fixtures for every R-01..R-13 rule family."""
    base_ctx = {"category": "Food", "origin": "domestic", "package": "Retail", "prepackaged": True, "jurisdiction": "IN", "date": "2026-12-25"}
    imp_ctx = {**base_ctx, "origin": "imported"}
    reg = [{"id": "r1"}]

    def fld(k: str, v: str, u: str = "", conf: float | None = 0.96, issue: str = "", raw: str = "", details: dict | None = None, rids: list[str] | None = None) -> dict:
        return {"key": k, "value": v, "unit": u, "confidence": conf, "region_ids": ["r1"] if rids is None else rids, "issue": issue, "raw": raw or v, "source": "ocr", "details": details or {}}

    specs: dict[str, list[dict]] = {
        "R-01": [
            {"name": "Valid generic name", "fields": [fld("product_name", "Salted Potato Chips")], "context": base_ctx, "expected": "Pass"},
            {"name": "Brand-only warning", "fields": [fld("product_name", "AcmeBrand"), fld("brand", "AcmeBrand")], "context": base_ctx, "expected": "Warning"},
            {"name": "Missing product_name", "fields": [], "context": base_ctx, "expected": "Unverified"},
        ],
        "R-02": [
            {"name": "Valid 250 g", "fields": [fld("net_quantity", "250", "g")], "context": base_ctx, "expected": "Pass"},
            {"name": "Zero quantity demoted in draft", "fields": [fld("net_quantity", "0", "g")], "context": base_ctx, "expected": "Warning"},
            {"name": "Low confidence", "fields": [fld("net_quantity", "250", "g", conf=0.60)], "context": base_ctx, "expected": "Unverified"},
        ],
        "R-03": [
            {"name": "Valid ₹50 incl taxes", "fields": [fld("mrp", "50.00", "INR", raw="MRP: ₹50.00 (incl. of all taxes)", details={"tax_inclusive": True})], "context": base_ctx, "expected": "Pass"},
            {"name": "Missing tax-inclusive note", "fields": [fld("mrp", "50.00", "INR", raw="MRP: ₹50.00")], "context": base_ctx, "expected": "Warning"},
            {"name": "Ambiguous missing currency", "fields": [fld("mrp", "50.00", "", issue="Confirm currency")], "context": base_ctx, "expected": "Unverified"},
        ],
        "R-04": [
            {"name": "Matching USP", "fields": [fld("mrp", "50.00", "INR"), fld("net_quantity", "200", "g"), fld("unit_price", "0.25", "INR/g")], "context": base_ctx, "expected": "Pass"},
            {"name": "Mismatched USP", "fields": [fld("mrp", "50.00", "INR"), fld("net_quantity", "200", "g"), fld("unit_price", "0.40", "INR/g")], "context": base_ctx, "expected": "Warning"},
            {"name": "Before effective date", "fields": [fld("mrp", "50.00", "INR"), fld("net_quantity", "200", "g"), fld("unit_price", "0.25", "INR/g")], "context": {**base_ctx, "date": "2022-01-01"}, "expected": "NOT_APPLICABLE"},
        ],
        "R-05": [
            {"name": "Valid ISO date", "fields": [fld("manufacture_date", "2026-05-10")], "context": base_ctx, "expected": "Pass"},
            {"name": "Ambiguous date", "fields": [fld("manufacture_date", "", issue="Ambiguous date format")], "context": base_ctx, "expected": "Unverified"},
        ],
        "R-06": [
            {"name": "Ordered dates", "fields": [fld("manufacture_date", "2026-01-01"), fld("use_by", "2026-12-01")], "context": base_ctx, "expected": "Pass"},
            {"name": "Reversed dates", "fields": [fld("manufacture_date", "2026-12-01"), fld("use_by", "2026-01-01")], "context": base_ctx, "expected": "Warning"},
            {"name": "Non-food excluded", "fields": [fld("manufacture_date", "2026-01-01"), fld("use_by", "2026-12-01")], "context": {**base_ctx, "category": "Cosmetics"}, "expected": "NOT_APPLICABLE"},
        ],
        "R-07": [
            {"name": "Valid batch", "fields": [fld("batch", "B2601")], "context": base_ctx, "expected": "Pass"},
            {"name": "Missing batch", "fields": [], "context": base_ctx, "expected": "Unverified"},
        ],
        "R-08": [
            {"name": "Domestic manufacturer", "fields": [fld("manufacturer", "Demo Foods Pvt Ltd")], "context": base_ctx, "expected": "Pass"},
            {"name": "Imported missing importer", "fields": [fld("manufacturer", "Foreign Co")], "context": imp_ctx, "expected": "Warning"},
            {"name": "Imported with importer", "fields": [fld("manufacturer", "Foreign Co"), fld("importer", "India Imports Pvt Ltd")], "context": imp_ctx, "expected": "Pass"},
        ],
        "R-09": [
            {"name": "Valid phone contact", "fields": [fld("consumer_contact", "1800-111-2222")], "context": base_ctx, "expected": "Pass"},
            {"name": "Missing phone/email", "fields": [fld("consumer_contact", "Customer Desk")], "context": base_ctx, "expected": "Warning"},
        ],
        "R-10": [
            {"name": "Imported with origin", "fields": [fld("origin", "Japan")], "context": imp_ctx, "expected": "Pass"},
            {"name": "Domestic excluded", "fields": [], "context": base_ctx, "expected": "NOT_APPLICABLE"},
            {"name": "Missing origin context", "fields": [fld("origin", "Japan")], "context": {**base_ctx, "origin": "unknown"}, "expected": "CONTEXT_REQUIRED"},
        ],
        "R-11": [
            {"name": "No physical scale -> Unverified", "fields": [fld("net_quantity", "250", "g"), fld("mrp", "50.00", "INR")], "context": base_ctx, "expected": "Unverified"},
            {"name": "Calibrated height passes", "fields": [fld("net_quantity", "250", "g"), fld("mrp", "50.00", "INR")], "context": base_ctx, "hardware": {"measured_font_height_mm": 2.5, "required_min_font_mm": 2.0}, "expected": "Pass"},
        ],
        "R-12": [
            {"name": "Valid FSSAI + ingredients", "fields": [fld("fssai", "10026000000001"), fld("ingredients", "Potato, Oil, Salt")], "context": base_ctx, "expected": "Pass"},
            {"name": "Short FSSAI warns", "fields": [fld("fssai", "12345"), fld("ingredients", "Salt")], "context": base_ctx, "expected": "Warning"},
            {"name": "Non-food excluded", "fields": [], "context": {**base_ctx, "category": "Household"}, "expected": "NOT_APPLICABLE"},
        ],
        "R-13": [
            {"name": "No device -> Unverified", "fields": [fld("net_quantity", "250", "g")], "context": base_ctx, "expected": "Unverified"},
            {"name": "Calibrated within MPE", "fields": [fld("net_quantity", "250", "g")], "context": base_ctx, "hardware": {"calibrated": True, "net_weight_g": 247, "mpe_tolerance_g": 9, "uncertainty_g": 1}, "expected": "Pass"},
            {"name": "Calibrated short weight (demoted in draft)", "fields": [fld("net_quantity", "250", "g")], "context": base_ctx, "hardware": {"calibrated": True, "net_weight_g": 230, "mpe_tolerance_g": 9, "uncertainty_g": 1}, "expected": "Warning"},
        ],
    }

    out: list[dict] = []
    for r in DRAFT_REGULATORY_RULES:
        if rule_id and r["rule_id"] != rule_id:
            continue
        for fx in specs.get(r["rule_id"], []):
            out.append({"rule_id": r["rule_id"], "rule": r, "regions": reg, **fx})
    return out


def run_rule_fixtures(rule_id: str | None = None, *, rule_override: dict | None = None) -> dict:
    """Execute deterministic synthetic fixtures and return exact pass/fail evidence."""
    fixtures = build_rule_fixtures(rule_id)
    results = []
    for fx in fixtures:
        target_rule = rule_override if rule_override is not None else fx["rule"]
        res = evaluate_sandbox(
            [target_rule],
            fx["fields"],
            fx["context"],
            fx["regions"],
            hardware=fx.get("hardware"),
            mode="draft_simulation",
        )
        if res["draft_simulation_findings"]:
            actual = res["draft_simulation_findings"][0]["outcome"]
        elif res["missing_context"]:
            actual = "CONTEXT_REQUIRED"
        elif res["exempt_or_non_applicable"]:
            actual = res["exempt_or_non_applicable"][0]["applicability_status"]
        elif res["unverified_declarations"]:
            actual = res["unverified_declarations"][0]["outcome"]
        else:
            actual = "Unverified"
        passed = actual == fx["expected"]
        results.append(
            {
                "rule_id": fx["rule_id"],
                "name": fx["name"],
                "expected": fx["expected"],
                "actual": actual,
                "passed": passed,
            }
        )
    return {
        "valid": bool(results) and all(x["passed"] for x in results),
        "total": len(results),
        "passed": sum(1 for x in results if x["passed"]),
        "fixtures": results,
    }


def enrich_snapshot_explainability(snapshot: dict) -> dict:
    """Non-destructively attach structured explainability sections matching UI/JSON/PDF."""
    checks = snapshot.get("checks") or []
    exclusions = snapshot.get("exclusions") or []
    verified = [c for c in checks if c.get("outcome") != "Unverified" and c.get("selection") == "selected"]
    unverified = [c for c in checks if c.get("outcome") == "Unverified" and c.get("selection") != "unresolved"]
    missing_ctx = [c for c in checks if c.get("selection") == "unresolved"]
    return {
        "rule_set_version": snapshot.get("version"),
        "approval_state": "DEMO_ONLY",
        "draft_simulation_excluded": True,
        "verified_findings_count": len(verified),
        "unverified_declarations_count": len(unverified),
        "missing_context_count": len(missing_ctx),
        "exempt_or_non_applicable_count": len(exclusions),
    }


def publication_issue(rule: dict, today: date) -> str | None:
    """Final software checks after review, before superseding any prior record."""
    start = _iso(rule.get("effective_from"))
    end = _iso(rule.get("effective_to"))
    if not start or start > today or (rule.get("effective_to") and (not end or end < today)):
        return "The effective window is invalid or does not include today."
    draft = {**rule, "active": False, "approval_status": "PENDING_HUMAN_REVIEW"}
    if not run_rule_fixtures(rule["rule_id"], rule_override=draft)["valid"]:
        return "Passing rule fixtures are required for this version."
    return None
