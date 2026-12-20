"""Pure, deterministic screening. The shipped rule catalogue is strictly synthetic."""

from __future__ import annotations

import logging
import re
from copy import deepcopy
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

DISCLAIMER = (
    "Preliminary screening of selected label declarations only. This report does not "
    "certify compliance, provide legal advice, impose penalties or replace an authorised review."
)
WATERMARK = "DEMO RULES — illustrative checks only"
SOURCE = "LabelSure synthetic fixtures"
OUTCOMES = ("Pass", "Fail", "Warning", "Unverified")
UNITS = {"g", "kg", "mg", "L", "mL", "cL", "count", "cm", "m", "mm"}
logger = logging.getLogger(__name__)


# Operator semantics and expected results cannot be changed by a draft.
# Each synthetic case supplies normalised values in the order of required inputs.
DEFINITIONS = {
    "positive_quantity": {
        "id": "DEMO-QTY",
        "title": "Positive net quantity",
        "inputs": ["net_quantity"],
        "severity": "blocking",
        "condition": "Net quantity > 0 in a recognised unit",
        "reason": "The printed net quantity is zero or negative.",
        "correction": "Check the declared quantity and unit against the pack specification.",
        "cases": {"120 g": (["120"], "Pass"), "0 g": (["0"], "Fail")},
    },
    "positive_mrp": {
        "id": "DEMO-MRP",
        "title": "Positive MRP",
        "inputs": ["mrp"],
        "severity": "blocking",
        "condition": "MRP > ₹0",
        "reason": "The printed MRP is zero or negative.",
        "correction": "Check the printed MRP in rupees against the intended retail price.",
        "cases": {"₹40.00": (["40.00"], "Pass"), "₹0.00": (["0.00"], "Fail")},
    },
    "date_order": {
        "id": "DEMO-DATE",
        "title": "Date sequence",
        "inputs": ["manufacture_date", "use_by"],
        "severity": "advisory",
        "condition": "Use-by date on or after manufacture date",
        "reason": "The use-by date precedes the manufacture date.",
        "correction": "Compare both printed dates with production records and check the date format.",
        "cases": {
            "Ordered dates": (["2026-01-02", "2026-04-02"], "Pass"),
            "Reversed dates": (["2026-04-02", "2026-01-02"], "Warning"),
        },
    },
}

Score = Annotated[float, Field(ge=0, le=1, allow_inf_nan=False)]
ShortText = Annotated[str, Field(min_length=1, max_length=120)]
Description = Annotated[str, Field(min_length=1, max_length=500)]


def _iso(value: str) -> date:
    parsed = date.fromisoformat(value)
    if parsed.isoformat() != value:
        raise ValueError("Use YYYY-MM-DD.")
    return parsed


def _fixed(operator: str) -> dict:
    spec = DEFINITIONS[operator]
    return {
        "id": spec["id"],
        "operator": operator,
        "severity": spec["severity"],
        "inputs": list(spec["inputs"]),
        "source": SOURCE,
        "clause": spec["id"],
        "tests": [
            *spec["cases"],
            "Missing input",
            "Missing evidence",
            "Unknown confidence",
        ],
    }


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    id: ShortText
    title: ShortText
    operator: Literal["positive_quantity", "positive_mrp", "date_order"]
    inputs: list[ShortText]
    severity: Literal["blocking", "advisory"]
    source: ShortText
    clause: ShortText
    tests: list[ShortText]
    threshold: Score | None
    category: ShortText
    jurisdiction: ShortText
    origin: Literal["*", "domestic", "imported"]
    effective_from: str
    effective_to: str
    exception: Annotated[str, Field(max_length=120)]
    reason: Description
    correction: Description

    @model_validator(mode="after")
    def check_rule(self):
        start = _iso(self.effective_from)
        if self.effective_to and _iso(self.effective_to) < start:
            raise ValueError("The effective period ends before it starts.")
        for key, value in _fixed(self.operator).items():
            if getattr(self, key) != value:
                raise ValueError(f"Use the registered {key} for {self.operator}.")
        return self


class Pack(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    version: Annotated[int, Field(ge=1)]
    mode: Literal["demo"]
    threshold: Score
    rules: Annotated[list[Rule], Field(min_length=1, max_length=len(DEFINITIONS))]

    @model_validator(mode="after")
    def unique_identifiers(self):
        if len({r.id for r in self.rules}) != len(self.rules):
            raise ValueError("Each rule ID must be unique.")
        return self


def demo_pack(version: int = 1) -> dict:
    return {
        "version": version,
        "mode": "demo",
        "threshold": 0.85,
        "rules": [
            {
                **_fixed(operator),
                "title": spec["title"],
                "reason": spec["reason"],
                "correction": spec["correction"],
                "category": "*",
                "origin": "*",
                "jurisdiction": "*",
                "exception": "",
                "effective_from": "2000-01-01",
                "effective_to": "",
                "threshold": None,
            }
            for operator, spec in DEFINITIONS.items()
        ],
    }


def _selection(rule: Rule, context: dict) -> tuple[str, str]:
    """A definite exclusion takes precedence over unrelated unknown context."""
    basis = []
    needed = []
    for key in ("category", "origin", "jurisdiction"):
        predicate = getattr(rule, key).casefold()
        if predicate == "*":
            continue
        actual = str(context.get(key) or "").strip().casefold()
        if actual in ("", "unknown"):
            needed.append(key)
        elif actual != predicate:
            return "excluded", f"Applies to {key} {getattr(rule, key)} only."
        else:
            basis.append(f"{key} {getattr(rule, key)}")
    try:
        when = _iso(context["date"])
    except (ValueError, KeyError, TypeError):
        needed.append("effective date")
    else:
        if when < _iso(rule.effective_from) or (
            rule.effective_to and when > _iso(rule.effective_to)
        ):
            return "excluded", f"Outside the effective period for {when.isoformat()}."
        basis.append(f"active on {when.isoformat()}")
    if rule.exception:
        recorded = str(context.get("exception", "unknown")).strip().casefold()
        if recorded == "unknown":
            needed.append("exception")
        elif recorded == rule.exception.casefold():
            return "excluded", f"Recorded exception matches {rule.exception}."
        else:
            basis.append(f"exception {rule.exception} does not apply")
    if needed:
        return "unresolved", "Context needed for " + ", ".join(needed) + "."
    return "selected", ", ".join(basis).capitalize() + "."


def _validate_score(field: dict) -> None:
    score = field.get("confidence")
    if score is not None and (type(score) not in (float, int) or not 0 <= score <= 1):
        raise ValueError("Invalid OCR confidence. Retry recognition.")


def _matches(operator: str, by_key: dict) -> bool | None:
    if operator == "date_order":
        try:
            return _iso(by_key["use_by"]["value"]) >= _iso(
                by_key["manufacture_date"]["value"]
            )
        except (ValueError, TypeError):
            return None
    key = "mrp" if operator == "positive_mrp" else "net_quantity"
    field = by_key[key]
    if field.get("unit") not in ({"INR"} if key == "mrp" else UNITS):
        return None
    value = field["value"]
    if not isinstance(value, str) or not re.fullmatch(
        r"[+-]?[0-9]+(?:\.[0-9]+)?", value
    ):
        return None
    return Decimal(value) > 0


def _check(
    rule: Rule,
    threshold: float,
    fields: list[dict],
    region_index: dict,
    basis: str,
    unresolved: bool,
) -> dict:
    inputs = [f for f in fields if f["key"] in rule.inputs]
    region_ids = list(
        dict.fromkeys(
            rid for f in inputs for rid in f["region_ids"] if rid in region_index
        )
    )
    scores = [f.get("confidence") for f in inputs if f.get("source") != "reviewer"]
    confidence = min(scores) if scores and None not in scores else None
    result = {
        "id": rule.id,
        "title": rule.title,
        "inputs": inputs,
        "source": rule.source,
        "clause": rule.clause,
        "severity": rule.severity,
        "threshold": threshold,
        "region_ids": region_ids,
        "confidence": confidence,
        "condition": DEFINITIONS[rule.operator]["condition"],
        "applicability": basis,
        "outcome": "Unverified",
        "reason": basis,
        "correction": "Confirm the product context and start a linked rescan.",
    }
    if unresolved:
        return result

    by_key = {}
    problems = []
    for key in rule.inputs:
        candidates = [f for f in inputs if f["key"] == key]
        label = {"mrp": "MRP", "use_by": "use-by date"}.get(key, key.replace("_", " "))
        if not candidates:
            result["confidence"] = None
            problems.append(f"No readable {label} was found in the supplied panels.")
            continue
        if len(candidates) > 1:
            problems.append(f"Multiple {label} candidates need comparison.")
            continue
        candidate = candidates[0]
        by_key[key] = candidate
        links = candidate["region_ids"]
        score = candidate.get("confidence")
        if candidate.get("issue") or not candidate.get("value"):
            problems.append(
                f"Uncertain {label}. {candidate.get('issue') or 'Value unavailable.'}"
            )
        elif not links or any(rid not in region_index for rid in links):
            problems.append(f"The {label} lacks linked image evidence.")
        elif candidate.get("source") == "reviewer":
            # A reviewer is authorised only by the server's acceptance transaction.
            # A reviewed value has no synthetic OCR confidence.
            continue
        elif score is None:
            problems.append(f"OCR confidence for {label} is unavailable.")
        elif score < threshold:
            problems.append(
                f"OCR confidence for {label} ({score:g}) is below {threshold:g}."
            )
    if problems:
        result.update(
            reason=" ".join(problems),
            correction="Inspect the linked evidence or rescan the full declaration in even light.",
        )
        return result

    try:
        matches = _matches(rule.operator, by_key)
    except Exception as exc:  # noqa: BLE001 - isolate a single operator failure (ERR-06).
        ref = uuid4().hex[:12]
        logger.error(
            "Rule evaluation error id=%s ref=%s type=%s",
            rule.id,
            ref,
            type(exc).__name__,
        )
        result.update(
            reason=f"The check could not run. Reference {ref}.",
            correction="Request technical review with this reference.",
        )
    else:
        if matches is None:
            result.update(
                reason="The input format, date or unit could not be verified.",
                correction="Verify the printed value with its unit or a full calendar date.",
            )
        elif matches:
            result.update(
                outcome="Pass",
                reason=f"Evidence satisfies the check. {result['condition']}.",
                correction="No change suggested for this check.",
            )
        else:
            result.update(
                outcome="Warning" if rule.severity == "advisory" else "Fail",
                reason=rule.reason,
                correction=rule.correction,
            )
    return result


def evaluate(
    pack: dict, fields: list[dict], context: dict, regions: list[dict]
) -> dict:
    """Evaluate only the supplied version. Never look up a newer version or the current clock."""
    config = Pack.model_validate(pack)
    for item in [*fields, *regions]:
        _validate_score(item)
    index = {r["id"]: r for r in regions}
    checks = []
    exclusions = []
    for rule in config.rules:
        selection, basis = _selection(rule, context)
        if selection == "excluded":
            exclusions.append({"id": rule.id, "title": rule.title, "reason": basis})
            continue
        threshold = config.threshold if rule.threshold is None else rule.threshold
        check = _check(rule, threshold, fields, index, basis, selection == "unresolved")
        checks.append({**check, "version": config.version, "selection": selection})

    counts = {
        outcome: sum(c["outcome"] == outcome for c in checks) for outcome in OUTCOMES
    }
    order = ("Fail", "Unverified", "Warning", "Pass")
    outcome = next(
        (status for status in order if counts[status]), "No applicable checks"
    )
    return deepcopy(
        {
            "outcome": outcome,
            "disclaimer": DISCLAIMER,
            "watermark": WATERMARK,
            "counts": counts,
            "needs_review": counts["Unverified"] > 0,
            "checks": checks,
            "exclusions": exclusions,
            "coverage": {
                "checked": len(checks) - counts["Unverified"],
                "unresolved": counts["Unverified"],
            },
            "severity_counts": {
                s: sum(c["severity"] == s and c["outcome"] != "Pass" for c in checks)
                for s in ("blocking", "advisory")
            },
        }
    )


def validate(pack: dict) -> dict:
    """Run positive, contradictory and uncertainty fixtures for every configured operator."""
    try:
        config = Pack.model_validate(pack)
    except ValidationError as exc:
        messages = [
            (".".join(map(str, err["loc"])) or "pack") + " — " + err["msg"]
            for err in exc.errors(include_input=False, include_context=False)
        ]
        return {"valid": False, "errors": messages, "fixtures": []}

    fixtures = []
    for rule in config.rules:
        cases = DEFINITIONS[rule.operator]["cases"]
        units = {"mrp": "INR", "net_quantity": "g"}
        threshold = config.threshold if rule.threshold is None else rule.threshold
        for name in rule.tests:
            values, expected = cases.get(
                name, (next(iter(cases.values()))[0], "Unverified")
            )
            inputs = [
                {
                    "key": key,
                    "value": value,
                    "unit": units.get(key, ""),
                    "confidence": 1.0,
                    "region_ids": [key],
                    "raw": value,
                    "source": "ocr",
                    "issue": "",
                }
                for key, value in zip(rule.inputs, values, strict=True)
            ]
            index = {key: {"id": key} for key in rule.inputs}
            if name == "Missing input":
                inputs.pop()
            if name == "Missing evidence":
                index.clear()
            if name == "Unknown confidence":
                inputs[0]["confidence"] = None
            result = _check(rule, threshold, inputs, index, "Operator fixture", False)
            actual = result["outcome"]
            passed = actual == expected and (
                actual == "Unverified" or bool(result["region_ids"])
            )
            fixtures.append(
                {
                    "name": f"{rule.id} · {name}",
                    "expected": expected,
                    "actual": actual,
                    "passed": passed,
                }
            )
    errors = [f"Fixture failed for {f['name']}." for f in fixtures if not f["passed"]]
    return {"valid": not errors, "errors": errors, "fixtures": fixtures}
