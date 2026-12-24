"""Structured DifferenceDetectionReport builder for Module 7."""

from __future__ import annotations

from collections import Counter
from typing import Optional, Sequence

from contradiction_detection.contradiction_schema import (
    ComparisonOutcome,
    ContradictionResult,
    ContradictionValidationReport,
    DetectionSummary,
    DifferenceDetectionReport,
)
from semantic_matching.matching_schema import UnmatchedStatementRecord


class ContradictionReporter:
    """Aggregates findings into separated confirmed, material, and unresolved sections."""

    def build_report(
        self,
        policy_ids: Sequence[str],
        findings: Sequence[ContradictionResult],
        unmatched_statements: Sequence[UnmatchedStatementRecord] = (),
        validation: Optional[ContradictionValidationReport] = None,
    ) -> DifferenceDetectionReport:
        """Build `DifferenceDetectionReport` keeping confirmed vs unresolved separate."""
        confirmed = [
            f
            for f in findings
            if f.comparison_outcome == ComparisonOutcome.CONFIRMED_CONTRADICTION
        ]
        material = [
            f
            for f in findings
            if f.comparison_outcome == ComparisonOutcome.MATERIAL_DIFFERENCE
        ]
        non_material = [
            f
            for f in findings
            if f.comparison_outcome == ComparisonOutcome.NON_MATERIAL_DIFFERENCE
        ]
        unresolved = [
            f
            for f in findings
            if f.comparison_outcome
            in {
                ComparisonOutcome.REQUIRES_MANUAL_REVIEW,
                ComparisonOutcome.INSUFFICIENT_INFORMATION,
            }
        ]

        insufficient_count = sum(
            1
            for f in findings
            if f.comparison_outcome == ComparisonOutcome.INSUFFICIENT_INFORMATION
        )
        manual_review_count = sum(1 for f in findings if f.requires_manual_review)

        cat_counts = dict(
            sorted(Counter(f.difference_category.value for f in findings).items())
        )
        sev_counts = dict(sorted(Counter(f.severity.value for f in findings).items()))

        summary = DetectionSummary(
            total_findings=len(findings),
            confirmed_contradiction_count=len(confirmed),
            material_difference_count=len(material),
            non_material_difference_count=len(non_material),
            insufficient_information_count=insufficient_count,
            manual_review_count=manual_review_count,
            counts_by_category=cat_counts,
            counts_by_severity=sev_counts,
            unmatched_statement_count=len(unmatched_statements),
        )

        ordered_pids = list(dict.fromkeys(policy_ids))
        for f in findings:
            for pid in (f.policy_a_id, f.policy_b_id):
                if pid not in ordered_pids and pid != "not_specified":
                    ordered_pids.append(pid)

        return DifferenceDetectionReport(
            policy_ids=ordered_pids,
            summary=summary,
            confirmed_contradictions=confirmed,
            material_differences=material,
            non_material_differences=non_material,
            unresolved_findings=unresolved,
            findings=list(findings),
            unmatched_statements=[u.model_copy(deep=True) for u in unmatched_statements],
            validation=validation,
        )
