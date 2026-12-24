"""Domain-aware SeverityAssessor for PolicyGraph Sentinel Module 7.

Assigns review-priority severity (`CRITICAL`, `HIGH`, `MODERATE`, `LOW`,
`UNDETERMINED`) using clinical/coverage/eligibility/authorization impact and
evidence reliability rather than numeric difference magnitude alone.
"""

from __future__ import annotations

from contradiction_detection.contradiction_schema import (
    ComparisonOutcome,
    DifferenceCategory,
    DifferenceClassification,
    PolicyDifference,
    SeverityAssessment,
    SeverityLevel,
)
from verification.verification_schema import VerificationStatus


class SeverityAssessor:
    """Computes explainable review-priority severity assessments."""

    def assess(
        self,
        diff: PolicyDifference,
        classification: DifferenceClassification,
    ) -> SeverityAssessment:
        """Assess severity without making medical or legal coverage judgments."""
        outcome = classification.outcome
        cat = classification.category
        factors: list[str] = []
        impact_dims: list[str] = []

        # Insufficient information / unverified / unresolved findings yield UNDETERMINED
        if outcome == ComparisonOutcome.INSUFFICIENT_INFORMATION:
            return SeverityAssessment(
                severity=SeverityLevel.UNDETERMINED,
                explanation=(
                    "Review severity is UNDETERMINED because supporting evidence or Module 2 "
                    "verification is insufficient to confirm policy materiality."
                ),
                factors=["insufficient_verification_or_missing_evidence"],
                impact_dimensions=["evidence_reliability"],
            )

        if outcome == ComparisonOutcome.REQUIRES_MANUAL_REVIEW and (
            diff.has_metric_unit_or_identity_uncertainty
            or bool(diff.context.uncertain_terms)
            or diff.verification_status_a in {None, VerificationStatus.CONTRADICTED}
            or diff.verification_status_b in {None, VerificationStatus.CONTRADICTED}
        ):
            return SeverityAssessment(
                severity=SeverityLevel.UNDETERMINED,
                explanation=(
                    "Review severity is UNDETERMINED until human review resolves uncertain "
                    "terminology, unit mismatch, or unverified/contradicted upstream evidence."
                ),
                factors=list(
                    dict.fromkeys(
                        diff.missing_or_uncertain_reasons
                        or ["unverified_or_ambiguous_evidence"]
                    )
                ),
                impact_dimensions=["evidence_reliability", cat.value.lower()],
            )

        if outcome == ComparisonOutcome.NON_MATERIAL_DIFFERENCE:
            return SeverityAssessment(
                severity=SeverityLevel.LOW,
                explanation="Statements represent equivalent policy requirements without material divergence.",
                factors=["equivalent_clinical_and_operational_requirements"],
                impact_dimensions=["wording_alignment"],
            )

        # Evaluate domain impact dimensions
        if cat in {DifferenceCategory.EXCLUSION_DIFFERENCE, DifferenceCategory.COVERAGE_DIFFERENCE}:
            impact_dims.append("coverage_access_impact")
        if cat == DifferenceCategory.AUTHORIZATION_DIFFERENCE:
            impact_dims.append("prior_authorization_workflow_impact")
        if cat == DifferenceCategory.ELIGIBILITY_DIFFERENCE:
            impact_dims.append("patient_eligibility_impact")
        if cat in {DifferenceCategory.THRESHOLD_DIFFERENCE, DifferenceCategory.DURATION_DIFFERENCE}:
            impact_dims.append("clinical_criteria_stringency")
        if cat in {DifferenceCategory.PAYMENT_DIFFERENCE, DifferenceCategory.DOCUMENTATION_DIFFERENCE}:
            impact_dims.append("reimbursement_and_documentation")

        if outcome == ComparisonOutcome.CONFIRMED_CONTRADICTION:
            factors.append("both_statements_supported_with_opposing_polarity")
            if cat in {DifferenceCategory.EXCLUSION_DIFFERENCE, DifferenceCategory.COVERAGE_DIFFERENCE}:
                return SeverityAssessment(
                    severity=SeverityLevel.CRITICAL,
                    explanation=(
                        "CRITICAL review priority: verified policies directly conflict between "
                        "covering and excluding/denying the service in comparable clinical contexts."
                    ),
                    factors=factors + ["direct_coverage_vs_exclusion_conflict"],
                    impact_dimensions=impact_dims or ["coverage_access_impact"],
                )
            return SeverityAssessment(
                severity=SeverityLevel.HIGH,
                explanation=(
                    f"HIGH review priority: verified direct policy conflict in {cat.value} "
                    "for comparable clinical context."
                ),
                factors=factors + ["verified_direct_policy_conflict"],
                impact_dimensions=impact_dims or [cat.value.lower()],
            )

        # MATERIAL_DIFFERENCE or REQUIRES_MANUAL_REVIEW (with PARTIALLY_SUPPORTED / qualifier mismatch)
        if cat in {
            DifferenceCategory.EXCLUSION_DIFFERENCE,
            DifferenceCategory.COVERAGE_DIFFERENCE,
            DifferenceCategory.AUTHORIZATION_DIFFERENCE,
            DifferenceCategory.ELIGIBILITY_DIFFERENCE,
        }:
            if diff.requirement_strength_difference and cat == DifferenceCategory.COVERAGE_DIFFERENCE and not diff.coverage_polarity_conflict:
                return SeverityAssessment(
                    severity=SeverityLevel.MODERATE,
                    explanation=(
                        "MODERATE review priority: requirement strength (mandatory vs permissive/conditional) "
                        "or coverage phrasing differs across policies."
                    ),
                    factors=["requirement_strength_difference"],
                    impact_dimensions=impact_dims,
                )
            return SeverityAssessment(
                severity=SeverityLevel.HIGH,
                explanation=(
                    f"HIGH review priority: material policy difference in {cat.value} "
                    "can alter coverage eligibility or authorization prerequisites."
                ),
                factors=classification.reasons[:3] or [cat.value.lower()],
                impact_dimensions=impact_dims,
            )

        return SeverityAssessment(
            severity=SeverityLevel.MODERATE,
            explanation=(
                f"MODERATE review priority: material {cat.value} affects clinical thresholds, "
                "treatment duration, documentation, or payment conditions."
            ),
            factors=classification.reasons[:3] or [cat.value.lower()],
            impact_dimensions=impact_dims or [cat.value.lower()],
        )
