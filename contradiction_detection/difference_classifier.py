"""Conservative DifferenceClassifier separating categories from comparison outcomes."""

from __future__ import annotations

from contradiction_detection.contradiction_schema import (
    ComparisonOutcome,
    DifferenceCategory,
    DifferenceClassification,
    PolicyDifference,
)
from verification.verification_schema import VerificationStatus


class DifferenceClassifier:
    """Classifies `PolicyDifference` into separated domain category and overall outcome."""

    def classify(self, diff: PolicyDifference) -> DifferenceClassification:
        """Assign `DifferenceCategory` and `ComparisonOutcome` without overclaiming."""
        reasons: list[str] = []
        ver_a = diff.verification_status_a
        ver_b = diff.verification_status_b

        # 1. Check uncertainty & terminology / metric / unit ambiguity first
        if diff.has_metric_unit_or_identity_uncertainty:
            reasons.append(
                "Numeric threshold or unit comparison is ambiguous or incompatible."
            )
            return DifferenceClassification(
                category=diff.primary_category
                if diff.primary_category != DifferenceCategory.NO_MATERIAL_DIFFERENCE
                else DifferenceCategory.UNRESOLVED_DIFFERENCE,
                outcome=ComparisonOutcome.REQUIRES_MANUAL_REVIEW,
                reasons=reasons,
            )

        if diff.context.uncertain_terms:
            reasons.append(
                f"Uncertain medical terminology detected: {', '.join(diff.context.uncertain_terms)}."
            )
            return DifferenceClassification(
                category=DifferenceCategory.UNRESOLVED_DIFFERENCE,
                outcome=ComparisonOutcome.REQUIRES_MANUAL_REVIEW,
                reasons=reasons,
            )

        # 2. Check evidence & Module 2 verification integrity (Section 8)
        if ver_a == VerificationStatus.CONTRADICTED or ver_b == VerificationStatus.CONTRADICTED:
            reasons.append(
                "At least one statement has CONTRADICTED Module 2 verification and cannot establish a policy fact."
            )
            return DifferenceClassification(
                category=diff.primary_category
                if diff.primary_category != DifferenceCategory.NO_MATERIAL_DIFFERENCE
                else DifferenceCategory.UNRESOLVED_DIFFERENCE,
                outcome=ComparisonOutcome.REQUIRES_MANUAL_REVIEW,
                reasons=reasons,
            )

        has_missing_evidence = len(diff.supporting_evidence) == 0
        has_insufficient_ver = (
            ver_a == VerificationStatus.INSUFFICIENT
            or ver_b == VerificationStatus.INSUFFICIENT
        )
        has_partial_ver = (
            ver_a == VerificationStatus.PARTIALLY_SUPPORTED
            or ver_b == VerificationStatus.PARTIALLY_SUPPORTED
        )
        has_unverified = ver_a is None or ver_b is None
        both_supported = (
            ver_a == VerificationStatus.SUPPORTED
            and ver_b == VerificationStatus.SUPPORTED
        )

        # Equivalent / identical wording check (no differences detected)
        if (
            diff.primary_category == DifferenceCategory.NO_MATERIAL_DIFFERENCE
            and not diff.detected_differences
        ):
            if has_insufficient_ver or has_missing_evidence:
                reasons.append(
                    "Statements appear wording/clinically equivalent, but supporting evidence or verification is insufficient."
                )
                return DifferenceClassification(
                    category=DifferenceCategory.NO_MATERIAL_DIFFERENCE,
                    outcome=ComparisonOutcome.INSUFFICIENT_INFORMATION,
                    reasons=reasons,
                )
            if has_partial_ver:
                reasons.append(
                    "Statements align semantically, with PARTIALLY_SUPPORTED verification preserved for review."
                )
                return DifferenceClassification(
                    category=DifferenceCategory.NO_MATERIAL_DIFFERENCE,
                    outcome=ComparisonOutcome.NON_MATERIAL_DIFFERENCE,
                    reasons=reasons,
                )
            reasons.append("No material requirement differences detected.")
            return DifferenceClassification(
                category=DifferenceCategory.NO_MATERIAL_DIFFERENCE,
                outcome=ComparisonOutcome.NON_MATERIAL_DIFFERENCE,
                reasons=reasons,
            )

        # 3. Non-comparable patient populations or conflicting clinical concepts: never a contradiction
        if not diff.context.population_comparable or diff.context.conflicting_concept_pairs:
            if not diff.context.population_comparable:
                reasons.append(
                    "Patient populations differ across statements; treated as applicability/eligibility difference rather than contradiction."
                )
            if diff.context.conflicting_concept_pairs:
                reasons.append(
                    "Clinical concepts differ across statements; cannot classify distinct conditions/procedures as a direct contradiction."
                )
            if has_insufficient_ver or has_missing_evidence:
                reasons.append("Supporting verification/evidence is insufficient to confirm material scope.")
                return DifferenceClassification(
                    category=diff.primary_category,
                    outcome=ComparisonOutcome.INSUFFICIENT_INFORMATION,
                    reasons=reasons,
                )
            return DifferenceClassification(
                category=diff.primary_category,
                outcome=ComparisonOutcome.MATERIAL_DIFFERENCE,
                reasons=reasons,
            )

        # 4. Direct polarity conflict (Coverage vs Exclusion, Authorization Required vs Not Required, Explicit Negation)
        has_direct_conflict = (
            diff.coverage_polarity_conflict
            or diff.authorization_polarity_conflict
            or (diff.explicit_negation_conflict and not diff.exception_or_condition_mismatch)
        )
        if has_direct_conflict:
            if diff.population_mismatch or diff.exception_or_condition_mismatch:
                reasons.append(
                    "Polarity differs alongside different conditional qualifiers, populations, or exceptions; requires manual review rather than declaring an unconditional contradiction."
                )
                return DifferenceClassification(
                    category=diff.primary_category,
                    outcome=ComparisonOutcome.REQUIRES_MANUAL_REVIEW,
                    reasons=reasons,
                )
            if has_insufficient_ver or has_missing_evidence:
                reasons.append(
                    "Direct policy conflict candidate cannot be confirmed because supporting evidence or verification is INSUFFICIENT."
                )
                return DifferenceClassification(
                    category=diff.primary_category,
                    outcome=ComparisonOutcome.INSUFFICIENT_INFORMATION,
                    reasons=reasons,
                )
            if has_partial_ver or has_unverified:
                reasons.append(
                    "Direct policy conflict candidate requires manual review because verification is PARTIALLY_SUPPORTED or unverified."
                )
                return DifferenceClassification(
                    category=diff.primary_category,
                    outcome=ComparisonOutcome.REQUIRES_MANUAL_REVIEW,
                    reasons=reasons,
                )
            if both_supported:
                reasons.append(
                    "Both statements are SUPPORTED by evidence, share clinical/population context, and assert opposing policy requirements."
                )
                return DifferenceClassification(
                    category=diff.primary_category,
                    outcome=ComparisonOutcome.CONFIRMED_CONTRADICTION,
                    reasons=reasons,
                )

        # 5. Material differences (thresholds, durations, age, payment, documentation, exceptions, strength)
        if has_insufficient_ver or has_missing_evidence:
            reasons.append(
                "Policy requirement difference detected, but supporting evidence or verification is insufficient."
            )
            return DifferenceClassification(
                category=diff.primary_category,
                outcome=ComparisonOutcome.INSUFFICIENT_INFORMATION,
                reasons=reasons,
            )

        if has_partial_ver:
            reasons.append(
                "Material difference identified under PARTIALLY_SUPPORTED verification; routed for manual review."
            )
            return DifferenceClassification(
                category=diff.primary_category,
                outcome=ComparisonOutcome.REQUIRES_MANUAL_REVIEW,
                reasons=reasons,
            )

        reasons.extend(diff.detected_differences or ["Policy terms differ across compared requirements."])
        if diff.missing_or_uncertain_reasons:
            return DifferenceClassification(
                category=diff.primary_category,
                outcome=ComparisonOutcome.REQUIRES_MANUAL_REVIEW,
                reasons=reasons + diff.missing_or_uncertain_reasons,
            )

        return DifferenceClassification(
            category=diff.primary_category,
            outcome=ComparisonOutcome.MATERIAL_DIFFERENCE,
            reasons=reasons,
        )
