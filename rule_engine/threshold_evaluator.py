"""Deterministic threshold, range, age, and duration evaluator for Module 6."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Union

from rule_engine.rule_schema import (
    CaseMeasurement,
    EvaluationStatus,
    ThresholdSpec,
    TruthValue,
)
from schemas.policy_schema import NOT_SPECIFIED

_DURATION_STR_RE = re.compile(
    r"^(?P<val>[+-]?\d+(?:\.\d+)?)\s*(?P<unit>[a-zA-Z/%^0-9]+)?$"
)

# Strictly exact, lossless unit conversions only.
_EXACT_TIME_IN_DAYS: dict[str, float] = {
    "day": 1.0,
    "days": 1.0,
    "week": 7.0,
    "weeks": 7.0,
}
_EXACT_LONG_TIME_IN_MONTHS: dict[str, float] = {
    "month": 1.0,
    "months": 1.0,
    "year": 12.0,
    "years": 12.0,
}
_UNIT_SYNONYMS: dict[str, str] = {
    "kg/m^2": "kg/m2",
    "kg/m2": "kg/m2",
    "%": "%",
    "percent": "%",
    "mg/dl": "mg/dl",
    "mmhg": "mmhg",
    "point": "points",
    "points": "points",
    "vas": "points",
    "day": "days",
    "days": "days",
    "week": "weeks",
    "weeks": "weeks",
    "month": "months",
    "months": "months",
    "year": "years",
    "years": "years",
}


@dataclass(frozen=True)
class ThresholdEvaluationOutcome:
    """Result of comparing a supplied value against a `ThresholdSpec`."""

    truth_value: TruthValue
    status: EvaluationStatus
    actual_display: Optional[str]
    required_display: str
    explanation: str
    missing_information: list[str]
    requires_manual_review: bool = False
    review_reasons: list[str] | None = None


def _canonical_unit(unit: Optional[str]) -> str:
    if not unit or unit == NOT_SPECIFIED:
        return NOT_SPECIFIED
    low = unit.strip().lower()
    return _UNIT_SYNONYMS.get(low, low)


def _parse_numeric_and_unit(
    supplied: Union[CaseMeasurement, float, int, str],
) -> tuple[Optional[float], str]:
    if isinstance(supplied, CaseMeasurement):
        raw_val = supplied.value
        raw_unit = _canonical_unit(supplied.unit)
    else:
        raw_val = supplied
        raw_unit = NOT_SPECIFIED

    if isinstance(raw_val, (int, float)) and not isinstance(raw_val, bool):
        return float(raw_val), raw_unit

    if isinstance(raw_val, str):
        stripped = raw_val.strip()
        m = _DURATION_STR_RE.match(stripped)
        if m:
            num = float(m.group("val"))
            parsed_unit = _canonical_unit(m.group("unit")) if m.group("unit") else NOT_SPECIFIED
            unit = raw_unit if raw_unit != NOT_SPECIFIED else parsed_unit
            return num, unit
        try:
            return float(stripped), raw_unit
        except ValueError:
            return None, raw_unit

    return None, raw_unit


def _convert_if_supported(
    actual_val: float,
    actual_unit: str,
    required_unit: str,
    metric_concept: Optional[str] = None,
) -> tuple[Optional[float], Optional[float], Optional[str]]:
    """Convert only across exact, lossless unit pairs; return error reason otherwise."""
    c_act = _canonical_unit(actual_unit)
    c_req = _canonical_unit(required_unit)

    if c_req == NOT_SPECIFIED:
        if c_act == NOT_SPECIFIED:
            return actual_val, None, None
        # Allow standard BMI unit when rule states BMI without repeating unit;
        # flag other unrequested units conservatively.
        norm_metric = (metric_concept or "").strip().lower()
        if norm_metric in {"bmi", "body_mass_index", "body mass index"} and c_act == "kg/m2":
            return actual_val, None, None
        return (
            None,
            None,
            f"Rule does not specify a unit to validate against supplied unit '{actual_unit}'.",
        )

    if c_act == NOT_SPECIFIED:
        return (
            None,
            None,
            f"Supplied value is missing required unit '{required_unit}'.",
        )

    if c_act == c_req:
        return actual_val, None, None

    if c_act in _EXACT_TIME_IN_DAYS and c_req in _EXACT_TIME_IN_DAYS:
        converted = (actual_val * _EXACT_TIME_IN_DAYS[c_act]) / _EXACT_TIME_IN_DAYS[c_req]
        return converted, None, None

    if c_act in _EXACT_LONG_TIME_IN_MONTHS and c_req in _EXACT_LONG_TIME_IN_MONTHS:
        converted = (
            actual_val * _EXACT_LONG_TIME_IN_MONTHS[c_act]
        ) / _EXACT_LONG_TIME_IN_MONTHS[c_req]
        return converted, None, None

    return (
        None,
        None,
        f"Incompatible units: supplied '{actual_unit}', required '{required_unit}'.",
    )


class ThresholdEvaluator:
    """Deterministically evaluates numeric thresholds, ranges, ages, and durations."""

    def evaluate(
        self,
        spec: ThresholdSpec,
        supplied: Optional[Union[CaseMeasurement, float, int, str]],
    ) -> ThresholdEvaluationOutcome:
        required_display = spec.raw_expression
        if supplied is None:
            label = spec.metric_concept or spec.metric_name
            return ThresholdEvaluationOutcome(
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.INSUFFICIENT_INFORMATION,
                actual_display=None,
                required_display=required_display,
                explanation=f"Missing required measurement/duration for '{label}'.",
                missing_information=[f"Missing value for '{label}' (requires {required_display})."],
            )

        actual_val, actual_unit = _parse_numeric_and_unit(supplied)
        if actual_val is None:
            return ThresholdEvaluationOutcome(
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                actual_display=str(supplied),
                required_display=required_display,
                explanation=f"Supplied value {supplied!r} is not a valid numeric quantity.",
                missing_information=[],
                requires_manual_review=True,
                review_reasons=[f"Non-numeric measurement supplied for '{spec.metric_name}'."],
            )

        actual_display = (
            f"{actual_val:g} {actual_unit}" if actual_unit != NOT_SPECIFIED else f"{actual_val:g}"
        )

        # Parse required threshold numeric value(s)
        try:
            if "/" in spec.value:
                n, d = spec.value.split("/", 1)
                req_val = float(n) / float(d)
            else:
                req_val = float(spec.value)
        except ValueError:
            return ThresholdEvaluationOutcome(
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                actual_display=actual_display,
                required_display=required_display,
                explanation=f"Threshold value '{spec.value}' cannot be parsed numerically.",
                missing_information=[],
                requires_manual_review=True,
                review_reasons=[f"Unparseable threshold value '{spec.value}'."],
            )

        req_max: Optional[float] = None
        if spec.operator in ("between", "range"):
            if spec.max_value is None:
                return ThresholdEvaluationOutcome(
                    truth_value=TruthValue.UNKNOWN,
                    status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                    actual_display=actual_display,
                    required_display=required_display,
                    explanation="Range threshold is missing upper bound.",
                    missing_information=[],
                    requires_manual_review=True,
                    review_reasons=["Incomplete range threshold in policy rule."],
                )
            try:
                req_max = float(spec.max_value)
                if req_val > req_max:
                    return ThresholdEvaluationOutcome(
                        truth_value=TruthValue.UNKNOWN,
                        status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                        actual_display=actual_display,
                        required_display=required_display,
                        explanation=f"Inverted range threshold: lower bound {req_val:g} exceeds upper bound {req_max:g}.",
                        missing_information=[],
                        requires_manual_review=True,
                        review_reasons=["Inverted range bounds in policy rule."],
                    )
            except ValueError:
                return ThresholdEvaluationOutcome(
                    truth_value=TruthValue.UNKNOWN,
                    status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                    actual_display=actual_display,
                    required_display=required_display,
                    explanation=f"Invalid range upper bound '{spec.max_value}'.",
                    missing_information=[],
                    requires_manual_review=True,
                    review_reasons=[f"Invalid range upper bound '{spec.max_value}'."],
                )

        if spec.operator == "not_specified":
            return ThresholdEvaluationOutcome(
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                actual_display=actual_display,
                required_display=required_display,
                explanation="Threshold comparison operator is not specified in policy rule.",
                missing_information=[],
                requires_manual_review=True,
                review_reasons=["Comparison operator missing in policy threshold."],
            )

        converted_actual, _, unit_err = _convert_if_supported(
            actual_val=actual_val,
            actual_unit=actual_unit,
            required_unit=spec.unit,
            metric_concept=spec.metric_concept or spec.metric_name,
        )
        if unit_err is not None or converted_actual is None:
            return ThresholdEvaluationOutcome(
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                actual_display=actual_display,
                required_display=required_display,
                explanation=unit_err or "Unit comparison failed.",
                missing_information=(
                    [f"Unit needed for '{spec.metric_name}' ({spec.unit})."]
                    if actual_unit == NOT_SPECIFIED
                    else []
                ),
                requires_manual_review=True,
                review_reasons=[unit_err or "Incompatible measurement units."],
            )

        passed = self._compare(converted_actual, spec.operator, req_val, req_max)
        if passed:
            return ThresholdEvaluationOutcome(
                truth_value=TruthValue.TRUE,
                status=EvaluationStatus.SATISFIED,
                actual_display=actual_display,
                required_display=required_display,
                explanation=(
                    f"Supplied '{spec.metric_name}' ({actual_display}) satisfies "
                    f"required threshold ({required_display})."
                ),
                missing_information=[],
            )
        return ThresholdEvaluationOutcome(
            truth_value=TruthValue.FALSE,
            status=EvaluationStatus.NOT_SATISFIED,
            actual_display=actual_display,
            required_display=required_display,
            explanation=(
                f"Supplied '{spec.metric_name}' ({actual_display}) does not satisfy "
                f"required threshold ({required_display})."
            ),
            missing_information=[],
        )

    @staticmethod
    def _compare(
        actual: float,
        operator: str,
        target: float,
        target_max: Optional[float] = None,
    ) -> bool:
        eps = 1e-9
        if operator == ">":
            return actual > target + eps
        if operator == ">=":
            return actual >= target - eps
        if operator == "<":
            return actual < target - eps
        if operator == "<=":
            return actual <= target + eps
        if operator == "=":
            return abs(actual - target) <= eps
        if operator == "!=":
            return abs(actual - target) > eps
        if operator in ("between", "range") and target_max is not None:
            return (target - eps) <= actual <= (target_max + eps)
        return False
