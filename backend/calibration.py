"""OCR confidence scoring policy and calibration metrics.

OCR confidence is strictly separate from legal compliance outcomes.
Do NOT modify DEFAULT_THRESHOLD solely to improve benchmark scores.
"""

from __future__ import annotations

from dataclasses import dataclass, field

DEFAULT_THRESHOLD = 0.85
MIN_CALIBRATION_SAMPLES = 30


@dataclass(frozen=True)
class FieldThresholdPolicy:
    """Per-field minimum confidence policy (defaults to 0.85 everywhere)."""

    default: float = DEFAULT_THRESHOLD
    overrides: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not 0.0 <= self.default <= 1.0:
            raise ValueError("default threshold must lie in [0.0, 1.0].")
        for key, value in self.overrides.items():
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"threshold for '{key}' must lie in [0.0, 1.0].")

    def threshold_for(self, key: str) -> float:
        return self.overrides.get(key, self.default)


def score_field_reliability(
    extracted: dict,
    *,
    policy: FieldThresholdPolicy | None = None,
    quality: dict | None = None,
    cross_image_agree: bool | None = None,
    cross_engine_agree: bool | None = None,
) -> dict:
    """Explain field reliability components without conflating OCR with legal approval."""
    policy = policy or FieldThresholdPolicy()
    key = extracted.get("key", "")
    threshold = policy.threshold_for(key)
    ocr_conf = extracted.get("confidence")
    issue = (extracted.get("issue") or "").strip()
    parse_valid = bool(extracted.get("value")) and not issue
    quality_score = (quality or {}).get("quality_score")

    reasons: list[str] = []
    if ocr_conf is None:
        reasons.append("ocr_confidence_unavailable")
    elif ocr_conf < threshold:
        reasons.append(f"ocr_confidence_below_{threshold:g}")
    if issue:
        reasons.append("parser_or_conflict_issue")
    if quality_score is not None and quality_score < 0.7:
        reasons.append("low_image_quality")
    if cross_image_agree is False:
        reasons.append("cross_image_disagreement")
    if cross_engine_agree is False:
        reasons.append("cross_engine_disagreement")

    meets_threshold = (
        ocr_conf is not None
        and ocr_conf >= threshold
        and parse_valid
        and cross_image_agree is not False
        and cross_engine_agree is not False
    )

    return {
        "key": key,
        "threshold": threshold,
        "ocr_confidence": ocr_conf,
        "quality_score": quality_score,
        "parse_valid": parse_valid,
        "unit_valid": bool(extracted.get("unit")) if key in ("net_quantity", "unit_price") else None,
        "date_valid": bool(extracted.get("value")) if key in ("manufacture_date", "packing_date", "import_date", "use_by", "best_before") else None,
        "cross_image_agree": cross_image_agree,
        "cross_engine_agree": cross_engine_agree,
        "uncertainty_reasons": reasons,
        "meets_threshold": meets_threshold,
    }


def _levenshtein(seq_a: list | str, seq_b: list | str) -> int:
    if seq_a == seq_b:
        return 0
    if not seq_a:
        return len(seq_b)
    if not seq_b:
        return len(seq_a)
    prev = list(range(len(seq_b) + 1))
    for i, a in enumerate(seq_a, 1):
        curr = [i] + [0] * len(seq_b)
        for j, b in enumerate(seq_b, 1):
            cost = 0 if a == b else 1
            curr[j] = min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[-1]


def character_error_rate(reference: str, hypothesis: str) -> float:
    """Compute CER = edit_distance(ref, hyp) / len(ref). Returns 0.0 if both empty."""
    if not reference:
        return 0.0 if not hypothesis else 1.0
    return _levenshtein(reference, hypothesis) / len(reference)


def word_error_rate(reference: str, hypothesis: str) -> float:
    """Compute WER = word_edit_distance(ref, hyp) / len(ref_words)."""
    ref_words = reference.split()
    hyp_words = hypothesis.split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0
    return _levenshtein(ref_words, hyp_words) / len(ref_words)


def evaluate_predictions(records: list[dict], *, bins: int = 10) -> dict:
    """Compute extraction and calibration metrics from labelled ground-truth records.

    Each record expects:
      - expected: bool (ground-truth field present) OR expected_value: str
      - predicted_value: str
      - confidence: float | None
      - status: "PASS" | "FAIL" | "WARNING" | "UNVERIFIED"
      - outcome_correct: bool | None (optional, for false_pass/false_fail)
    """
    n = len(records)
    if n == 0:
        return {
            "n_samples": 0,
            "calibrated": False,
            "calibration_note": "No labelled samples supplied.",
            "exact_match": None,
            "precision": None,
            "recall": None,
            "f1": None,
            "false_pass_rate": None,
            "false_fail_rate": None,
            "unverified_rate": None,
            "coverage": None,
            "ece": None,
        }

    tp = fp = fn = exact = unverified = false_pass = false_fail = decided = 0
    conf_pairs: list[tuple[float, float]] = []

    for rec in records:
        exp = (rec.get("expected_value") or "").strip()
        pred = (rec.get("predicted_value") or "").strip()
        status = (rec.get("status") or "UNVERIFIED").upper()
        conf = rec.get("confidence")

        is_match = exp == pred and exp != ""
        if exp == pred:
            exact += 1
        if pred and status != "UNVERIFIED":
            decided += 1
            if is_match:
                tp += 1
            else:
                fp += 1
                if exp:
                    fn += 1  # Wrong value also missed the expected value.
        elif exp:
            fn += 1

        if status == "UNVERIFIED":
            unverified += 1
        if status == "PASS" and rec.get("outcome_correct") is False:
            false_pass += 1
        if status == "FAIL" and rec.get("outcome_correct") is False:
            false_fail += 1
        if conf is not None:
            conf_pairs.append((float(conf), 1.0 if is_match else 0.0))

    precision = tp / (tp + fp) if (tp + fp) else None
    recall = tp / (tp + fn) if (tp + fn) else None
    f1 = (
        (2 * precision * recall) / (precision + recall)
        if precision is not None and recall is not None and (precision + recall) > 0
        else None
    )

    ece = None
    calibrated = False
    note = f"Insufficient samples ({n} < {MIN_CALIBRATION_SAMPLES}) to claim calibrated confidence."
    if len(conf_pairs) >= MIN_CALIBRATION_SAMPLES:
        ece_sum = 0.0
        for b in range(bins):
            lo, hi = b / bins, (b + 1) / bins
            bucket = [
                pair
                for pair in conf_pairs
                if (lo <= pair[0] < hi) or (b == bins - 1 and pair[0] == 1.0)
            ]
            if not bucket:
                continue
            avg_conf = sum(p[0] for p in bucket) / len(bucket)
            avg_acc = sum(p[1] for p in bucket) / len(bucket)
            ece_sum += (len(bucket) / len(conf_pairs)) * abs(avg_conf - avg_acc)
        ece = round(ece_sum, 4)
        calibrated = True
        note = "ECE computed on supplied labelled split; re-validate on held-out real commercial photos."

    def _r(v):
        return round(v, 4) if v is not None else None

    return {
        "n_samples": n,
        "calibrated": calibrated,
        "calibration_note": note,
        "exact_match": _r(exact / n),
        "precision": _r(precision),
        "recall": _r(recall),
        "f1": _r(f1),
        "false_pass_rate": _r(false_pass / n),
        "false_fail_rate": _r(false_fail / n),
        "unverified_rate": _r(unverified / n),
        "coverage": _r(decided / n),
        "ece": ece,
    }
