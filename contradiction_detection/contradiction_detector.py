"""Core ContradictionDetector and public PolicyContradictionDetector API for Module 7."""

from __future__ import annotations

import hashlib
from itertools import combinations
from typing import Any, Optional, Sequence, Union

from contradiction_detection.contradiction_reporter import ContradictionReporter
from contradiction_detection.contradiction_schema import (
    ComparisonOutcome,
    ContradictionResult,
    DifferenceClassification,
    DifferenceDetectionReport,
    PolicyDifference,
)
from contradiction_detection.contradiction_validator import ContradictionValidator
from contradiction_detection.difference_classifier import DifferenceClassifier
from contradiction_detection.difference_extractor import DifferenceExtractor
from contradiction_detection.provenance_tracker import GraphRuleIndex, ProvenanceTracker
from contradiction_detection.severity_assessor import SeverityAssessor
from normalization.normalization_schema import NormalizedPolicyResult
from policy_graph.graph_schema import NodeType
from rule_engine.rule_builder import RuleBuilder
from rule_engine.rule_schema import EngineEvaluationReport, PolicyEvaluationReport
from semantic_matching.matching_schema import (
    PolicyMatchingReport,
    UnmatchedStatementRecord,
)
from semantic_matching.semantic_matcher import SemanticMatcher, SimilarityConfig
from verification.verification_schema import VerificationStatus


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


class ContradictionDetector:
    """Evaluates extracted `PolicyDifference` objects into validated `ContradictionResult`s."""

    def __init__(
        self,
        classifier: Optional[DifferenceClassifier] = None,
        severity_assessor: Optional[SeverityAssessor] = None,
    ) -> None:
        self.classifier = classifier or DifferenceClassifier()
        self.severity_assessor = severity_assessor or SeverityAssessor()

    def evaluate_difference(self, diff: PolicyDifference) -> ContradictionResult:
        """Classify, assess severity, score explainable confidence, and preserve review flags."""
        classification = self.classifier.classify(diff)
        severity_assessment = self.severity_assessor.assess(diff, classification)
        confidence_score, confidence_factors = self._compute_confidence(
            diff, classification
        )

        review_reasons = list(dict.fromkeys(diff.missing_or_uncertain_reasons))
        if (
            diff.verification_status_a != VerificationStatus.SUPPORTED
            and diff.verification_status_a is not None
        ):
            review_reasons.append(
                f"Policy A verification status is {diff.verification_status_a.value}."
            )
        if (
            diff.verification_status_b != VerificationStatus.SUPPORTED
            and diff.verification_status_b is not None
        ):
            review_reasons.append(
                f"Policy B verification status is {diff.verification_status_b.value}."
            )
        if (
            classification.outcome
            in {
                ComparisonOutcome.REQUIRES_MANUAL_REVIEW,
                ComparisonOutcome.INSUFFICIENT_INFORMATION,
            }
        ):
            for rsn in classification.reasons:
                if rsn not in review_reasons:
                    review_reasons.append(rsn)

        requires_manual_review = (
            classification.outcome
            in {
                ComparisonOutcome.REQUIRES_MANUAL_REVIEW,
                ComparisonOutcome.INSUFFICIENT_INFORMATION,
            }
            or bool(diff.context.uncertain_terms)
            or diff.has_metric_unit_or_identity_uncertainty
            or diff.verification_status_a
            in {
                VerificationStatus.PARTIALLY_SUPPORTED,
                VerificationStatus.CONTRADICTED,
                VerificationStatus.INSUFFICIENT,
            }
            or diff.verification_status_b
            in {
                VerificationStatus.PARTIALLY_SUPPORTED,
                VerificationStatus.CONTRADICTED,
                VerificationStatus.INSUFFICIENT,
            }
        )

        explanation = self._build_explanation(diff, classification)
        finding_id = (
            f"FINDING::{diff.policy_a_id}::{diff.policy_b_id}::"
            f"{_short_hash(diff.difference_id + '|' + classification.outcome.value)}"
        )

        return ContradictionResult(
            finding_id=finding_id,
            source_policy_ids=[diff.policy_a_id, diff.policy_b_id],
            policy_a_id=diff.policy_a_id,
            policy_b_id=diff.policy_b_id,
            statement_a_id=diff.statement_a_id,
            statement_b_id=diff.statement_b_id,
            original_statement_a=diff.original_statement_a,
            original_statement_b=diff.original_statement_b,
            normalized_statement_a=diff.normalized_statement_a,
            normalized_statement_b=diff.normalized_statement_b,
            difference_category=classification.category,
            comparison_outcome=classification.outcome,
            classification=classification,
            severity=severity_assessment.severity,
            severity_assessment=severity_assessment,
            explanation=explanation,
            material_differences=list(diff.detected_differences),
            metric_comparisons=list(diff.metric_comparisons),
            supporting_evidence=list(diff.supporting_evidence),
            verification_status_a=diff.verification_status_a,
            verification_status_b=diff.verification_status_b,
            verification_summary=list(diff.verification_notes),
            comparison_context=diff.context,
            confidence_score=confidence_score,
            confidence_is_calibrated=False,
            confidence_factors=confidence_factors,
            requires_manual_review=requires_manual_review,
            manual_review_reasons=list(dict.fromkeys(review_reasons)),
        )

    @staticmethod
    def _compute_confidence(
        diff: PolicyDifference,
        classification: DifferenceClassification,
    ) -> tuple[Optional[float], list[str]]:
        factors: list[str] = []
        if classification.outcome == ComparisonOutcome.INSUFFICIENT_INFORMATION:
            factors.append("Verification or source evidence is insufficient for scoring confidence.")
            return 0.25 if diff.supporting_evidence else None, factors

        score = 0.0
        # 1. Verification reliability (max 0.45)
        ver_a, ver_b = diff.verification_status_a, diff.verification_status_b
        if ver_a == VerificationStatus.SUPPORTED and ver_b == VerificationStatus.SUPPORTED:
            score += 0.45
            factors.append("both_statements_verified_supported (+0.45)")
        elif VerificationStatus.SUPPORTED in (ver_a, ver_b) and None not in (ver_a, ver_b):
            score += 0.25
            factors.append("partial_verification_reliability (+0.25)")
        else:
            score += 0.10
            factors.append("missing_or_unconfirmed_verification (+0.10)")

        # 2. Evidence traceability (max 0.20)
        if len(diff.supporting_evidence) >= 2:
            score += 0.20
            factors.append("both_sides_have_evidence_quotes (+0.20)")
        elif len(diff.supporting_evidence) == 1:
            score += 0.10
            factors.append("single_side_evidence_quote (+0.10)")

        # 3. Concept & metric comparability (max 0.25)
        if (
            diff.context.population_comparable
            and not diff.has_metric_unit_or_identity_uncertainty
            and not diff.context.uncertain_terms
        ):
            score += 0.25
            factors.append("comparable_concepts_population_and_units (+0.25)")
        else:
            score += 0.05
            factors.append("terminology_population_or_unit_ambiguity (+0.05)")

        # 4. Upstream Module 4 / Module 5 signal (max 0.10)
        if diff.context.matching_id or diff.context.graph_node_ids_a:
            score += 0.10
            factors.append("upstream_matching_or_graph_provenance_present (+0.10)")

        # Hard cap when manual review is forced by uncertainty/contradicted upstream verification
        if classification.outcome == ComparisonOutcome.REQUIRES_MANUAL_REVIEW:
            score = min(score, 0.55)
            factors.append("capped_at_0.55_pending_manual_review")

        return round(min(max(score, 0.0), 1.0), 4), factors

    @staticmethod
    def _build_explanation(
        diff: PolicyDifference,
        classification: DifferenceClassification,
    ) -> str:
        reason_str = "; ".join(classification.reasons) if classification.reasons else "No specific differences."
        return (
            f"[{classification.outcome.value} | {classification.category.value}] "
            f"Comparing {diff.policy_a_id} ('{diff.original_statement_a}') vs "
            f"{diff.policy_b_id} ('{diff.original_statement_b}'): {reason_str}"
        )


class PolicyContradictionDetector:
    """Public orchestrator for cross-policy difference and contradiction detection."""

    def __init__(
        self,
        difference_extractor: Optional[DifferenceExtractor] = None,
        contradiction_detector: Optional[ContradictionDetector] = None,
        validator: Optional[ContradictionValidator] = None,
        reporter: Optional[ContradictionReporter] = None,
        provenance_tracker: Optional[ProvenanceTracker] = None,
    ) -> None:
        self.provenance_tracker = provenance_tracker or ProvenanceTracker()
        self.difference_extractor = difference_extractor or DifferenceExtractor(
            provenance_tracker=self.provenance_tracker
        )
        self.contradiction_detector = contradiction_detector or ContradictionDetector()
        self.validator = validator or ContradictionValidator()
        self.reporter = reporter or ContradictionReporter()

    def compare_policies(
        self,
        matching_reports: Optional[
            Union[PolicyMatchingReport, Sequence[PolicyMatchingReport]]
        ] = None,
        policy_graph: Optional[Any] = None,
        rule_reports: Optional[
            Union[
                EngineEvaluationReport,
                PolicyEvaluationReport,
                Sequence[PolicyEvaluationReport],
            ]
        ] = None,
        policy_ids: Optional[Sequence[str]] = None,
        normalized_policies: Optional[Sequence[NormalizedPolicyResult]] = None,
    ) -> DifferenceDetectionReport:
        """Compare two or more payer policies reusing Modules 4, 5, and 6 outputs."""
        policy_filter = set(policy_ids) if policy_ids else None
        norm_matching_reports: list[PolicyMatchingReport] = []
        if isinstance(matching_reports, PolicyMatchingReport):
            norm_matching_reports = [matching_reports]
        elif matching_reports is not None:
            norm_matching_reports = [
                r for r in matching_reports if isinstance(r, PolicyMatchingReport)
            ]

        rules = (
            RuleBuilder().build_rules(
                policy_graph, policy_ids=list(policy_filter) if policy_filter else None
            )
            if policy_graph is not None
            else []
        )
        index = GraphRuleIndex(
            policy_graph=policy_graph,
            rule_reports=rule_reports,
            rules=rules,
        )

        # Avoid recomputation whenever matching_reports or cross-policy graph edges exist.
        # If caller supplied only normalized_policies, invoke lightweight deterministic matcher.
        if (
            not norm_matching_reports
            and not index.cross_policy_rels
            and normalized_policies
            and len(normalized_policies) >= 2
        ):
            filtered_norm = [
                np
                for np in normalized_policies
                if policy_filter is None or np.policy_id in policy_filter
            ]
            matcher = SemanticMatcher(
                similarity_config=SimilarityConfig(use_fallback_only=True)
            )
            for pol_a, pol_b in combinations(filtered_norm, 2):
                norm_matching_reports.append(
                    matcher.match_policies(pol_a, pol_b, include_non_equivalent=True)
                )

        pairs = self.difference_extractor.build_pairs_from_inputs(
            matching_reports=norm_matching_reports,
            index=index,
            policy_filter=policy_filter,
        )

        findings: list[ContradictionResult] = []
        for pair in pairs:
            diff = self.difference_extractor.extract(pair, index=index)
            findings.append(self.contradiction_detector.evaluate_difference(diff))

        unmatched: list[UnmatchedStatementRecord] = []
        seen_unmatched: set[tuple[str, str, str]] = set()
        for report in norm_matching_reports:
            for item in list(report.unmatched_policy_a) + list(report.unmatched_policy_b):
                if policy_filter and item.policy_id not in policy_filter:
                    continue
                key = (item.policy_id, item.statement_id, item.original_statement)
                if key not in seen_unmatched:
                    seen_unmatched.add(key)
                    unmatched.append(item)

        discovered_pids = self._collect_policy_ids(
            policy_ids=policy_ids,
            matching_reports=norm_matching_reports,
            index=index,
            normalized_policies=normalized_policies,
            findings=findings,
        )
        known_pid_set = set(discovered_pids) if discovered_pids else None
        validation_report = self.validator.validate(
            findings, known_policy_ids=known_pid_set
        )

        return self.reporter.build_report(
            policy_ids=discovered_pids,
            findings=findings,
            unmatched_statements=unmatched,
            validation=validation_report,
        )

    @staticmethod
    def _collect_policy_ids(
        policy_ids: Optional[Sequence[str]],
        matching_reports: Sequence[PolicyMatchingReport],
        index: GraphRuleIndex,
        normalized_policies: Optional[Sequence[NormalizedPolicyResult]],
        findings: Sequence[ContradictionResult],
    ) -> list[str]:
        if policy_ids:
            return list(dict.fromkeys(policy_ids))
        pids: list[str] = []
        for rep in matching_reports:
            for pid in (rep.policy_a_id, rep.policy_b_id):
                if pid != "not_specified" and pid not in pids:
                    pids.append(pid)
        for node in index.nodes_by_id.values():
            if node.node_type == NodeType.POLICY and node.source_policy_id not in pids:
                pids.append(node.source_policy_id)
        if normalized_policies:
            for np in normalized_policies:
                if np.policy_id != "not_specified" and np.policy_id not in pids:
                    pids.append(np.policy_id)
        for f in findings:
            for pid in (f.policy_a_id, f.policy_b_id):
                if pid != "not_specified" and pid not in pids:
                    pids.append(pid)
        return sorted(pids)

