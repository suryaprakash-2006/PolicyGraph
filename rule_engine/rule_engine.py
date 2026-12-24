"""Public PolicyRuleEngine orchestrating Module 6 deterministic evaluation."""

from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence, Union

from policy_graph.graph_schema import NodeType, SerializedPolicyGraph
from rule_engine.condition_evaluator import ConditionEvaluator
from rule_engine.evaluation_reporter import EvaluationReporter
from rule_engine.logical_evaluator import LogicalEvaluator
from rule_engine.rule_builder import RuleBuilder
from rule_engine.rule_schema import (
    CaseInformation,
    EngineEvaluationReport,
    EvaluationStatus,
    PolicyRule,
    RuleEvaluationResult,
)
from rule_engine.rule_validator import RuleValidator
from verification.verification_schema import VerificationStatus


class PolicyRuleEngine:
    """Deterministic, non-mutating policy rule engine consuming Module 5 graphs."""

    def __init__(
        self,
        rule_builder: Optional[RuleBuilder] = None,
        rule_validator: Optional[RuleValidator] = None,
        condition_evaluator: Optional[ConditionEvaluator] = None,
        logical_evaluator: Optional[LogicalEvaluator] = None,
        reporter: Optional[EvaluationReporter] = None,
    ) -> None:
        self.rule_builder = rule_builder or RuleBuilder()
        self.rule_validator = rule_validator or RuleValidator()
        self.condition_evaluator = condition_evaluator or ConditionEvaluator()
        self.logical_evaluator = logical_evaluator or LogicalEvaluator()
        self.reporter = reporter or EvaluationReporter()

    def evaluate(
        self,
        policy_graph: Any,
        case_information: Union[CaseInformation, Mapping[str, Any]],
        policy_ids: Optional[Sequence[str]] = None,
    ) -> EngineEvaluationReport:
        """Build, validate, and evaluate policy rules for the supplied case.

        Does not mutate `policy_graph` or `case_information`.
        """
        case_obj = self._coerce_case(case_information)
        requested_pids = list(dict.fromkeys(policy_ids)) if policy_ids else None

        rules = self.rule_builder.build_rules(
            policy_graph, policy_ids=requested_pids
        )
        validation_report = self.rule_validator.validate(
            rules, policy_graph=policy_graph
        )

        # Preserve all discovered/requested policy IDs even if a policy has 0 rules
        discovered_pids = self._discover_policy_ids(policy_graph, requested_pids)
        for rule in rules:
            if rule.source_policy_id not in discovered_pids:
                discovered_pids.append(rule.source_policy_id)

        results_by_policy: dict[str, list[RuleEvaluationResult]] = {
            pid: [] for pid in discovered_pids
        }
        for rule in rules:
            res = self.evaluate_single_rule(rule, case_obj)
            results_by_policy.setdefault(rule.source_policy_id, []).append(res)

        return self.reporter.build_engine_report(
            case=case_obj,
            policy_ids=discovered_pids,
            results_by_policy=results_by_policy,
            validation_report=validation_report,
        )

    def evaluate_single_rule(
        self,
        rule: PolicyRule,
        case: CaseInformation,
    ) -> RuleEvaluationResult:
        """Evaluate one `PolicyRule` deterministically against `CaseInformation`."""
        cond_results = [
            self.condition_evaluator.evaluate(cond, case)
            for cond in rule.conditions
        ]
        logical_outcome = self.logical_evaluator.evaluate_rule(rule, cond_results)

        actual_supplied: dict[str, str] = {}
        missing_info: list[str] = []
        review_reasons = list(dict.fromkeys(rule.review_reasons))

        for cr in cond_results:
            if cr.actual_value is not None:
                actual_supplied[cr.condition_id] = cr.actual_value
            for item in cr.missing_information:
                if item not in missing_info:
                    missing_info.append(item)
            for reason in cr.review_reasons:
                if reason not in review_reasons:
                    review_reasons.append(reason)

        for reason in logical_outcome.review_reasons:
            if reason not in review_reasons:
                review_reasons.append(reason)

        final_status = logical_outcome.status
        requires_manual_review = (
            rule.requires_manual_review
            or logical_outcome.requires_manual_review
            or final_status == EvaluationStatus.REQUIRES_MANUAL_REVIEW
        )

        ver_status = rule.verification_status or (
            rule.provenance.verification_status
            if rule.provenance is not None
            else None
        )

        # Upstream CONTRADICTED or INSUFFICIENT verification cannot silently yield
        # confirmed policy satisfaction (or partial satisfaction).
        if ver_status == VerificationStatus.CONTRADICTED:
            requires_manual_review = True
            if "upstream_verification_contradicted" not in review_reasons:
                review_reasons.append("upstream_verification_contradicted")
            if final_status != EvaluationStatus.NOT_SATISFIED:
                final_status = EvaluationStatus.REQUIRES_MANUAL_REVIEW
        elif ver_status == VerificationStatus.INSUFFICIENT:
            requires_manual_review = True
            if "upstream_verification_insufficient" not in review_reasons:
                review_reasons.append("upstream_verification_insufficient")
            if final_status in {
                EvaluationStatus.SATISFIED,
                EvaluationStatus.PARTIALLY_SATISFIED,
            }:
                final_status = EvaluationStatus.REQUIRES_MANUAL_REVIEW
        elif ver_status == VerificationStatus.PARTIALLY_SUPPORTED:
            requires_manual_review = True
            if "upstream_verification_partially_supported" not in review_reasons:
                review_reasons.append("upstream_verification_partially_supported")

        upstream_ambig = any(
            kw in r.lower() for r in rule.review_reasons for kw in ("ambiguous", "contradict")
        )
        if upstream_ambig and final_status not in {
            EvaluationStatus.NOT_SATISFIED,
            EvaluationStatus.REQUIRES_MANUAL_REVIEW,
        }:
            requires_manual_review = True
            final_status = EvaluationStatus.REQUIRES_MANUAL_REVIEW

        explanation = logical_outcome.explanation
        if final_status == EvaluationStatus.REQUIRES_MANUAL_REVIEW and review_reasons:
            explanation = f"{explanation} [Manual review reasons: {'; '.join(review_reasons)}]"

        return RuleEvaluationResult(
            rule_id=rule.rule_id,
            policy_id=rule.source_policy_id,
            rule_type=rule.rule_type,
            original_statement=rule.original_statement,
            evaluation_status=final_status,
            logical_operator=rule.logical_operator,
            evaluated_conditions=cond_results,
            actual_supplied_values=actual_supplied,
            required_values=list(rule.required_values),
            explanation=explanation,
            supporting_evidence_references=[
                ref.model_copy(deep=True) for ref in rule.evidence_references
            ],
            missing_information=missing_info,
            requires_manual_review=requires_manual_review,
            manual_review_reasons=review_reasons,
            verification_status=ver_status,
            source_provenance=(
                rule.provenance.model_copy(deep=True)
                if rule.provenance is not None
                else None
            ),
        )

    @staticmethod
    def _coerce_case(
        case_information: Union[CaseInformation, Mapping[str, Any]],
    ) -> CaseInformation:
        if isinstance(case_information, CaseInformation):
            return case_information.model_copy(deep=True)
        if isinstance(case_information, Mapping):
            return CaseInformation.model_validate(dict(case_information))
        raise TypeError(
            f"Unsupported case_information type '{type(case_information).__name__}'. "
            "Expected CaseInformation or mapping."
        )

    @staticmethod
    def _discover_policy_ids(
        policy_graph: Any,
        requested_pids: Optional[list[str]],
    ) -> list[str]:
        if requested_pids is not None:
            return list(requested_pids)
        if policy_graph is None:
            return []
        serialized: Optional[SerializedPolicyGraph] = None
        if hasattr(policy_graph, "serialized") and isinstance(
            policy_graph.serialized, SerializedPolicyGraph
        ):
            serialized = policy_graph.serialized
        elif isinstance(policy_graph, SerializedPolicyGraph):
            serialized = policy_graph

        pids: list[str] = []
        if serialized is not None:
            for node in serialized.nodes:
                if node.node_type == NodeType.POLICY and node.source_policy_id not in pids:
                    pids.append(node.source_policy_id)
            return sorted(pids)
        return []
