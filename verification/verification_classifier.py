"""Rule-based decision classifier combining Module 2 verification signals."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from schemas.policy_schema import StatementOrigin
from verification.verification_schema import (
    ContradictionResult,
    DiscrepancyType,
    EvidenceMatchResult,
    SemanticVerificationResult,
    VerificationStatus,
)


@dataclass(frozen=True)
class ClassificationDecision:
    """Final verification status and human-review routing for a statement."""

    verification_status: VerificationStatus
    requires_manual_review: bool
    review_reasons: list[str]


class VerificationClassifier:
    """Combines evidence matching, semantic verification, and discrepancy checks.

    Enforces all safety invariants:
    1. Unmatched evidence cannot receive SUPPORTED status.
    2. Missing evidence must receive INSUFFICIENT status.
    3. Partial support yields PARTIALLY_SUPPORTED.
    4. Contradictory evidence yields CONTRADICTED.
    5. Ambiguous or uncertain results yield INSUFFICIENT.
    6. Inferred or unclassified statements are flagged for manual review.
    7. Inferred claims are never silently promoted to explicitly SUPPORTED.
    8. Component disagreement preserves uncertainty and requests manual review.
    """

    def classify(
        self,
        evidence_matches: list[EvidenceMatchResult],
        semantic_result: Optional[SemanticVerificationResult],
        contradictions: list[ContradictionResult],
        statement_origin: StatementOrigin,
        needs_manual_review: bool = False,
        review_note: Optional[str] = None,
    ) -> ClassificationDecision:
        reasons: list[str] = []
        manual_review = needs_manual_review
        if needs_manual_review:
            reasons.append(review_note or "Statement was flagged for manual review by extraction.")

        # Rule 2: Missing evidence -> INSUFFICIENT.
        if not evidence_matches:
            reasons.append("Missing supporting evidence quotation.")
            return ClassificationDecision(
                verification_status=VerificationStatus.INSUFFICIENT,
                requires_manual_review=True,
                review_reasons=self._dedupe_reasons(reasons),
            )

        # Rule 1: Unmatched evidence cannot receive SUPPORTED status -> INSUFFICIENT.
        has_matched_evidence = any(m.verified_in_source for m in evidence_matches)
        if not has_matched_evidence:
            reasons.append("Cited evidence quotation(s) could not be matched in the source text.")
            return ClassificationDecision(
                verification_status=VerificationStatus.INSUFFICIENT,
                requires_manual_review=True,
                review_reasons=self._dedupe_reasons(reasons),
            )

        if any(not m.verified_in_source for m in evidence_matches):
            manual_review = True
            reasons.append("One or more cited evidence quotations could not be matched in source text.")

        # Rule 6: Inferred or unclassified statements must always be flagged for manual review.
        is_inferred_or_unclassified = statement_origin in (
            StatementOrigin.INFERRED,
            StatementOrigin.NOT_SPECIFIED,
        ) or (
            semantic_result is not None
            and semantic_result.statement_origin_assessment == StatementOrigin.INFERRED
        )
        if statement_origin == StatementOrigin.INFERRED:
            manual_review = True
            reasons.append("Statement origin is 'inferred' rather than explicitly stated.")
        elif statement_origin == StatementOrigin.NOT_SPECIFIED:
            manual_review = True
            reasons.append("Statement origin is 'not_specified'; explicit support is unconfirmed.")
        elif (
            semantic_result is not None
            and semantic_result.statement_origin_assessment == StatementOrigin.INFERRED
        ):
            manual_review = True
            reasons.append("Semantic verifier assessed the statement as inferred rather than explicit.")

        if semantic_result is not None and semantic_result.requires_manual_review:
            manual_review = True
            reasons.append("Semantic verifier requested manual review.")

        has_genuine_contradiction = any(c.is_genuine_contradiction for c in contradictions)
        has_metric_uncertainty = any(
            not c.is_genuine_contradiction and c.discrepancy_type == DiscrepancyType.OTHER
            for c in contradictions
        )
        has_partial_discrepancy = any(
            not c.is_genuine_contradiction and c.discrepancy_type != DiscrepancyType.OTHER
            for c in contradictions
        )

        semantic_status = (
            semantic_result.verification_status
            if semantic_result is not None
            else VerificationStatus.INSUFFICIENT
        )

        # Rule 8: Detect disagreement between semantic verifier and deterministic checker.
        if semantic_status == VerificationStatus.SUPPORTED and (
            has_genuine_contradiction or has_partial_discrepancy or has_metric_uncertainty
        ):
            manual_review = True
            reasons.append(
                "Verification components disagreed: semantic verifier returned SUPPORTED, "
                "but discrepancy checks detected mismatches or unverified metrics."
            )
        elif semantic_status == VerificationStatus.CONTRADICTED and not contradictions:
            manual_review = True
            reasons.append("Semantic verifier detected a contradiction requiring human review.")

        # Determine final status conservatively.
        if has_genuine_contradiction or semantic_status == VerificationStatus.CONTRADICTED:
            manual_review = True
            reasons.append("Contradiction detected between extracted claim and source evidence.")
            final_status = VerificationStatus.CONTRADICTED
        elif (
            semantic_status == VerificationStatus.INSUFFICIENT
            or has_metric_uncertainty
            or (needs_manual_review and semantic_status != VerificationStatus.PARTIALLY_SUPPORTED)
        ):
            manual_review = True
            if has_metric_uncertainty:
                reasons.append(
                    "Clinical metric or unit could not be confidently matched to evidence."
                )
            elif semantic_status == VerificationStatus.INSUFFICIENT:
                reasons.append("Evidence is insufficient or ambiguous to verify the claim.")
            final_status = VerificationStatus.INSUFFICIENT
        elif is_inferred_or_unclassified:
            # Rule 7: Never silently convert an inferred claim into an explicitly SUPPORTED claim.
            manual_review = True
            if semantic_status == VerificationStatus.PARTIALLY_SUPPORTED or has_partial_discrepancy:
                reasons.append(
                    "Inferred/unclassified claim is only partially aligned with source text."
                )
                final_status = VerificationStatus.PARTIALLY_SUPPORTED
            else:
                reasons.append(
                    "Inferred/unclassified claim cannot be promoted to explicitly SUPPORTED."
                )
                final_status = VerificationStatus.INSUFFICIENT
        elif semantic_status == VerificationStatus.PARTIALLY_SUPPORTED or has_partial_discrepancy:
            manual_review = True
            reasons.append(
                "Evidence partially supports the claim or omits conditions/exceptions."
            )
            final_status = VerificationStatus.PARTIALLY_SUPPORTED
        else:
            final_status = VerificationStatus.SUPPORTED

        return ClassificationDecision(
            verification_status=final_status,
            requires_manual_review=manual_review,
            review_reasons=self._dedupe_reasons(reasons),
        )

    @staticmethod
    def _dedupe_reasons(reasons: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for r in reasons:
            if r not in seen:
                seen.add(r)
                out.append(r)
        return out
