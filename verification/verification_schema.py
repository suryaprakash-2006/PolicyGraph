"""Pydantic data models for PolicyGraph Sentinel Module 2 (Evidence Verification).

Reuses Module 1 types (`EvidenceMatchType`, `RequirementStrength`, `StatementOrigin`,
`AmbiguitySeverity`, `Evidence`, `NOT_SPECIFIED`) without duplicating or altering
Module 1 schemas.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from schemas.policy_schema import (
    NOT_SPECIFIED,
    AmbiguitySeverity,
    Evidence,
    EvidenceMatchType,
    RequirementStrength,
    StatementOrigin,
    _coerce_not_specified,
)


class VerificationStatus(str, Enum):
    """Final or semantic evidence verification status for an extracted statement."""

    SUPPORTED = "SUPPORTED"
    PARTIALLY_SUPPORTED = "PARTIALLY_SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    INSUFFICIENT = "INSUFFICIENT"


class DiscrepancyType(str, Enum):
    """Structured classification of mismatches between extracted claims and evidence."""

    NUMERICAL_MISMATCH = "numerical_mismatch"
    DURATION_MISMATCH = "duration_mismatch"
    AGE_LIMIT_MISMATCH = "age_limit_mismatch"
    THRESHOLD_MISMATCH = "threshold_mismatch"
    NEGATION_MISMATCH = "negation_mismatch"
    CONFLICTING_COVERAGE = "conflicting_coverage"
    MISSING_CONDITION = "missing_condition"
    REQUIREMENT_STRENGTH_MISMATCH = "requirement_strength_mismatch"
    OMITTED_EXCEPTION = "omitted_exception"
    CONDITIONAL_MISINTERPRETATION = "conditional_misinterpretation"
    MISSING_EVIDENCE = "missing_evidence"
    UNMATCHED_EVIDENCE = "unmatched_evidence"
    OTHER = "other"


class _VerificationBaseModel(BaseModel):
    """Shared strict base model for Module 2 verification structures."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        use_enum_values=False,
    )


class EvidenceMatchResult(_VerificationBaseModel):
    """Result of locating an extracted evidence quotation in the original policy source."""

    evidence_id: Optional[str] = None
    original_quote: str = Field(..., min_length=1)
    match_type: EvidenceMatchType
    verified_in_source: bool
    char_start: Optional[int] = Field(default=None, ge=0)
    char_end: Optional[int] = Field(default=None, ge=0)
    page_number: Optional[int] = Field(default=None, ge=1)
    section: str = NOT_SPECIFIED
    source_document_name: str = NOT_SPECIFIED
    is_duplicate: bool = False
    duplicate_count: int = Field(default=1, ge=1)
    occurrence_positions: list[int] = Field(default_factory=list)

    @field_validator("section", "source_document_name", mode="before")
    @classmethod
    def _default_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)

    @model_validator(mode="after")
    def _enforce_positional_invariants(self) -> "EvidenceMatchResult":
        if self.match_type == "unmatched" and self.verified_in_source:
            raise ValueError("Unmatched evidence cannot be marked verified_in_source=True.")
        if self.match_type != "exact" and (self.char_start is not None or self.char_end is not None):
            raise ValueError(
                "Positional char_start/char_end offsets may only be set for exact matches."
            )
        if (self.char_start is None) != (self.char_end is None):
            raise ValueError("char_start and char_end must either both be set or both be None.")
        if (
            self.char_start is not None
            and self.char_end is not None
            and self.char_end < self.char_start
        ):
            raise ValueError("char_end cannot be less than char_start.")
        return self


class ContradictionResult(_VerificationBaseModel):
    """A structured discrepancy or contradiction between an extracted claim and evidence."""

    statement_id: str = Field(..., min_length=1)
    discrepancy_type: DiscrepancyType
    extracted_value: str = NOT_SPECIFIED
    evidence_value: str = NOT_SPECIFIED
    explanation: str = Field(..., min_length=1)
    severity: AmbiguitySeverity = AmbiguitySeverity.MEDIUM
    is_genuine_contradiction: bool = True

    @field_validator("extracted_value", "evidence_value", mode="before")
    @classmethod
    def _default_values(cls, value: object) -> str:
        return _coerce_not_specified(value)


class SemanticVerificationResult(_VerificationBaseModel):
    """Result returned by SemanticVerifier assessing claim-to-evidence support."""

    statement_id: str = Field(..., min_length=1)
    verification_status: VerificationStatus
    explanation: str = Field(..., min_length=1)
    supporting_points: list[str] = Field(default_factory=list)
    missing_points: list[str] = Field(default_factory=list)
    conflicting_points: list[str] = Field(default_factory=list)
    confidence_score: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Heuristic model assessment (not a calibrated probability).",
    )
    confidence_is_calibrated: bool = Field(
        default=False,
        description="Always False unless empirically calibrated.",
    )
    requires_manual_review: bool = False
    statement_origin_assessment: Optional[StatementOrigin] = None


class LLMDiscrepancyItem(_VerificationBaseModel):
    """Discrepancy entry emitted by the semantic verification LLM response."""

    discrepancy_type: DiscrepancyType = DiscrepancyType.OTHER
    extracted_value: str = NOT_SPECIFIED
    evidence_value: str = NOT_SPECIFIED
    explanation: str = Field(..., min_length=1)
    severity: AmbiguitySeverity = AmbiguitySeverity.MEDIUM
    is_genuine_contradiction: bool = True

    @field_validator("extracted_value", "evidence_value", mode="before")
    @classmethod
    def _default_values(cls, value: object) -> str:
        return _coerce_not_specified(value)


class SemanticVerificationLLMResponse(_VerificationBaseModel):
    """Validated JSON structure expected from Groq during semantic verification."""

    verification_status: VerificationStatus
    explanation: str = Field(..., min_length=1)
    supporting_points: list[str] = Field(default_factory=list)
    missing_points: list[str] = Field(default_factory=list)
    conflicting_points: list[str] = Field(default_factory=list)
    discrepancies: list[LLMDiscrepancyItem] = Field(default_factory=list)
    confidence_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    requires_manual_review: bool = False
    statement_origin_assessment: Optional[StatementOrigin] = None


class ExtractedStatementRecord(_VerificationBaseModel):
    """Normalized representation of a single verifiable statement from `ExtractedPolicy`."""

    statement_id: str = Field(..., min_length=1)
    field_path: str = Field(..., min_length=1)
    category: str = Field(..., min_length=1)
    statement_text: str = Field(..., min_length=1)
    requirement_level: RequirementStrength = RequirementStrength.NOT_SPECIFIED
    statement_origin: StatementOrigin = StatementOrigin.NOT_SPECIFIED
    evidence: list[Evidence] = Field(default_factory=list)
    needs_manual_review: bool = False
    review_note: Optional[str] = None
    threshold_operator: Optional[str] = None
    threshold_value: Optional[str] = None
    threshold_unit: Optional[str] = None
    threshold_raw_expression: Optional[str] = None


class VerificationResult(_VerificationBaseModel):
    """Complete verification outcome for a single extracted policy statement."""

    statement_id: str = Field(..., min_length=1)
    field_path: str = NOT_SPECIFIED
    category: str = NOT_SPECIFIED
    extracted_statement: str = Field(..., min_length=1)
    statement_origin: StatementOrigin = StatementOrigin.NOT_SPECIFIED
    verification_status: VerificationStatus
    original_evidence_quotes: list[str] = Field(default_factory=list)
    evidence_matches: list[EvidenceMatchResult] = Field(default_factory=list)
    evidence_match: Optional[EvidenceMatchResult] = None
    semantic_result: Optional[SemanticVerificationResult] = None
    contradictions: list[ContradictionResult] = Field(default_factory=list)
    page_numbers: list[int] = Field(default_factory=list)
    sections: list[str] = Field(default_factory=list)
    confidence_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    confidence_is_calibrated: bool = False
    requires_manual_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)

    @field_validator("field_path", "category", mode="before")
    @classmethod
    def _default_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)


class VerificationSummary(_VerificationBaseModel):
    """Aggregate verification counts for dashboards and downstream modules."""

    total_statements: int = Field(default=0, ge=0)
    supported_count: int = Field(default=0, ge=0)
    partially_supported_count: int = Field(default=0, ge=0)
    contradicted_count: int = Field(default=0, ge=0)
    insufficient_count: int = Field(default=0, ge=0)
    manual_review_count: int = Field(default=0, ge=0)
    exact_evidence_matches: int = Field(default=0, ge=0)
    normalized_evidence_matches: int = Field(default=0, ge=0)
    unmatched_evidence_quotes: int = Field(default=0, ge=0)
    duplicate_evidence_quotes: int = Field(default=0, ge=0)
    total_discrepancies: int = Field(default=0, ge=0)


class VerificationReport(_VerificationBaseModel):
    """Top-level Module 2 verification report for an `ExtractedPolicy`."""

    report_version: str = "1.0.0"
    prompt_version: str = "1.0.0"
    policy_id: str = NOT_SPECIFIED
    payer_name: str = NOT_SPECIFIED
    procedure_name: str = NOT_SPECIFIED
    source_document_name: str = NOT_SPECIFIED
    verified_at_utc: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    model_name: str = NOT_SPECIFIED
    summary: VerificationSummary
    results: list[VerificationResult] = Field(default_factory=list)
    policy_level_warnings: list[str] = Field(default_factory=list)

    @field_validator(
        "policy_id",
        "payer_name",
        "procedure_name",
        "source_document_name",
        "model_name",
        mode="before",
    )
    @classmethod
    def _default_report_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)
