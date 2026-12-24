"""Multi-factor confidence scoring and strict 7-class matching classifier for Module 4."""

from __future__ import annotations

import re
from dataclasses import dataclass

from normalization.normalization_schema import NormalizedStatement
from schemas.policy_schema import NOT_SPECIFIED, StatementOrigin
from semantic_matching.matching_schema import (
    ClinicalConceptMatchResult,
    ConditionComparisonResult,
    ConfidenceBreakdown,
    MatchClassification,
)
from semantic_matching.similarity_calculator import SimilarityScoreResult
from verification.verification_schema import VerificationStatus


@dataclass(frozen=True)
class ConfidenceConfig:
    """Configurable weights and decision thresholds for `MatchingClassifier`."""

    weight_similarity: float = 0.25
    weight_concept: float = 0.25
    weight_requirement: float = 0.25
    weight_condition: float = 0.15
    weight_verification: float = 0.10

    low_confidence_threshold: float = 0.58
    semantic_equivalence_min_similarity: float = 0.55
    related_min_similarity: float = 0.32
    minimum_candidate_similarity: float = 0.25

    def __post_init__(self) -> None:
        weights = (
            self.weight_similarity,
            self.weight_concept,
            self.weight_requirement,
            self.weight_condition,
            self.weight_verification,
        )
        if any(not (0.0 <= w <= 1.0) for w in weights):
            raise ValueError("All confidence weights must be between 0.0 and 1.0.")
        total = sum(weights)
        if abs(total - 1.0) > 1e-6:
            raise ValueError(f"Confidence weights must sum to 1.0, got {total:.4f}.")
        for name, val in (
            ("low_confidence_threshold", self.low_confidence_threshold),
            ("semantic_equivalence_min_similarity", self.semantic_equivalence_min_similarity),
            ("related_min_similarity", self.related_min_similarity),
            ("minimum_candidate_similarity", self.minimum_candidate_similarity),
        ):
            if not (0.0 <= val <= 1.0):
                raise ValueError(f"{name} must be between 0.0 and 1.0, got {val}.")


@dataclass(frozen=True)
class MatchClassificationDecision:
    """Classifier decision with confidence breakdown and human-readable reasons."""

    classification: MatchClassification
    confidence_breakdown: ConfidenceBreakdown
    reasons: list[str]
    requires_manual_review: bool


def _normalize_surface(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text.strip().lower())
    return cleaned.rstrip(".;")


def _verification_reliability(stmt: NormalizedStatement) -> tuple[float, str]:
    status = stmt.verification_status
    if status == VerificationStatus.SUPPORTED:
        return (1.0 if stmt.evidence else 0.75), "Module 2 SUPPORTED"
    if status == VerificationStatus.PARTIALLY_SUPPORTED:
        return 0.55, "Module 2 PARTIALLY_SUPPORTED"
    if status == VerificationStatus.INSUFFICIENT:
        return 0.20, "Module 2 INSUFFICIENT"
    if status == VerificationStatus.CONTRADICTED:
        return 0.10, "Module 2 CONTRADICTED"

    # VerificationReport not attached; inspect Module 1 evidence & origin.
    if stmt.evidence and stmt.statement_origin == StatementOrigin.EXPLICIT:
        return 0.80, "Module 1 explicit with evidence (Module 2 report not attached)"
    if stmt.statement_origin in (StatementOrigin.INFERRED, StatementOrigin.NOT_SPECIFIED):
        if stmt.statement_id != NOT_SPECIFIED and stmt.field_path != NOT_SPECIFIED:
            return 0.35, f"Module 1 origin '{stmt.statement_origin.value}' without verification"
        return 0.75, "Direct statement input without policy-level provenance"
    return 0.75, "Explicit statement without Module 2 report"


class MatchingClassifier:
    """Combines similarity, concept match, condition match, and verification reliability."""

    def __init__(self, config: ConfidenceConfig | None = None) -> None:
        self.config = config or ConfidenceConfig()

    def compute_confidence(
        self,
        stmt_a: NormalizedStatement,
        stmt_b: NormalizedStatement,
        similarity: SimilarityScoreResult,
        concept_match: ClinicalConceptMatchResult,
        condition_comp: ConditionComparisonResult,
    ) -> ConfidenceBreakdown:
        rel_a, note_a = _verification_reliability(stmt_a)
        rel_b, note_b = _verification_reliability(stmt_b)
        ver_reliability = round(min(rel_a, rel_b), 4)

        raw = (
            self.config.weight_similarity * similarity.score
            + self.config.weight_concept * concept_match.concept_agreement_score
            + self.config.weight_requirement * condition_comp.requirement_agreement_score
            + self.config.weight_condition * condition_comp.condition_agreement_score
            + self.config.weight_verification * ver_reliability
        )

        factors = [
            f"semantic_similarity={similarity.score:.2f} ({similarity.method})",
            f"concept_agreement={concept_match.concept_agreement_score:.2f}",
            f"requirement_agreement={condition_comp.requirement_agreement_score:.2f}",
            f"condition_agreement={condition_comp.condition_agreement_score:.2f}",
            f"verification_reliability={ver_reliability:.2f} ({note_a}; {note_b})",
        ]

        if concept_match.has_uncertain_terminology:
            raw = min(raw, 0.45)
            factors.append("penalty: uncertain/ambiguous terminology capped confidence <= 0.45")
        if condition_comp.has_material_conflict:
            raw = min(raw, 0.50)
            factors.append("penalty: material negation/category conflict capped confidence <= 0.50")
        if concept_match.has_conflicting_concepts:
            raw = min(raw, 0.40)
            factors.append("penalty: conflicting clinical concepts capped confidence <= 0.40")

        overall = round(max(0.0, min(1.0, raw)), 4)
        return ConfidenceBreakdown(
            semantic_similarity=round(similarity.score, 4),
            clinical_concept_agreement=round(concept_match.concept_agreement_score, 4),
            requirement_agreement=round(condition_comp.requirement_agreement_score, 4),
            condition_agreement=round(condition_comp.condition_agreement_score, 4),
            evidence_verification_reliability=ver_reliability,
            overall_confidence=overall,
            confidence_is_calibrated=False,
            contributing_factors=factors,
        )

    def classify(
        self,
        stmt_a: NormalizedStatement,
        stmt_b: NormalizedStatement,
        similarity: SimilarityScoreResult,
        concept_match: ClinicalConceptMatchResult,
        condition_comp: ConditionComparisonResult,
    ) -> MatchClassificationDecision:
        confidence = self.compute_confidence(
            stmt_a=stmt_a,
            stmt_b=stmt_b,
            similarity=similarity,
            concept_match=concept_match,
            condition_comp=condition_comp,
        )
        reasons: list[str] = []

        # 1. Invalid or empty statements
        if not similarity.is_valid:
            reasons.append("One or both statements are empty or invalid.")
            return MatchClassificationDecision(
                classification=MatchClassification.INSUFFICIENT_INFORMATION,
                confidence_breakdown=confidence,
                reasons=reasons,
                requires_manual_review=True,
            )

        # 2. Missing or insufficient evidence from Module 1/2
        has_insufficient_verification = (
            stmt_a.verification_status == VerificationStatus.INSUFFICIENT
            or stmt_b.verification_status == VerificationStatus.INSUFFICIENT
        )
        missing_policy_evidence = (
            (
                stmt_a.statement_id != NOT_SPECIFIED
                and stmt_a.field_path != NOT_SPECIFIED
                and not stmt_a.evidence
                and stmt_a.statement_origin in (StatementOrigin.INFERRED, StatementOrigin.NOT_SPECIFIED)
            )
            or (
                stmt_b.statement_id != NOT_SPECIFIED
                and stmt_b.field_path != NOT_SPECIFIED
                and not stmt_b.evidence
                and stmt_b.statement_origin in (StatementOrigin.INFERRED, StatementOrigin.NOT_SPECIFIED)
            )
        )
        if has_insufficient_verification or missing_policy_evidence:
            reasons.append(
                "Missing or insufficient supporting evidence/verification status prevents reliable equivalence determination."
            )
            return MatchClassificationDecision(
                classification=MatchClassification.INSUFFICIENT_INFORMATION,
                confidence_breakdown=confidence,
                reasons=reasons,
                requires_manual_review=True,
            )

        # 3. Contradicted verification or uncertain/ambiguous terminology
        if (
            stmt_a.verification_status == VerificationStatus.CONTRADICTED
            or stmt_b.verification_status == VerificationStatus.CONTRADICTED
        ):
            reasons.append(
                "One or both statements failed Module 2 evidence verification (CONTRADICTED)."
            )
            return MatchClassificationDecision(
                classification=MatchClassification.REQUIRES_MANUAL_REVIEW,
                confidence_breakdown=confidence,
                reasons=reasons,
                requires_manual_review=True,
            )

        if concept_match.has_uncertain_terminology:
            reasons.append(
                f"Ambiguous/uncertain terminology present ({', '.join(concept_match.uncertain_terms)}); "
                f"cannot determine equivalence automatically."
            )
            return MatchClassificationDecision(
                classification=MatchClassification.REQUIRES_MANUAL_REVIEW,
                confidence_breakdown=confidence,
                reasons=reasons,
                requires_manual_review=True,
            )

        # 4. Clinically conflicting concepts or incompatible polarity (NOT_EQUIVALENT)
        if concept_match.has_conflicting_concepts:
            reasons.append(
                f"Clinically distinct or conflicting concepts: "
                f"{'; '.join(concept_match.conflicting_concept_pairs)}."
            )
            return MatchClassificationDecision(
                classification=MatchClassification.NOT_EQUIVALENT,
                confidence_breakdown=confidence,
                reasons=reasons,
                requires_manual_review=False,
            )

        if condition_comp.has_material_conflict:
            reasons.extend(condition_comp.identified_differences)
            return MatchClassificationDecision(
                classification=MatchClassification.NOT_EQUIVALENT,
                confidence_breakdown=confidence,
                reasons=reasons,
                requires_manual_review=True,
            )

        # 5. Identical surface/normalized form with aligned requirements
        is_surface_identical = (
            _normalize_surface(stmt_a.original_statement)
            == _normalize_surface(stmt_b.original_statement)
            or _normalize_surface(stmt_a.normalized_statement)
            == _normalize_surface(stmt_b.normalized_statement)
        )
        if (
            is_surface_identical
            and not condition_comp.has_partial_mismatch
            and confidence.overall_confidence >= self.config.low_confidence_threshold
        ):
            reasons.append("Statements have identical normalized wording and consistent requirements.")
            needs_rev = (
                stmt_a.requires_manual_review
                or stmt_b.requires_manual_review
                or stmt_a.verification_status == VerificationStatus.PARTIALLY_SUPPORTED
                or stmt_b.verification_status == VerificationStatus.PARTIALLY_SUPPORTED
            )
            if needs_rev:
                reasons.append("Upstream Module 1/2/3 manual review flag propagated.")
            return MatchClassificationDecision(
                classification=MatchClassification.EXACT_MATCH,
                confidence_breakdown=confidence,
                reasons=reasons,
                requires_manual_review=needs_rev,
            )

        # 6. Semantically equivalent: different wording, consistent concepts & requirements
        if (
            not condition_comp.has_partial_mismatch
            and (
                concept_match.concept_agreement_score >= 0.65
                or (
                    bool(concept_match.shared_concept_ids)
                    and concept_match.concept_agreement_score >= 0.50
                )
            )
            and condition_comp.requirement_agreement_score >= 0.85
            and condition_comp.condition_agreement_score >= 0.85
            and similarity.score >= self.config.semantic_equivalence_min_similarity
            and confidence.overall_confidence >= self.config.low_confidence_threshold
        ):
            reasons.append(
                "Clinical concepts, requirements, thresholds, and conditions align despite differing phrasing."
            )
            needs_rev = stmt_a.requires_manual_review or stmt_b.requires_manual_review
            if needs_rev:
                reasons.append("Upstream Module 1/2/3 manual review flag propagated.")
            return MatchClassificationDecision(
                classification=MatchClassification.SEMANTICALLY_EQUIVALENT,
                confidence_breakdown=confidence,
                reasons=reasons,
                requires_manual_review=needs_rev,
            )

        # 7. Partially equivalent: shared concept/domain with differing conditions/thresholds/strength
        has_domain_overlap = (
            bool(concept_match.shared_concept_ids)
            or concept_match.concept_agreement_score >= 0.35
            or similarity.score >= self.config.related_min_similarity
        )
        if condition_comp.has_partial_mismatch and has_domain_overlap:
            reasons.extend(condition_comp.identified_differences)
            needs_rev = (
                stmt_a.requires_manual_review
                or stmt_b.requires_manual_review
                or confidence.overall_confidence < self.config.low_confidence_threshold
                or condition_comp.requirement_strength_mismatch
                or condition_comp.condition_or_exception_mismatch
            )
            return MatchClassificationDecision(
                classification=MatchClassification.PARTIALLY_EQUIVALENT,
                confidence_breakdown=confidence,
                reasons=reasons or ["Shared clinical concept with differing conditions or limits."],
                requires_manual_review=needs_rev,
            )

        if (
            concept_match.concept_agreement_score >= 0.40
            and condition_comp.requirement_agreement_score >= 0.60
            and not condition_comp.has_material_conflict
        ):
            if confidence.overall_confidence < self.config.low_confidence_threshold:
                reasons.append(
                    f"Low overall confidence ({confidence.overall_confidence:.2f}) requires manual review."
                )
                return MatchClassificationDecision(
                    classification=MatchClassification.REQUIRES_MANUAL_REVIEW,
                    confidence_breakdown=confidence,
                    reasons=reasons,
                    requires_manual_review=True,
                )
            reasons.append("Partial overlap across clinical concepts and requirements.")
            return MatchClassificationDecision(
                classification=MatchClassification.PARTIALLY_EQUIVALENT,
                confidence_breakdown=confidence,
                reasons=reasons,
                requires_manual_review=True,
            )

        # 8. Related but not equivalent
        if (
            bool(concept_match.shared_concept_ids)
            or concept_match.concept_agreement_score >= 0.20
            or similarity.score >= self.config.related_min_similarity
        ):
            if confidence.overall_confidence < self.config.low_confidence_threshold and not (
                bool(concept_match.shared_concept_ids)
                and condition_comp.requirement_agreement_score < 0.70
            ):
                reasons.append(
                    f"Low matching confidence ({confidence.overall_confidence:.2f}) requires human assessment."
                )
                return MatchClassificationDecision(
                    classification=MatchClassification.REQUIRES_MANUAL_REVIEW,
                    confidence_breakdown=confidence,
                    reasons=reasons,
                    requires_manual_review=True,
                )
            reasons.append(
                "Statements reference related clinical concepts but specify different policy requirements."
            )
            return MatchClassificationDecision(
                classification=MatchClassification.RELATED_BUT_NOT_EQUIVALENT,
                confidence_breakdown=confidence,
                reasons=reasons,
                requires_manual_review=False,
            )

        # 9. Unrelated / low similarity and low concept overlap
        reasons.append("Low semantic similarity and no shared clinical concepts.")
        return MatchClassificationDecision(
            classification=MatchClassification.NOT_EQUIVALENT,
            confidence_breakdown=confidence,
            reasons=reasons,
            requires_manual_review=False,
        )
