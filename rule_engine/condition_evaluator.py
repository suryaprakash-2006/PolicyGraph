"""Deterministic atomic condition evaluator for Module 6.

Evaluates individual `RuleCondition` objects strictly against caller-supplied
`CaseInformation`. Missing patient facts yield `INSUFFICIENT_INFORMATION`
(`TruthValue.UNKNOWN`), never `NOT_SATISFIED`. Clinically distinct concepts
(e.g., Hypertension vs Hypotension, Type 1 vs Type 2 Diabetes, MRI vs MRA) are
never conflated via loose substring matching.
"""

from __future__ import annotations

import re
from typing import Iterable, Optional, Sequence

from rule_engine.rule_schema import (
    CaseInformation,
    CaseMeasurement,
    ConditionEvaluationResult,
    ConditionType,
    EvaluationStatus,
    RuleCondition,
    ThresholdSpec,
    TruthValue,
)
from rule_engine.threshold_evaluator import ThresholdEvaluator


_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

# Conservative metric name aliases for measurement lookup only; unrelated concepts
# remain strictly isolated.
_METRIC_KEY_ALIASES: dict[str, tuple[str, ...]] = {
    "bmi": ("bmi", "body mass index"),
    "body mass index": ("bmi", "body mass index"),
    "hba1c": ("hba1c", "a1c", "hemoglobin a1c"),
    "a1c": ("a1c", "hba1c", "hemoglobin a1c"),
    "hemoglobin a1c": ("hemoglobin a1c", "hba1c", "a1c"),
    "oxygen saturation": ("oxygen saturation", "spo2", "o2 sat"),
    "spo2": ("spo2", "oxygen saturation", "o2 sat"),
    "pain score": ("pain score", "vas", "vas pain score"),
    "age": ("age", "patient age"),
}


def _normalize_text(text: str) -> str:
    return _NON_ALNUM_RE.sub(" ", text.lower()).strip()


_ANATOMICAL_QUALIFIERS = {
    "lumbar",
    "cervical",
    "thoracic",
    "sacral",
    "cardiac",
    "brain",
    "cranial",
    "knee",
    "shoulder",
    "hip",
    "pelvis",
    "abdomen",
    "chest",
    "left",
    "right",
    "bilateral",
}
_NEG_PREFIX_TOKENS = {"no", "not", "without", "non"}


def _exact_phrase_match(target: str, candidate: str) -> bool:
    """Compare clinical terms conservatively without conflating distinct concepts."""
    norm_t = _normalize_text(target)
    norm_c = _normalize_text(candidate)
    if not norm_t or not norm_c:
        return False
    if norm_t == norm_c:
        return True
    tokens_t = norm_t.split()
    tokens_c = norm_c.split()
    # Prevent conflating negated vs unnegated or conflicting anatomical/numeric qualifiers
    if (_NEG_PREFIX_TOKENS & set(tokens_t)) != (_NEG_PREFIX_TOKENS & set(tokens_c)):
        return False
    anat_t = _ANATOMICAL_QUALIFIERS & set(tokens_t)
    anat_c = _ANATOMICAL_QUALIFIERS & set(tokens_c)
    if anat_t and anat_c and anat_t != anat_c:
        return False
    if len(norm_t) >= 2 and all(tok in tokens_c for tok in tokens_t):
        nums_t = [tok for tok in tokens_t if tok.isdigit()]
        nums_c = [tok for tok in tokens_c if tok.isdigit()]
        if nums_t == nums_c:
            return True
    return False


def _match_any_term(
    targets: Sequence[str],
    candidates: Iterable[str],
) -> Optional[str]:
    cleaned_targets = [t for t in targets if t and t.lower() != "not_specified"]
    for candidate in candidates:
        for target in cleaned_targets:
            if _exact_phrase_match(target, candidate):
                return candidate
    return None


class ConditionEvaluator:
    """Evaluates single `RuleCondition` items deterministically against `CaseInformation`."""

    def __init__(
        self,
        threshold_evaluator: Optional[ThresholdEvaluator] = None,
    ) -> None:
        self.threshold_evaluator = threshold_evaluator or ThresholdEvaluator()

    def evaluate(
        self,
        condition: RuleCondition,
        case: CaseInformation,
    ) -> ConditionEvaluationResult:
        """Evaluate a single `RuleCondition` against `CaseInformation`."""
        if condition.uncertain:
            reason = condition.uncertainty_reason or "uncertain_clinical_terminology"
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                required_value=condition.description,
                explanation=(
                    f"Condition '{condition.description}' contains uncertain or ambiguous "
                    f"terminology ({reason}) and requires manual review."
                ),
                requires_manual_review=True,
                review_reasons=[reason],
            )

        ctype = condition.condition_type

        if ctype == ConditionType.AGE_CRITERIA:
            outcome = self._eval_age(condition, case)
        elif ctype == ConditionType.DURATION_REQUIREMENT:
            outcome = self._eval_duration(condition, case)
        elif ctype == ConditionType.NUMERICAL_THRESHOLD:
            outcome = self._eval_numerical_threshold(condition, case)
        elif ctype == ConditionType.CLINICAL_CONDITION:
            outcome = self._eval_list_presence(
                condition,
                supplied_items=case.clinical_conditions,
                field_label="clinical_conditions",
                case=case,
            )
        elif ctype == ConditionType.PROCEDURE_OR_TREATMENT:
            combined_items = list(case.procedures) + list(case.treatments)
            outcome = self._eval_list_presence(
                condition,
                supplied_items=combined_items,
                field_label="procedures_or_treatments",
                case=case,
            )
        elif ctype == ConditionType.PREVIOUS_TREATMENT:
            outcome = self._eval_previous_treatment(condition, case)
        elif ctype == ConditionType.AUTHORIZATION_REQUIREMENT:
            outcome = self._eval_authorization(condition, case)
        elif ctype == ConditionType.DOCUMENTATION_REQUIREMENT:
            outcome = self._eval_documentation(condition, case)
        elif ctype == ConditionType.EXCLUSION_CONDITION:
            outcome = self._eval_exclusion(condition, case)
        elif ctype == ConditionType.PAYMENT_CONDITION:
            outcome = self._eval_payment(condition, case)
        else:
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                required_value=condition.description,
                explanation=f"Unsupported condition type '{ctype}'.",
                requires_manual_review=True,
                review_reasons=["unsupported_condition_type"],
            )

        if condition.negated and outcome.status != EvaluationStatus.REQUIRES_MANUAL_REVIEW:
            return self._apply_condition_negation(outcome)
        return outcome

    def _apply_condition_negation(
        self, outcome: ConditionEvaluationResult
    ) -> ConditionEvaluationResult:
        if outcome.truth_value == TruthValue.UNKNOWN:
            return outcome
        inverted = (
            TruthValue.FALSE
            if outcome.truth_value == TruthValue.TRUE
            else TruthValue.TRUE
        )
        status = (
            EvaluationStatus.SATISFIED
            if inverted == TruthValue.TRUE
            else EvaluationStatus.NOT_SATISFIED
        )
        return outcome.model_copy(
            update={
                "truth_value": inverted,
                "status": status,
                "explanation": f"Negated condition evaluated ({outcome.explanation} -> {status.value}).",
            }
        )

    def _eval_age(
        self, condition: RuleCondition, case: CaseInformation
    ) -> ConditionEvaluationResult:
        spec = condition.threshold
        if spec is None:
            return self._missing_spec_review(condition, "missing_age_threshold_spec")
        if case.age is None:
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.INSUFFICIENT_INFORMATION,
                required_value=spec.raw_expression,
                explanation="Patient age is not supplied in case information.",
                missing_information=["patient_age"],
            )
        measurement = CaseMeasurement(
            value=case.age, unit=case.age_unit, metric_concept="age"
        )
        res = self.threshold_evaluator.evaluate(spec, measurement)
        return ConditionEvaluationResult(
            condition_id=condition.condition_id,
            condition_type=condition.condition_type,
            description=condition.description,
            truth_value=res.truth_value,
            status=res.status,
            actual_value=res.actual_display,
            required_value=res.required_display,
            explanation=res.explanation,
            missing_information=res.missing_information,
            requires_manual_review=res.requires_manual_review,
            review_reasons=list(res.review_reasons or []),
        )

    def _eval_duration(
        self, condition: RuleCondition, case: CaseInformation
    ) -> ConditionEvaluationResult:
        spec = condition.threshold
        if spec is None:
            return self._missing_spec_review(condition, "missing_duration_threshold_spec")

        supplied = self._lookup_duration(condition, spec, case)
        res = self.threshold_evaluator.evaluate(spec, supplied)
        return ConditionEvaluationResult(
            condition_id=condition.condition_id,
            condition_type=condition.condition_type,
            description=condition.description,
            truth_value=res.truth_value,
            status=res.status,
            actual_value=res.actual_display,
            required_value=res.required_display,
            explanation=res.explanation,
            missing_information=res.missing_information,
            requires_manual_review=res.requires_manual_review,
            review_reasons=list(res.review_reasons or []),
        )

    def _eval_numerical_threshold(
        self, condition: RuleCondition, case: CaseInformation
    ) -> ConditionEvaluationResult:
        spec = condition.threshold
        if spec is None:
            return self._missing_spec_review(condition, "missing_threshold_spec")

        if spec.is_age:
            return self._eval_age(condition, case)
        if spec.is_duration:
            return self._eval_duration(condition, case)

        supplied = self._lookup_measurement(spec, case)
        res = self.threshold_evaluator.evaluate(spec, supplied)
        return ConditionEvaluationResult(
            condition_id=condition.condition_id,
            condition_type=condition.condition_type,
            description=condition.description,
            truth_value=res.truth_value,
            status=res.status,
            actual_value=res.actual_display,
            required_value=res.required_display,
            explanation=res.explanation,
            missing_information=res.missing_information,
            requires_manual_review=res.requires_manual_review,
            review_reasons=list(res.review_reasons or []),
        )

    def _eval_list_presence(
        self,
        condition: RuleCondition,
        supplied_items: Sequence[str],
        field_label: str,
        case: CaseInformation,
    ) -> ConditionEvaluationResult:
        targets = self._candidate_targets(condition)
        if not targets:
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                required_value=condition.description,
                explanation=(
                    f"Condition '{condition.description}' lacks target clinical terms "
                    "for deterministic comparison."
                ),
                requires_manual_review=True,
                review_reasons=["missing_condition_target_terms"],
            )

        absent_items = [
            str(x) for x in (case.attributes.get("absent_conditions") or [])
        ]
        absent_hit = _match_any_term(targets, absent_items)
        if absent_hit is not None:
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.FALSE,
                status=EvaluationStatus.NOT_SATISFIED,
                actual_value=f"absent:{absent_hit}",
                required_value=", ".join(targets),
                explanation=f"Condition '{targets[0]}' is explicitly marked absent ('{absent_hit}').",
            )

        if not supplied_items:
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.INSUFFICIENT_INFORMATION,
                required_value=", ".join(targets),
                explanation=(
                    f"Case information does not provide '{field_label}' to verify '{targets[0]}'."
                ),
                missing_information=[field_label],
            )

        matched = _match_any_term(targets, supplied_items)
        if matched is not None:
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.TRUE,
                status=EvaluationStatus.SATISFIED,
                actual_value=matched,
                required_value=", ".join(targets),
                explanation=f"Supplied case entry '{matched}' matches required '{targets[0]}'.",
            )

        return ConditionEvaluationResult(
            condition_id=condition.condition_id,
            condition_type=condition.condition_type,
            description=condition.description,
            truth_value=TruthValue.FALSE,
            status=EvaluationStatus.NOT_SATISFIED,
            actual_value=", ".join(supplied_items),
            required_value=", ".join(targets),
            explanation=(
                f"Supplied {field_label} ({', '.join(supplied_items)}) do not match "
                f"required '{targets[0]}'."
            ),
        )

    def _eval_previous_treatment(
        self, condition: RuleCondition, case: CaseInformation
    ) -> ConditionEvaluationResult:
        all_prior = list(case.previous_treatments) + list(case.treatment_durations.keys())
        targets = self._candidate_targets(condition)
        if not all_prior and case.symptom_duration is None:
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.INSUFFICIENT_INFORMATION,
                required_value=condition.description,
                explanation="Case information does not include previous treatments or durations.",
                missing_information=["previous_treatments"],
            )

        matched_prior = (
            _match_any_term(targets, all_prior) if targets else (all_prior[0] if all_prior else None)
        )
        if matched_prior is None:
            if not case.previous_treatments:
                return ConditionEvaluationResult(
                    condition_id=condition.condition_id,
                    condition_type=condition.condition_type,
                    description=condition.description,
                    truth_value=TruthValue.UNKNOWN,
                    status=EvaluationStatus.INSUFFICIENT_INFORMATION,
                    required_value=", ".join(targets) or condition.description,
                    explanation="Previous treatments were not supplied for target comparison.",
                    missing_information=["previous_treatments"],
                )
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.FALSE,
                status=EvaluationStatus.NOT_SATISFIED,
                actual_value=", ".join(case.previous_treatments),
                required_value=", ".join(targets) or condition.description,
                explanation=(
                    f"Supplied previous treatments ({', '.join(case.previous_treatments)}) "
                    f"do not match required '{', '.join(targets)}'."
                ),
            )

        if condition.threshold is not None:
            supplied_dur = self._lookup_duration(condition, condition.threshold, case)
            res = self.threshold_evaluator.evaluate(condition.threshold, supplied_dur)
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=res.truth_value,
                status=res.status,
                actual_value=res.actual_display or matched_prior,
                required_value=res.required_display,
                explanation=res.explanation,
                missing_information=res.missing_information,
                requires_manual_review=res.requires_manual_review,
                review_reasons=list(res.review_reasons or []),
            )

        return ConditionEvaluationResult(
            condition_id=condition.condition_id,
            condition_type=condition.condition_type,
            description=condition.description,
            truth_value=TruthValue.TRUE,
            status=EvaluationStatus.SATISFIED,
            actual_value=matched_prior,
            required_value=", ".join(targets) or condition.description,
            explanation=f"Previous treatment requirement satisfied by '{matched_prior}'.",
        )

    def _eval_authorization(
        self, condition: RuleCondition, case: CaseInformation
    ) -> ConditionEvaluationResult:
        if case.prior_authorization_obtained is None:
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.INSUFFICIENT_INFORMATION,
                required_value=condition.required_value or "prior_authorization_obtained=True",
                explanation="Case information does not specify whether prior authorization was obtained.",
                missing_information=["prior_authorization_obtained"],
            )
        if case.prior_authorization_obtained:
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.TRUE,
                status=EvaluationStatus.SATISFIED,
                actual_value="prior_authorization_obtained=True",
                required_value=condition.required_value or "prior_authorization_obtained=True",
                explanation="Prior authorization requirement is satisfied.",
            )
        return ConditionEvaluationResult(
            condition_id=condition.condition_id,
            condition_type=condition.condition_type,
            description=condition.description,
            truth_value=TruthValue.FALSE,
            status=EvaluationStatus.NOT_SATISFIED,
            actual_value="prior_authorization_obtained=False",
            required_value=condition.required_value or "prior_authorization_obtained=True",
            explanation="Prior authorization has not been obtained.",
        )

    def _eval_documentation(
        self, condition: RuleCondition, case: CaseInformation
    ) -> ConditionEvaluationResult:
        targets = self._candidate_targets(condition)
        if not case.documentation_provided:
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.INSUFFICIENT_INFORMATION,
                required_value=", ".join(targets) or condition.description,
                explanation="No documentation entries were provided in case information.",
                missing_information=["documentation_provided"],
            )
        if not targets:
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                actual_value=", ".join(case.documentation_provided),
                required_value=condition.description,
                explanation="Required documentation types are not specified structurally for matching.",
                requires_manual_review=True,
                review_reasons=["unspecified_documentation_requirements"],
            )
        matched = _match_any_term(targets, case.documentation_provided)
        if matched is not None:
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.TRUE,
                status=EvaluationStatus.SATISFIED,
                actual_value=matched,
                required_value=", ".join(targets),
                explanation=f"Provided documentation '{matched}' satisfies requirement.",
            )
        return ConditionEvaluationResult(
            condition_id=condition.condition_id,
            condition_type=condition.condition_type,
            description=condition.description,
            truth_value=TruthValue.FALSE,
            status=EvaluationStatus.NOT_SATISFIED,
            actual_value=", ".join(case.documentation_provided),
            required_value=", ".join(targets),
            explanation=(
                f"Provided documentation ({', '.join(case.documentation_provided)}) "
                f"does not include '{targets[0]}'."
            ),
        )

    def _eval_exclusion(
        self, condition: RuleCondition, case: CaseInformation
    ) -> ConditionEvaluationResult:
        targets = self._candidate_targets(condition)
        all_case_facts = (
            list(case.exclusions_present)
            + list(case.clinical_conditions)
            + list(case.procedures)
            + list(case.treatments)
        )
        if not targets:
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                required_value=f"no {condition.description}",
                explanation="Exclusion rule lacks structured excluded factor for automated matching.",
                requires_manual_review=True,
                review_reasons=["unstructured_exclusion_condition"],
            )

        matched = _match_any_term(targets, all_case_facts)
        if matched is not None:
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.FALSE,
                status=EvaluationStatus.NOT_SATISFIED,
                actual_value=matched,
                required_value=f"not ({', '.join(targets)})",
                explanation=f"Exclusion triggered: case presents excluded factor '{matched}'.",
            )

        exclusion_checked = bool(case.attributes.get("checked_exclusions", False))
        if not case.exclusions_present and not exclusion_checked and not (
            case.clinical_conditions or case.procedures or case.treatments
        ):
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.INSUFFICIENT_INFORMATION,
                required_value=f"absence of {targets[0]}",
                explanation=(
                    f"Case information does not report exclusion or clinical status for '{targets[0]}'."
                ),
                missing_information=[f"exclusion_status:{targets[0]}"],
            )

        return ConditionEvaluationResult(
            condition_id=condition.condition_id,
            condition_type=condition.condition_type,
            description=condition.description,
            truth_value=TruthValue.TRUE,
            status=EvaluationStatus.SATISFIED,
            actual_value="no_matching_exclusion_reported",
            required_value=f"not ({', '.join(targets)})",
            explanation=f"No case facts match exclusion '{targets[0]}'.",
        )

    def _eval_payment(
        self, condition: RuleCondition, case: CaseInformation
    ) -> ConditionEvaluationResult:
        if condition.threshold is not None:
            if case.service_frequency_count is not None:
                res = self.threshold_evaluator.evaluate(
                    condition.threshold,
                    CaseMeasurement(
                        value=case.service_frequency_count,
                        unit=condition.threshold.unit,
                        metric_concept=condition.threshold.metric_concept,
                    ),
                )
                return ConditionEvaluationResult(
                    condition_id=condition.condition_id,
                    condition_type=condition.condition_type,
                    description=condition.description,
                    truth_value=res.truth_value,
                    status=res.status,
                    actual_value=res.actual_display,
                    required_value=res.required_display,
                    explanation=res.explanation,
                    missing_information=res.missing_information,
                    requires_manual_review=res.requires_manual_review,
                    review_reasons=list(res.review_reasons or []),
                )
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.INSUFFICIENT_INFORMATION,
                required_value=condition.threshold.raw_expression,
                explanation="Case information does not supply service frequency count.",
                missing_information=["service_frequency_count"],
            )

        if condition.code_hints:
            if not case.billing_codes:
                return ConditionEvaluationResult(
                    condition_id=condition.condition_id,
                    condition_type=condition.condition_type,
                    description=condition.description,
                    truth_value=TruthValue.UNKNOWN,
                    status=EvaluationStatus.INSUFFICIENT_INFORMATION,
                    required_value=", ".join(condition.code_hints),
                    explanation="Case information does not provide billing_codes.",
                    missing_information=["billing_codes"],
                )
            norm_case_codes = {c.strip().upper() for c in case.billing_codes}
            norm_req_codes = {c.strip().upper() for c in condition.code_hints}
            matched = sorted(norm_case_codes & norm_req_codes)
            if matched:
                return ConditionEvaluationResult(
                    condition_id=condition.condition_id,
                    condition_type=condition.condition_type,
                    description=condition.description,
                    truth_value=TruthValue.TRUE,
                    status=EvaluationStatus.SATISFIED,
                    actual_value=", ".join(matched),
                    required_value=", ".join(condition.code_hints),
                    explanation=f"Billing code requirement satisfied by {matched}.",
                )
            return ConditionEvaluationResult(
                condition_id=condition.condition_id,
                condition_type=condition.condition_type,
                description=condition.description,
                truth_value=TruthValue.FALSE,
                status=EvaluationStatus.NOT_SATISFIED,
                actual_value=", ".join(case.billing_codes),
                required_value=", ".join(condition.code_hints),
                explanation="Supplied billing codes do not match required policy codes.",
            )

        return ConditionEvaluationResult(
            condition_id=condition.condition_id,
            condition_type=condition.condition_type,
            description=condition.description,
            truth_value=TruthValue.UNKNOWN,
            status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
            required_value=condition.description,
            explanation=(
                f"Payment condition '{condition.description}' is non-quantitative and "
                "requires manual administrative review."
            ),
            requires_manual_review=True,
            review_reasons=["qualitative_payment_condition"],
        )

    def _lookup_measurement(
        self, spec: ThresholdSpec, case: CaseInformation
    ) -> Optional[object]:
        candidates: list[str] = []
        if spec.metric_concept:
            low_c = spec.metric_concept.strip().lower()
            candidates.append(low_c)
            candidates.extend(_METRIC_KEY_ALIASES.get(low_c, ()))
        low_name = spec.metric_name.strip().lower()
        candidates.append(low_name)
        candidates.extend(_METRIC_KEY_ALIASES.get(low_name, ()))

        normalized_case_map = {
            _normalize_text(k): v for k, v in case.measurements.items()
        }
        for key in candidates:
            norm_key = _normalize_text(key)
            if norm_key in normalized_case_map:
                supplied = normalized_case_map[norm_key]
                # Enforce metric_concept safety if CaseMeasurement states a different concept
                if (
                    isinstance(supplied, CaseMeasurement)
                    and supplied.metric_concept
                    and spec.metric_concept
                    and _normalize_text(supplied.metric_concept) != _normalize_text(spec.metric_concept)
                ):
                    continue
                return supplied
        return None

    def _lookup_duration(
        self,
        condition: RuleCondition,
        spec: ThresholdSpec,
        case: CaseInformation,
    ) -> Optional[object]:
        desc_low = condition.description.lower()
        if "symptom" in desc_low and case.symptom_duration is not None:
            return case.symptom_duration

        targets = [
            _normalize_text(t)
            for t in (
                [spec.metric_name, spec.metric_concept or ""]
                + list(condition.target_terms)
            )
            if t and t.lower() != "not_specified"
        ]
        norm_durations = {
            _normalize_text(k): v for k, v in case.treatment_durations.items()
        }
        for t in targets:
            if t in norm_durations:
                return norm_durations[t]

        # Generic treatment-duration lookup when spec metric_name is generic ("duration", "treatment_duration")
        if _normalize_text(spec.metric_name) in {
            "duration",
            "treatment duration",
            "conservative treatment",
            "conservative management",
            "conservative therapy",
        }:
            for generic_key in (
                "conservative treatment",
                "conservative management",
                "conservative therapy",
                "physical therapy",
                "duration",
                "treatment duration",
            ):
                if generic_key in norm_durations:
                    return norm_durations[generic_key]
            if len(norm_durations) == 1 and "symptom" not in desc_low:
                return next(iter(norm_durations.values()))

        # Fallback: check measurements dict under the explicit duration key
        return self._lookup_measurement(spec, case)

    @staticmethod
    def _candidate_targets(condition: RuleCondition) -> list[str]:
        terms = list(condition.target_terms)
        terms.extend(condition.target_concept_ids)
        # Preserve non-empty unique entries in order
        return list(dict.fromkeys(t for t in terms if t and t.lower() != "not_specified"))

    @staticmethod
    def _missing_spec_review(
        condition: RuleCondition, reason: str
    ) -> ConditionEvaluationResult:
        return ConditionEvaluationResult(
            condition_id=condition.condition_id,
            condition_type=condition.condition_type,
            description=condition.description,
            truth_value=TruthValue.UNKNOWN,
            status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
            required_value=condition.description,
            explanation=f"Condition '{condition.description}' lacks a structured threshold specification.",
            requires_manual_review=True,
            review_reasons=[reason],
        )
