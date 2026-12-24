"""Deterministic three-valued (Kleene) logical evaluator for Module 6.

Evaluates `LogicalOperator` (`AND`, `OR`, `NOT`, `SINGLE`, `UNKNOWN`) and recursive
`LogicalExpression` trees over `ConditionEvaluationResult` leaves without guessing
unspecified operators or treating missing information (`UNKNOWN`) as `FALSE`.
"""

from __future__ import annotations

from typing import Optional, Sequence

from pydantic import BaseModel, Field

from rule_engine.rule_schema import (
    ConditionEvaluationResult,
    EvaluationStatus,
    LogicalExpression,
    LogicalOperator,
    PolicyRule,
    TruthValue,
)


class LogicalEvaluationOutcome(BaseModel):
    """Combined logical truth value and `EvaluationStatus` for a rule expression."""

    truth_value: TruthValue
    status: EvaluationStatus
    explanation: str
    requires_manual_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)


class LogicalEvaluator:
    """Deterministic Kleene three-valued logic evaluator."""

    @staticmethod
    def combine_and(values: Sequence[TruthValue]) -> TruthValue:
        """Evaluate Kleene conjunction (`FALSE` dominates, then `UNKNOWN`)."""
        if not values:
            return TruthValue.UNKNOWN
        if any(v == TruthValue.FALSE for v in values):
            return TruthValue.FALSE
        if any(v == TruthValue.UNKNOWN for v in values):
            return TruthValue.UNKNOWN
        return TruthValue.TRUE

    @staticmethod
    def combine_or(values: Sequence[TruthValue]) -> TruthValue:
        """Evaluate Kleene disjunction (`TRUE` dominates, then `UNKNOWN`)."""
        if not values:
            return TruthValue.UNKNOWN
        if any(v == TruthValue.TRUE for v in values):
            return TruthValue.TRUE
        if any(v == TruthValue.UNKNOWN for v in values):
            return TruthValue.UNKNOWN
        return TruthValue.FALSE

    @staticmethod
    def negate(value: TruthValue) -> TruthValue:
        """Evaluate Kleene negation (`NOT UNKNOWN = UNKNOWN`)."""
        if value == TruthValue.TRUE:
            return TruthValue.FALSE
        if value == TruthValue.FALSE:
            return TruthValue.TRUE
        return TruthValue.UNKNOWN

    def evaluate_rule(
        self,
        rule: PolicyRule,
        condition_results: Sequence[ConditionEvaluationResult],
    ) -> LogicalEvaluationOutcome:
        """Evaluate a `PolicyRule`'s expression or flat condition list."""
        result_map = {item.condition_id: item for item in condition_results}

        if not condition_results:
            return LogicalEvaluationOutcome(
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                explanation=(
                    f"Rule '{rule.rule_id}' has no evaluable structured conditions derived "
                    "from the policy graph."
                ),
                requires_manual_review=True,
                review_reasons=["no_evaluable_conditions"],
            )

        if rule.logical_operator == LogicalOperator.UNKNOWN:
            return LogicalEvaluationOutcome(
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                explanation=(
                    "Logical operator between policy conditions is unspecified; "
                    "refusing to guess AND vs OR semantics."
                ),
                requires_manual_review=True,
                review_reasons=["unspecified_logical_operator"],
            )

        if rule.logical_expression is not None:
            return self.evaluate_expression(rule.logical_expression, result_map)

        return self._combine_Flat(rule.logical_operator, condition_results)

    def evaluate_expression(
        self,
        expr: LogicalExpression,
        result_map: dict[str, ConditionEvaluationResult],
    ) -> LogicalEvaluationOutcome:
        """Recursively evaluate a `LogicalExpression` tree."""
        if expr.operator == LogicalOperator.UNKNOWN:
            return LogicalEvaluationOutcome(
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                explanation=(
                    "Logical operator in policy rule expression is unspecified; "
                    "manual review is required."
                ),
                requires_manual_review=True,
                review_reasons=["unspecified_logical_operator"],
            )

        if expr.condition is not None and not expr.children:
            leaf = result_map.get(expr.condition.condition_id)
            if leaf is None:
                return LogicalEvaluationOutcome(
                    truth_value=TruthValue.UNKNOWN,
                    status=EvaluationStatus.INSUFFICIENT_INFORMATION,
                    explanation=f"Condition '{expr.condition.condition_id}' was not evaluated.",
                    requires_manual_review=False,
                )
            if expr.operator == LogicalOperator.NOT:
                return self._negate_outcome(self._outcome_from_leaf(leaf))
            return self._outcome_from_leaf(leaf)

        child_outcomes = [self.evaluate_expression(child, result_map) for child in expr.children]

        if expr.operator == LogicalOperator.SINGLE:
            if len(child_outcomes) == 1:
                return child_outcomes[0]
            return LogicalEvaluationOutcome(
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                explanation=(
                    f"SINGLE expression expected 1 child condition, found {len(child_outcomes)}."
                ),
                requires_manual_review=True,
                review_reasons=["invalid_single_expression_arity"],
            )

        if expr.operator == LogicalOperator.NOT:
            if len(child_outcomes) != 1:
                return LogicalEvaluationOutcome(
                    truth_value=TruthValue.UNKNOWN,
                    status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                    explanation=(
                        f"NOT expression requires exactly 1 operand, found {len(child_outcomes)}."
                    ),
                    requires_manual_review=True,
                    review_reasons=["invalid_not_expression_arity"],
                )
            return self._negate_outcome(child_outcomes[0])

        return self._combine_outcomes(expr.operator, child_outcomes)

    def _combine_Flat(
        self,
        operator: LogicalOperator,
        condition_results: Sequence[ConditionEvaluationResult],
    ) -> LogicalEvaluationOutcome:
        outcomes = [self._outcome_from_leaf(item) for item in condition_results]
        if operator == LogicalOperator.SINGLE:
            if len(outcomes) == 1:
                return outcomes[0]
            return LogicalEvaluationOutcome(
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                explanation=(
                    f"Rule uses SINGLE operator but contains {len(outcomes)} conditions "
                    "without an explicit AND/OR connective."
                ),
                requires_manual_review=True,
                review_reasons=["unspecified_multi_condition_operator"],
            )
        if operator == LogicalOperator.NOT:
            if len(outcomes) != 1:
                return LogicalEvaluationOutcome(
                    truth_value=TruthValue.UNKNOWN,
                    status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                    explanation=(
                        f"NOT rule requires 1 condition, found {len(outcomes)}."
                    ),
                    requires_manual_review=True,
                    review_reasons=["invalid_not_condition_count"],
                )
            return self._negate_outcome(outcomes[0])
        return self._combine_outcomes(operator, outcomes)

    def _outcome_from_leaf(
        self, leaf: ConditionEvaluationResult
    ) -> LogicalEvaluationOutcome:
        return LogicalEvaluationOutcome(
            truth_value=leaf.truth_value,
            status=leaf.status,
            explanation=leaf.explanation,
            requires_manual_review=leaf.requires_manual_review,
            review_reasons=list(leaf.review_reasons),
        )

    def _negate_outcome(
        self, inner: LogicalEvaluationOutcome
    ) -> LogicalEvaluationOutcome:
        if inner.status == EvaluationStatus.REQUIRES_MANUAL_REVIEW:
            return LogicalEvaluationOutcome(
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                explanation=f"NOT({inner.explanation}) cannot resolve while inner condition needs review.",
                requires_manual_review=True,
                review_reasons=list(dict.fromkeys(inner.review_reasons)),
            )
        negated_truth = self.negate(inner.truth_value)
        status = self._truth_to_status(negated_truth)
        return LogicalEvaluationOutcome(
            truth_value=negated_truth,
            status=status,
            explanation=f"Explicit NOT applied to condition outcome ({inner.truth_value.value} -> {negated_truth.value}).",
            requires_manual_review=inner.requires_manual_review,
            review_reasons=list(dict.fromkeys(inner.review_reasons)),
        )

    def _combine_outcomes(
        self,
        operator: LogicalOperator,
        outcomes: Sequence[LogicalEvaluationOutcome],
    ) -> LogicalEvaluationOutcome:
        if not outcomes:
            return LogicalEvaluationOutcome(
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.INSUFFICIENT_INFORMATION,
                explanation="No condition outcomes provided for logical combination.",
            )

        review_reasons = list(
            dict.fromkeys(reason for item in outcomes for reason in item.review_reasons)
        )
        any_review = any(
            item.requires_manual_review or item.status == EvaluationStatus.REQUIRES_MANUAL_REVIEW
            for item in outcomes
        )
        truths = [item.truth_value for item in outcomes]

        if operator == LogicalOperator.AND:
            combined = self.combine_and(truths)
            if combined == TruthValue.FALSE:
                return LogicalEvaluationOutcome(
                    truth_value=TruthValue.FALSE,
                    status=EvaluationStatus.NOT_SATISFIED,
                    explanation="AND rule is NOT_SATISFIED because at least one required condition failed.",
                    requires_manual_review=any_review,
                    review_reasons=review_reasons,
                )
            if any(item.status == EvaluationStatus.REQUIRES_MANUAL_REVIEW for item in outcomes):
                return LogicalEvaluationOutcome(
                    truth_value=TruthValue.UNKNOWN,
                    status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                    explanation=(
                        "AND rule requires manual review because at least one constituent "
                        "condition could not be evaluated deterministically."
                    ),
                    requires_manual_review=True,
                    review_reasons=review_reasons or ["condition_requires_manual_review"],
                )
            if combined == TruthValue.TRUE:
                return LogicalEvaluationOutcome(
                    truth_value=TruthValue.TRUE,
                    status=EvaluationStatus.SATISFIED,
                    explanation="All AND conditions are SATISFIED.",
                    requires_manual_review=any_review,
                    review_reasons=review_reasons,
                )
            has_true = any(t == TruthValue.TRUE for t in truths)
            if has_true:
                return LogicalEvaluationOutcome(
                    truth_value=TruthValue.UNKNOWN,
                    status=EvaluationStatus.PARTIALLY_SATISFIED,
                    explanation=(
                        "AND rule is PARTIALLY_SATISFIED: some conditions are TRUE while "
                        "others remain UNKNOWN due to missing case information."
                    ),
                    requires_manual_review=any_review,
                    review_reasons=review_reasons,
                )
            return LogicalEvaluationOutcome(
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.INSUFFICIENT_INFORMATION,
                explanation=(
                    "AND rule has INSUFFICIENT_INFORMATION: required case information is missing."
                ),
                requires_manual_review=any_review,
                review_reasons=review_reasons,
            )

        if operator == LogicalOperator.OR:
            combined = self.combine_or(truths)
            if combined == TruthValue.TRUE:
                return LogicalEvaluationOutcome(
                    truth_value=TruthValue.TRUE,
                    status=EvaluationStatus.SATISFIED,
                    explanation="OR rule is SATISFIED because at least one alternative condition is TRUE.",
                    requires_manual_review=any_review,
                    review_reasons=review_reasons,
                )
            if any(item.status == EvaluationStatus.REQUIRES_MANUAL_REVIEW for item in outcomes):
                return LogicalEvaluationOutcome(
                    truth_value=TruthValue.UNKNOWN,
                    status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
                    explanation=(
                        "OR rule requires manual review because a constituent condition "
                        "cannot be evaluated deterministically and no alternative succeeded."
                    ),
                    requires_manual_review=True,
                    review_reasons=review_reasons or ["condition_requires_manual_review"],
                )
            if combined == TruthValue.FALSE:
                return LogicalEvaluationOutcome(
                    truth_value=TruthValue.FALSE,
                    status=EvaluationStatus.NOT_SATISFIED,
                    explanation="All OR alternatives are FALSE; rule is NOT_SATISFIED.",
                    requires_manual_review=any_review,
                    review_reasons=review_reasons,
                )
            return LogicalEvaluationOutcome(
                truth_value=TruthValue.UNKNOWN,
                status=EvaluationStatus.INSUFFICIENT_INFORMATION,
                explanation=(
                    "OR rule has INSUFFICIENT_INFORMATION: no alternative is TRUE and "
                    "at least one remains UNKNOWN."
                ),
                requires_manual_review=any_review,
                review_reasons=review_reasons,
            )

        return LogicalEvaluationOutcome(
            truth_value=TruthValue.UNKNOWN,
            status=EvaluationStatus.REQUIRES_MANUAL_REVIEW,
            explanation=f"Unsupported logical operator '{operator.value}'.",
            requires_manual_review=True,
            review_reasons=["unsupported_logical_operator"],
        )

    @staticmethod
    def _truth_to_status(truth: TruthValue) -> EvaluationStatus:
        if truth == TruthValue.TRUE:
            return EvaluationStatus.SATISFIED
        if truth == TruthValue.FALSE:
            return EvaluationStatus.NOT_SATISFIED
        return EvaluationStatus.INSUFFICIENT_INFORMATION
