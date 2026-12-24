"""Pydantic data models for PolicyGraph Sentinel Module 3 (Medical Terminology Normalization).

Reuses Module 1 (`Evidence`, `ExtractedPolicy`, `RequirementStrength`, `StatementOrigin`,
`NOT_SPECIFIED`) and Module 2 (`VerificationReport`, `VerificationResult`, `VerificationStatus`)
without modifying existing Module 1 or Module 2 schemas.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from schemas.policy_schema import (
    NOT_SPECIFIED,
    Evidence,
    ExtractedPolicy,
    RequirementStrength,
    StatementOrigin,
    _coerce_not_specified,
)
from verification.verification_schema import (
    VerificationReport,
    VerificationResult,
    VerificationStatus,
)


class NormalizationMethod(str, Enum):
    """How a medical term mapping was resolved."""

    ABBREVIATION_EXPANSION = "abbreviation_expansion"
    SYNONYM_MAPPING = "synonym_mapping"
    EXACT_CANONICAL = "exact_canonical"
    EXTERNAL_RESOURCE = "external_resource"
    UNRESOLVED_AMBIGUOUS = "unresolved_ambiguous"
    NO_CHANGE = "no_change"


class CertaintyStatus(str, Enum):
    """Certainty level of a terminology mapping or normalized statement."""

    EXACT = "exact"
    HIGH = "high"
    UNCERTAIN = "uncertain"
    UNMAPPED = "unmapped"


class _NormalizationBaseModel(BaseModel):
    """Shared strict base configuration for Module 3 output schemas."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        use_enum_values=False,
    )


class NormalizedTermMapping(_NormalizationBaseModel):
    """Individual medical term normalization record with provenance and uncertainty metadata."""

    original_term: str = Field(..., min_length=1)
    normalized_term: str = Field(..., min_length=1)
    concept_id: Optional[str] = Field(
        default=None,
        description="Canonical medical concept identifier when unambiguously resolved.",
    )
    category: str = NOT_SPECIFIED
    normalization_method: NormalizationMethod
    certainty_status: CertaintyStatus
    confidence_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Heuristic lexical certainty score (not a calibrated probability).",
    )
    confidence_is_calibrated: bool = False
    requires_manual_review: bool = False
    review_reason: Optional[str] = None
    candidate_meanings: list[str] = Field(default_factory=list)
    resource_name: str = NOT_SPECIFIED
    char_start: Optional[int] = Field(default=None, ge=0)
    char_end: Optional[int] = Field(default=None, ge=0)

    @field_validator("category", "resource_name", mode="before")
    @classmethod
    def _default_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)


class PreservedClinicalFeatures(_NormalizationBaseModel):
    """Clinical constraints verified as preserved across normalization."""

    thresholds_and_numbers: list[str] = Field(default_factory=list)
    negation_markers: list[str] = Field(default_factory=list)
    requirement_modality: Literal["mandatory", "permissive", "mixed", "not_specified"] = (
        "not_specified"
    )
    conditional_markers: list[str] = Field(default_factory=list)
    exception_markers: list[str] = Field(default_factory=list)
    semantics_preserved: bool = True


class NormalizedStatement(_NormalizationBaseModel):
    """Normalized clinical policy statement retaining Module 1 evidence and Module 2 verification."""

    statement_id: str = NOT_SPECIFIED
    field_path: str = NOT_SPECIFIED
    category: str = NOT_SPECIFIED
    original_statement: str = Field(..., min_length=1)
    normalized_statement: str = Field(..., min_length=1)
    term_mappings: list[NormalizedTermMapping] = Field(default_factory=list)
    concept_ids: list[str] = Field(default_factory=list)
    code_hints: list[str] = Field(default_factory=list)
    certainty_status: CertaintyStatus = CertaintyStatus.EXACT
    requires_manual_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    preserved_features: PreservedClinicalFeatures = Field(
        default_factory=PreservedClinicalFeatures
    )

    # Preserved Module 1 & Module 2 provenance
    statement_origin: StatementOrigin = StatementOrigin.NOT_SPECIFIED
    requirement_level: RequirementStrength = RequirementStrength.NOT_SPECIFIED
    evidence: list[Evidence] = Field(default_factory=list)
    verification_status: Optional[VerificationStatus] = None
    verification_result: Optional[VerificationResult] = None

    @field_validator("statement_id", "field_path", "category", mode="before")
    @classmethod
    def _default_ids(cls, value: object) -> str:
        return _coerce_not_specified(value)


class NormalizationSummary(_NormalizationBaseModel):
    """Aggregate metrics for a normalized policy document."""

    total_statements: int = Field(default=0, ge=0)
    total_terms_normalized: int = Field(default=0, ge=0)
    abbreviations_expanded: int = Field(default=0, ge=0)
    synonyms_mapped: int = Field(default=0, ge=0)
    uncertain_terms_count: int = Field(default=0, ge=0)
    manual_review_count: int = Field(default=0, ge=0)
    unique_concepts_identified: int = Field(default=0, ge=0)


class NormalizedPolicyResult(_NormalizationBaseModel):
    """Complete Module 3 output preserving Module 1 and Module 2 artifacts untouched."""

    normalizer_version: str = "1.0.0"
    policy_id: str = NOT_SPECIFIED
    payer_name: str = NOT_SPECIFIED
    original_procedure_name: str = NOT_SPECIFIED
    normalized_procedure_name: str = NOT_SPECIFIED
    procedure_term_mappings: list[NormalizedTermMapping] = Field(default_factory=list)
    procedure_codes: list[str] = Field(default_factory=list)
    normalized_at_utc: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    summary: NormalizationSummary
    statements: list[NormalizedStatement] = Field(default_factory=list)
    extracted_policy: ExtractedPolicy
    verification_report: Optional[VerificationReport] = None

    @field_validator(
        "policy_id",
        "payer_name",
        "original_procedure_name",
        "normalized_procedure_name",
        mode="before",
    )
    @classmethod
    def _default_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)
