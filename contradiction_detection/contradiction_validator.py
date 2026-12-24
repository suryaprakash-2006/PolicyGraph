"""Deterministic ContradictionValidator for Module 7 findings."""

from __future__ import annotations

from typing import Optional, Sequence

from contradiction_detection.contradiction_schema import (
    ComparisonOutcome,
    ContradictionResult,
    ContradictionValidationIssue,
    ContradictionValidationReport,
    DifferenceCategory,
    SeverityLevel,
)
from schemas.policy_schema import NOT_SPECIFIED
from verification.verification_schema import VerificationStatus


_VALID_CATEGORIES = {c.value for c in DifferenceCategory}
_VALID_OUTCOMES = {o.value for o in ComparisonOutcome}


class ContradictionValidator:
    """Validates Module 7 findings without silently dropping invalid results."""

    def validate(
        self,
        findings: Sequence[ContradictionResult],
        known_policy_ids: Optional[set[str]] = None,
    ) -> ContradictionValidationReport:
        """Verify policy existence, traceability, verification, units, and uncertainty."""
        errors: list[ContradictionValidationIssue] = []
        warnings: list[ContradictionValidationIssue] = []
        affected_ids: list[str] = []
        recommendations: list[str] = []
        seen_ids: set[str] = set()

        for finding in findings:
            fid = finding.finding_id

            if fid in seen_ids:
                self._add(
                    errors,
                    affected_ids,
                    recommendations,
                    severity="error",
                    code="DUPLICATE_FINDING_ID",
                    message=f"Duplicate finding_id '{fid}'.",
                    finding_id=fid,
                    recommendation=f"Ensure finding IDs are deterministic and unique ({fid}).",
                )
            seen_ids.add(fid)

            # 1. Source policy existence
            if (
                not finding.policy_a_id
                or finding.policy_a_id == NOT_SPECIFIED
                or not finding.policy_b_id
                or finding.policy_b_id == NOT_SPECIFIED
            ):
                self._add(
                    errors,
                    affected_ids,
                    recommendations,
                    severity="error",
                    code="MISSING_SOURCE_POLICY_ID",
                    message=f"Finding '{fid}' is missing policy_a_id or policy_b_id.",
                    finding_id=fid,
                    recommendation=f"Attach explicit policy IDs to '{fid}'.",
                )
            elif finding.policy_a_id == finding.policy_b_id:
                self._add(
                    warnings,
                    affected_ids,
                    recommendations,
                    severity="warning",
                    code="SAME_POLICY_COMPARISON",
                    message=f"Finding '{fid}' compares two statements from the same policy '{finding.policy_a_id}'.",
                    finding_id=fid,
                    recommendation=f"Review intra-policy finding '{fid}'.",
                )

            if known_policy_ids is not None:
                unknown = [
                    pid
                    for pid in (finding.policy_a_id, finding.policy_b_id)
                    if pid != NOT_SPECIFIED and pid not in known_policy_ids
                ]
                if unknown:
                    self._add(
                        errors,
                        affected_ids,
                        recommendations,
                        severity="error",
                        code="UNKNOWN_SOURCE_POLICY",
                        message=f"Finding '{fid}' references unknown policy IDs: {unknown}.",
                        finding_id=fid,
                        recommendation=f"Ensure policy IDs {unknown} exist in input dataset.",
                    )

            # 2. Statement traceability
            if not finding.original_statement_a.strip() or not finding.original_statement_b.strip():
                self._add(
                    errors,
                    affected_ids,
                    recommendations,
                    severity="error",
                    code="MISSING_COMPARED_STATEMENT",
                    message=f"Finding '{fid}' lacks original statement text.",
                    finding_id=fid,
                    recommendation=f"Preserve both compared statements on '{fid}'.",
                )

            # 3. Valid difference categories & outcomes
            if finding.difference_category.value not in _VALID_CATEGORIES:
                self._add(
                    errors,
                    affected_ids,
                    recommendations,
                    severity="error",
                    code="INVALID_DIFFERENCE_CATEGORY",
                    message=f"Finding '{fid}' has invalid category '{finding.difference_category}'.",
                    finding_id=fid,
                    recommendation=f"Assign valid DifferenceCategory to '{fid}'.",
                )
            if finding.comparison_outcome.value not in _VALID_OUTCOMES:
                self._add(
                    errors,
                    affected_ids,
                    recommendations,
                    severity="error",
                    code="INVALID_COMPARISON_OUTCOME",
                    message=f"Finding '{fid}' has invalid outcome '{finding.comparison_outcome}'.",
                    finding_id=fid,
                    recommendation=f"Assign valid ComparisonOutcome to '{fid}'.",
                )

            # 4. Clinical concept comparability for confirmed contradictions
            ctx = finding.comparison_context
            if (
                finding.comparison_outcome == ComparisonOutcome.CONFIRMED_CONTRADICTION
                and (ctx.conflicting_concept_pairs or not ctx.population_comparable)
            ):
                self._add(
                    errors,
                    affected_ids,
                    recommendations,
                    severity="error",
                    code="INCOMPARABLE_CONCEPT_CONTRADICTION",
                    message=(
                        f"Finding '{fid}' was marked CONFIRMED_CONTRADICTION despite "
                        "conflicting clinical concepts or non-comparable patient populations."
                    ),
                    finding_id=fid,
                    recommendation=f"Downgrade '{fid}' to MATERIAL_DIFFERENCE or REQUIRES_MANUAL_REVIEW.",
                )

            # 5. Evidence references & Verification integrity
            if not finding.supporting_evidence:
                if finding.comparison_outcome == ComparisonOutcome.CONFIRMED_CONTRADICTION:
                    self._add(
                        errors,
                        affected_ids,
                        recommendations,
                        severity="error",
                        code="UNSUPPORTED_CONFIRMED_CONTRADICTION",
                        message=f"Finding '{fid}' is CONFIRMED_CONTRADICTION without supporting evidence.",
                        finding_id=fid,
                        recommendation=f"Attach verified evidence to '{fid}' or downgrade to manual review.",
                    )
                else:
                    self._add(
                        warnings,
                        affected_ids,
                        recommendations,
                        severity="warning",
                        code="MISSING_EVIDENCE_REFERENCES",
                        message=f"Finding '{fid}' lacks supporting evidence citations.",
                        finding_id=fid,
                        recommendation=f"Verify original document quotes for '{fid}'.",
                    )

            both_supported = (
                finding.verification_status_a == VerificationStatus.SUPPORTED
                and finding.verification_status_b == VerificationStatus.SUPPORTED
            )
            if (
                finding.comparison_outcome == ComparisonOutcome.CONFIRMED_CONTRADICTION
                and not both_supported
            ):
                self._add(
                    errors,
                    affected_ids,
                    recommendations,
                    severity="error",
                    code="UNVERIFIED_CONFIRMED_CONTRADICTION",
                    message=(
                        f"Finding '{fid}' is CONFIRMED_CONTRADICTION without both statements "
                        "verified as SUPPORTED."
                    ),
                    finding_id=fid,
                    recommendation=f"Require SUPPORTED verification on both sides before confirming '{fid}'.",
                )

            # 6. Metric & unit compatibility
            for mc in finding.metric_comparisons:
                if (not mc.same_metric or not mc.units_compatible) and (
                    mc.numerically_equivalent is True
                    or finding.comparison_outcome == ComparisonOutcome.CONFIRMED_CONTRADICTION
                ):
                    self._add(
                        errors,
                        affected_ids,
                        recommendations,
                        severity="error",
                        code="INVALID_METRIC_OR_UNIT_COMPARISON",
                        message=(
                            f"Finding '{fid}' compared incompatible metric/units "
                            f"({mc.metric_name}: {mc.unit_a} vs {mc.unit_b})."
                        ),
                        finding_id=fid,
                        recommendation=f"Review metric/unit alignment on '{fid}'.",
                    )

            # 7. Severity explanations
            if not finding.severity_assessment.explanation.strip():
                self._add(
                    errors,
                    affected_ids,
                    recommendations,
                    severity="error",
                    code="MISSING_SEVERITY_EXPLANATION",
                    message=f"Finding '{fid}' has empty severity explanation.",
                    finding_id=fid,
                    recommendation=f"Add severity rationale to '{fid}'.",
                )
            if (
                finding.comparison_outcome == ComparisonOutcome.CONFIRMED_CONTRADICTION
                and finding.severity in {SeverityLevel.UNDETERMINED, SeverityLevel.LOW}
            ):
                self._add(
                    warnings,
                    affected_ids,
                    recommendations,
                    severity="warning",
                    code="SUSPICIOUS_CONTRADICTION_SEVERITY",
                    message=f"Confirmed contradiction '{fid}' has low/undetermined severity '{finding.severity.value}'.",
                    finding_id=fid,
                    recommendation=f"Review severity rating of '{fid}'.",
                )

            # 8. Provenance integrity
            has_provenance_link = bool(
                finding.supporting_evidence
                or ctx.matching_id
                or ctx.graph_node_ids_a
                or ctx.rule_ids_a
            )
            if not has_provenance_link:
                self._add(
                    warnings,
                    affected_ids,
                    recommendations,
                    severity="warning",
                    code="MISSING_PROVENANCE_LINKS",
                    message=f"Finding '{fid}' has no upstream matching, graph, rule, or evidence links.",
                    finding_id=fid,
                    recommendation=f"Retain upstream provenance references on '{fid}'.",
                )

            # 9. Correct handling of uncertain findings
            needs_review_condition = (
                bool(ctx.uncertain_terms)
                or finding.verification_status_a
                in {VerificationStatus.CONTRADICTED, VerificationStatus.PARTIALLY_SUPPORTED, VerificationStatus.INSUFFICIENT}
                or finding.verification_status_b
                in {VerificationStatus.CONTRADICTED, VerificationStatus.PARTIALLY_SUPPORTED, VerificationStatus.INSUFFICIENT}
                or finding.comparison_outcome
                in {ComparisonOutcome.REQUIRES_MANUAL_REVIEW, ComparisonOutcome.INSUFFICIENT_INFORMATION}
            )
            if needs_review_condition and not finding.requires_manual_review:
                self._add(
                    errors,
                    affected_ids,
                    recommendations,
                    severity="error",
                    code="UNCERTAIN_FINDING_NOT_FLAGGED_FOR_REVIEW",
                    message=f"Uncertain finding '{fid}' must set requires_manual_review=True.",
                    finding_id=fid,
                    recommendation=f"Flag '{fid}' for manual review.",
                )

        is_valid = len(errors) == 0
        if not is_valid:
            status = "invalid"
        elif warnings:
            status = "valid_with_warnings"
        else:
            status = "valid"

        return ContradictionValidationReport(
            is_valid=is_valid,
            status=status,
            errors=errors,
            warnings=warnings,
            affected_finding_ids=affected_ids,
            manual_review_recommendations=recommendations,
        )

    @staticmethod
    def _add(
        bucket: list[ContradictionValidationIssue],
        affected_ids: list[str],
        recommendations: list[str],
        severity: str,
        code: str,
        message: str,
        finding_id: str,
        recommendation: str,
    ) -> None:
        bucket.append(
            ContradictionValidationIssue(
                severity=severity,  # type: ignore[arg-type]
                code=code,
                message=message,
                finding_ids=[finding_id],
                requires_manual_review=True,
            )
        )
        if finding_id not in affected_ids:
            affected_ids.append(finding_id)
        if recommendation not in recommendations:
            recommendations.append(recommendation)
