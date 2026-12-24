"""Pydantic data models for PolicyGraph Sentinel Module 7.

Covers structured policy differences, contradiction detection results,
severity assessments, comparison contexts, provenance references,
validation issues, and detection reports while reusing existing types from
Modules 1–6 without altering any upstream interfaces.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from normalization.normalization_schema import NormalizedTermMapping
from schemas.policy_schema import NOT_SPECIFIED, _coerce_not_specified
from semantic_matching.matching_schema import (
    MatchClassification,
    UnmatchedStatementRecord,
)
from verification.verification_schema import VerificationStatus


class DifferenceCategory(str, Enum):
    """Granular domain categories classifying a policy difference."""

    COVERAGE_DIFFERENCE = "COVERAGE_DIFFERENCE"
    THRESHOLD_DIFFERENCE = "THRESHOLD_DIFFERENCE"
    DURATION_DIFFERENCE = "DURATION_DIFFERENCE"
    AUTHORIZATION_DIFFERENCE = "AUTHORIZATION_DIFFERENCE"
    ELIGIBILITY_DIFFERENCE = "ELIGIBILITY_DIFFERENCE"
    EXCLUSION_DIFFERENCE = "EXCLUSION_DIFFERENCE"
    PAYMENT_DIFFERENCE = "PAYMENT_DIFFERENCE"
    DOCUMENTATION_DIFFERENCE = "DOCUMENTATION_DIFFERENCE"
    CLINICAL_REQUIREMENT_DIFFERENCE = "CLINICAL_REQUIREMENT_DIFFERENCE"
    SEMANTIC_DIFFERENCE = "SEMANTIC_DIFFERENCE"
    NO_MATERIAL_DIFFERENCE = "NO_MATERIAL_DIFFERENCE"
    UNRESOLVED_DIFFERENCE = "UNRESOLVED_DIFFERENCE"


class ComparisonOutcome(str, Enum):
    """Overall adjudicative-review outcome kept separate from difference category."""

    CONFIRMED_CONTRADICTION = "CONFIRMED_CONTRADICTION"
    MATERIAL_DIFFERENCE = "MATERIAL_DIFFERENCE"
    NON_MATERIAL_DIFFERENCE = "NON_MATERIAL_DIFFERENCE"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"
    REQUIRES_MANUAL_REVIEW = "REQUIRES_MANUAL_REVIEW"


class SeverityLevel(str, Enum):
    """Review-priority severity indicator (not a legal or medical judgment)."""

    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MODERATE = "MODERATE"
    LOW = "LOW"
    UNDETERMINED = "UNDETERMINED"


class _ContradictionBaseModel(BaseModel):
    """Strict shared base configuration for Module 7 schemas."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        use_enum_values=False,
    )


class EvidenceReference(_ContradictionBaseModel):
    """Traceable reference to original policy source evidence for a finding."""

    evidence_id: Optional[str] = None
    policy_id: str = NOT_SPECIFIED
    statement_id: str = NOT_SPECIFIED
    quote: str = Field(..., min_length=1)
    page_number: Optional[int] = Field(default=None, ge=1)
    section: str = NOT_SPECIFIED
    source_document_name: str = NOT_SPECIFIED
    char_start: Optional[int] = Field(default=None, ge=0)
    char_end: Optional[int] = Field(default=None, ge=0)
    verified_in_source: Optional[bool] = None

    @field_validator(
        "policy_id",
        "statement_id",
        "section",
        "source_document_name",
        mode="before",
    )
    @classmethod
    def _default_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)


class MetricComparisonDetail(_ContradictionBaseModel):
    """Structured numerical threshold, operator, unit, or duration comparison."""

    metric_name: str = Field(..., min_length=1)
    metric_concept: Optional[str] = None
    is_duration: bool = False
    is_age: bool = False
    operator_a: str = NOT_SPECIFIED
    value_a: str = NOT_SPECIFIED
    max_value_a: Optional[str] = None
    unit_a: str = NOT_SPECIFIED
    operator_b: str = NOT_SPECIFIED
    value_b: str = NOT_SPECIFIED
    max_value_b: Optional[str] = None
    unit_b: str = NOT_SPECIFIED
    same_metric: bool = True
    units_compatible: bool = True
    numerically_equivalent: Optional[bool] = None
    difference_description: Optional[str] = None


class ComparisonContext(_ContradictionBaseModel):
    """Clinical, population, matching, graph, and rule context for two statements."""

    shared_concept_ids: list[str] = Field(default_factory=list)
    shared_canonical_terms: list[str] = Field(default_factory=list)
    conflicting_concept_pairs: list[str] = Field(default_factory=list)
    uncertain_terms: list[str] = Field(default_factory=list)
    procedure_or_service: Optional[str] = None
    condition_context: list[str] = Field(default_factory=list)
    patient_population_a: list[str] = Field(default_factory=list)
    patient_population_b: list[str] = Field(default_factory=list)
    population_comparable: bool = True
    exceptions_or_qualifiers_a: list[str] = Field(default_factory=list)
    exceptions_or_qualifiers_b: list[str] = Field(default_factory=list)
    matching_id: Optional[str] = None
    matching_classification: Optional[MatchClassification] = None
    semantic_similarity_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    graph_node_ids_a: list[str] = Field(default_factory=list)
    graph_node_ids_b: list[str] = Field(default_factory=list)
    graph_relationship_ids: list[str] = Field(default_factory=list)
    rule_ids_a: list[str] = Field(default_factory=list)
    rule_ids_b: list[str] = Field(default_factory=list)
    rule_evaluation_statuses: dict[str, str] = Field(default_factory=dict)
    normalization_mappings_a: list[NormalizedTermMapping] = Field(default_factory=list)
    normalization_mappings_b: list[NormalizedTermMapping] = Field(default_factory=list)


class DifferenceClassification(_ContradictionBaseModel):
    """Separated difference category and overall comparison outcome."""

    category: DifferenceCategory
    outcome: ComparisonOutcome
    reasons: list[str] = Field(default_factory=list)


class SeverityAssessment(_ContradictionBaseModel):
    """Explainable review-priority severity assessment."""

    severity: SeverityLevel
    explanation: str = Field(..., min_length=1)
    factors: list[str] = Field(default_factory=list)
    impact_dimensions: list[str] = Field(default_factory=list)


class PolicyDifference(_ContradictionBaseModel):
    """Raw structured difference bundle extracted before contradiction assessment."""

    difference_id: str = Field(..., min_length=1)
    policy_a_id: str = NOT_SPECIFIED
    policy_b_id: str = NOT_SPECIFIED
    statement_a_id: str = NOT_SPECIFIED
    statement_b_id: str = NOT_SPECIFIED
    category_a: str = NOT_SPECIFIED
    category_b: str = NOT_SPECIFIED
    original_statement_a: str = Field(..., min_length=1)
    original_statement_b: str = Field(..., min_length=1)
    normalized_statement_a: str = Field(..., min_length=1)
    normalized_statement_b: str = Field(..., min_length=1)
    candidate_categories: list[DifferenceCategory] = Field(default_factory=list)
    primary_category: DifferenceCategory = DifferenceCategory.NO_MATERIAL_DIFFERENCE
    coverage_polarity_conflict: bool = False
    explicit_negation_conflict: bool = False
    authorization_polarity_conflict: bool = False
    requirement_strength_difference: bool = False
    population_mismatch: bool = False
    exception_or_condition_mismatch: bool = False
    has_metric_unit_or_identity_uncertainty: bool = False
    metric_comparisons: list[MetricComparisonDetail] = Field(default_factory=list)
    detected_differences: list[str] = Field(default_factory=list)
    context: ComparisonContext = Field(default_factory=ComparisonContext)
    supporting_evidence: list[EvidenceReference] = Field(default_factory=list)
    verification_status_a: Optional[VerificationStatus] = None
    verification_status_b: Optional[VerificationStatus] = None
    verification_notes: list[str] = Field(default_factory=list)
    missing_or_uncertain_reasons: list[str] = Field(default_factory=list)

    @field_validator(
        "policy_a_id",
        "policy_b_id",
        "statement_a_id",
        "statement_b_id",
        "category_a",
        "category_b",
        mode="before",
    )
    @classmethod
    def _default_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)


class ContradictionResult(_ContradictionBaseModel):
    """Final validated finding describing a policy comparison or contradiction."""

    finding_id: str = Field(..., min_length=1)
    source_policy_ids: list[str] = Field(default_factory=list)
    policy_a_id: str = NOT_SPECIFIED
    policy_b_id: str = NOT_SPECIFIED
    statement_a_id: str = NOT_SPECIFIED
    statement_b_id: str = NOT_SPECIFIED
    original_statement_a: str = Field(..., min_length=1)
    original_statement_b: str = Field(..., min_length=1)
    normalized_statement_a: str = Field(..., min_length=1)
    normalized_statement_b: str = Field(..., min_length=1)
    difference_category: DifferenceCategory
    comparison_outcome: ComparisonOutcome
    classification: DifferenceClassification
    severity: SeverityLevel
    severity_assessment: SeverityAssessment
    explanation: str = Field(..., min_length=1)
    material_differences: list[str] = Field(default_factory=list)
    metric_comparisons: list[MetricComparisonDetail] = Field(default_factory=list)
    supporting_evidence: list[EvidenceReference] = Field(default_factory=list)
    verification_status_a: Optional[VerificationStatus] = None
    verification_status_b: Optional[VerificationStatus] = None
    verification_summary: list[str] = Field(default_factory=list)
    comparison_context: ComparisonContext = Field(default_factory=ComparisonContext)
    confidence_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    confidence_is_calibrated: bool = False
    confidence_factors: list[str] = Field(default_factory=list)
    requires_manual_review: bool = False
    manual_review_reasons: list[str] = Field(default_factory=list)

    @field_validator(
        "policy_a_id",
        "policy_b_id",
        "statement_a_id",
        "statement_b_id",
        mode="before",
    )
    @classmethod
    def _default_ids(cls, value: object) -> str:
        return _coerce_not_specified(value)


class ContradictionValidationIssue(_ContradictionBaseModel):
    """A validation error or warning identified by `ContradictionValidator`."""

    severity: Literal["error", "warning"]
    code: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    finding_ids: list[str] = Field(default_factory=list)
    requires_manual_review: bool = True


class ContradictionValidationReport(_ContradictionBaseModel):
    """Structured validation outcome over Module 7 findings."""

    is_valid: bool
    status: Literal["valid", "valid_with_warnings", "invalid"]
    errors: list[ContradictionValidationIssue] = Field(default_factory=list)
    warnings: list[ContradictionValidationIssue] = Field(default_factory=list)
    affected_finding_ids: list[str] = Field(default_factory=list)
    manual_review_recommendations: list[str] = Field(default_factory=list)


class DetectionSummary(_ContradictionBaseModel):
    """Collection-level statistics for a `DifferenceDetectionReport`."""

    total_findings: int = Field(default=0, ge=0)
    confirmed_contradiction_count: int = Field(default=0, ge=0)
    material_difference_count: int = Field(default=0, ge=0)
    non_material_difference_count: int = Field(default=0, ge=0)
    insufficient_information_count: int = Field(default=0, ge=0)
    manual_review_count: int = Field(default=0, ge=0)
    counts_by_category: dict[str, int] = Field(default_factory=dict)
    counts_by_severity: dict[str, int] = Field(default_factory=dict)
    unmatched_statement_count: int = Field(default=0, ge=0)


class DifferenceDetectionReport(_ContradictionBaseModel):
    """Top-level structured Module 7 report across compared payer policies."""

    detector_version: str = "1.0.0"
    compared_at_utc: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    policy_ids: list[str] = Field(default_factory=list)
    summary: DetectionSummary
    confirmed_contradictions: list[ContradictionResult] = Field(default_factory=list)
    material_differences: list[ContradictionResult] = Field(default_factory=list)
    non_material_differences: list[ContradictionResult] = Field(default_factory=list)
    unresolved_findings: list[ContradictionResult] = Field(default_factory=list)
    findings: list[ContradictionResult] = Field(default_factory=list)
    unmatched_statements: list[UnmatchedStatementRecord] = Field(default_factory=list)
    validation: Optional[ContradictionValidationReport] = None
    disclaimer: str = (
        "Evidence-backed policy comparison and contradiction review leads only; "
        "not a medical, legal, reimbursement, or coverage adjudication, and detected "
        "differences do not imply fraud or overpayment."
    )
