"""Pydantic data models for PolicyGraph Sentinel Module 4 (Semantic Policy Matching).

Reuses Module 1 (`Evidence`, `RequirementStrength`, `StatementOrigin`, `NOT_SPECIFIED`)
and Module 2 (`VerificationResult`, `VerificationStatus`) without duplicating or
modifying existing schemas.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from schemas.policy_schema import (
    NOT_SPECIFIED,
    Evidence,
    RequirementStrength,
    StatementOrigin,
    _coerce_not_specified,
)
from verification.verification_schema import VerificationResult, VerificationStatus


class MatchClassification(str, Enum):
    """Strict 7-class semantic policy matching classification."""

    EXACT_MATCH = "EXACT_MATCH"
    SEMANTICALLY_EQUIVALENT = "SEMANTICALLY_EQUIVALENT"
    PARTIALLY_EQUIVALENT = "PARTIALLY_EQUIVALENT"
    RELATED_BUT_NOT_EQUIVALENT = "RELATED_BUT_NOT_EQUIVALENT"
    NOT_EQUIVALENT = "NOT_EQUIVALENT"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"
    REQUIRES_MANUAL_REVIEW = "REQUIRES_MANUAL_REVIEW"


class _MatchingBaseModel(BaseModel):
    """Shared strict base configuration for Module 4 models."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        use_enum_values=False,
    )


class StatementEvidenceProvenance(_MatchingBaseModel):
    """Preserves Module 1 evidence and Module 2 verification traceability for one statement."""

    statement_id: str = NOT_SPECIFIED
    field_path: str = NOT_SPECIFIED
    category: str = NOT_SPECIFIED
    statement_origin: StatementOrigin = StatementOrigin.NOT_SPECIFIED
    requirement_level: RequirementStrength = RequirementStrength.NOT_SPECIFIED
    evidence: list[Evidence] = Field(default_factory=list)
    verification_status: Optional[VerificationStatus] = None
    verification_result: Optional[VerificationResult] = None

    @field_validator("statement_id", "field_path", "category", mode="before")
    @classmethod
    def _default_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)


class ClinicalConceptMatchResult(_MatchingBaseModel):
    """Comparison of Module 3 normalized medical concepts across two statements."""

    concept_agreement_score: float = Field(..., ge=0.0, le=1.0)
    shared_concept_ids: list[str] = Field(default_factory=list)
    shared_canonical_terms: list[str] = Field(default_factory=list)
    policy_a_only_concepts: list[str] = Field(default_factory=list)
    policy_b_only_concepts: list[str] = Field(default_factory=list)
    has_conflicting_concepts: bool = False
    conflicting_concept_pairs: list[str] = Field(default_factory=list)
    has_uncertain_terminology: bool = False
    uncertain_terms: list[str] = Field(default_factory=list)
    original_terms_a: list[str] = Field(default_factory=list)
    original_terms_b: list[str] = Field(default_factory=list)
    explanation: str = NOT_SPECIFIED

    @field_validator("explanation", mode="before")
    @classmethod
    def _default_explanation(cls, value: object) -> str:
        return _coerce_not_specified(value)


class ConditionComparisonResult(_MatchingBaseModel):
    """Comparison of clinical conditions, thresholds, durations, negation, and modality."""

    requirement_agreement_score: float = Field(..., ge=0.0, le=1.0)
    condition_agreement_score: float = Field(..., ge=0.0, le=1.0)
    matching_conditions: list[str] = Field(default_factory=list)
    identified_differences: list[str] = Field(default_factory=list)
    threshold_differences: list[str] = Field(default_factory=list)
    duration_differences: list[str] = Field(default_factory=list)
    age_differences: list[str] = Field(default_factory=list)
    negation_mismatch: bool = False
    requirement_strength_mismatch: bool = False
    condition_or_exception_mismatch: bool = False
    authorization_or_exclusion_mismatch: bool = False
    has_material_conflict: bool = False
    has_partial_mismatch: bool = False


class ConfidenceBreakdown(_MatchingBaseModel):
    """Explainable multi-factor confidence decomposition (not a calibrated probability)."""

    semantic_similarity: float = Field(..., ge=0.0, le=1.0)
    clinical_concept_agreement: float = Field(..., ge=0.0, le=1.0)
    requirement_agreement: float = Field(..., ge=0.0, le=1.0)
    condition_agreement: float = Field(..., ge=0.0, le=1.0)
    evidence_verification_reliability: float = Field(..., ge=0.0, le=1.0)
    overall_confidence: float = Field(..., ge=0.0, le=1.0)
    confidence_is_calibrated: bool = False
    contributing_factors: list[str] = Field(default_factory=list)


class StatementMatchResult(_MatchingBaseModel):
    """Complete semantic and clinical matching outcome between two policy statements."""

    match_id: str = Field(..., min_length=1)
    policy_a_id: str = NOT_SPECIFIED
    policy_b_id: str = NOT_SPECIFIED
    statement_a_id: str = NOT_SPECIFIED
    statement_b_id: str = NOT_SPECIFIED
    original_statement_a: str = Field(..., min_length=1)
    original_statement_b: str = Field(..., min_length=1)
    normalized_statement_a: str = Field(..., min_length=1)
    normalized_statement_b: str = Field(..., min_length=1)
    semantic_similarity_score: float = Field(..., ge=0.0, le=1.0)
    similarity_method: str = NOT_SPECIFIED
    concept_match: ClinicalConceptMatchResult
    requirement_comparison: ConditionComparisonResult
    classification: MatchClassification
    overall_confidence_score: float = Field(..., ge=0.0, le=1.0)
    confidence_breakdown: ConfidenceBreakdown
    classification_reasons: list[str] = Field(default_factory=list)
    matching_conditions: list[str] = Field(default_factory=list)
    identified_differences: list[str] = Field(default_factory=list)
    requires_manual_review: bool = False
    provenance_a: StatementEvidenceProvenance
    provenance_b: StatementEvidenceProvenance

    @field_validator(
        "policy_a_id",
        "policy_b_id",
        "statement_a_id",
        "statement_b_id",
        "similarity_method",
        mode="before",
    )
    @classmethod
    def _default_ids(cls, value: object) -> str:
        return _coerce_not_specified(value)


class UnmatchedStatementRecord(_MatchingBaseModel):
    """Represents a statement in one policy with no qualifying counterpart in the other."""

    policy_id: str = NOT_SPECIFIED
    statement_id: str = NOT_SPECIFIED
    field_path: str = NOT_SPECIFIED
    category: str = NOT_SPECIFIED
    original_statement: str = Field(..., min_length=1)
    normalized_statement: str = Field(..., min_length=1)
    reason: str = Field(..., min_length=1)
    provenance: StatementEvidenceProvenance

    @field_validator("policy_id", "statement_id", "field_path", "category", mode="before")
    @classmethod
    def _default_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)


class MatchingSummary(_MatchingBaseModel):
    """Collection-level summary metrics for a policy-pair matching run."""

    total_statements_a: int = Field(default=0, ge=0)
    total_statements_b: int = Field(default=0, ge=0)
    total_candidate_pairs_evaluated: int = Field(default=0, ge=0)
    total_matches_reported: int = Field(default=0, ge=0)
    exact_match_count: int = Field(default=0, ge=0)
    semantically_equivalent_count: int = Field(default=0, ge=0)
    partially_equivalent_count: int = Field(default=0, ge=0)
    related_but_not_equivalent_count: int = Field(default=0, ge=0)
    not_equivalent_count: int = Field(default=0, ge=0)
    insufficient_information_count: int = Field(default=0, ge=0)
    requires_manual_review_count: int = Field(default=0, ge=0)
    unmatched_a_count: int = Field(default=0, ge=0)
    unmatched_b_count: int = Field(default=0, ge=0)


class PolicyMatchingReport(_MatchingBaseModel):
    """Top-level Module 4 comparison report across two normalized policies."""

    matcher_version: str = "1.0.0"
    policy_a_id: str = NOT_SPECIFIED
    policy_b_id: str = NOT_SPECIFIED
    payer_a_name: str = NOT_SPECIFIED
    payer_b_name: str = NOT_SPECIFIED
    matched_at_utc: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    embedding_model_name: str = NOT_SPECIFIED
    summary: MatchingSummary
    matches: list[StatementMatchResult] = Field(default_factory=list)
    unmatched_policy_a: list[UnmatchedStatementRecord] = Field(default_factory=list)
    unmatched_policy_b: list[UnmatchedStatementRecord] = Field(default_factory=list)

    @field_validator(
        "policy_a_id",
        "policy_b_id",
        "payer_a_name",
        "payer_b_name",
        "embedding_model_name",
        mode="before",
    )
    @classmethod
    def _default_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)
