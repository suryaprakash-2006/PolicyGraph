"""Pydantic data models for PolicyGraph Sentinel Module 6 (Deterministic Policy Rule Engine).

Reuses Module 1 (`NOT_SPECIFIED`), Module 2 (`VerificationStatus`), and Module 5
(`EvidenceProvenanceRef`, `ProvenanceRecord`) without modifying existing module interfaces.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator

from policy_graph.graph_schema import EvidenceProvenanceRef, ProvenanceRecord
from schemas.policy_schema import NOT_SPECIFIED, _coerce_not_specified
from verification.verification_schema import VerificationStatus


class RuleType(str, Enum):
    """Canonical rule categories derived from the Policy Reasoning Graph."""

    COVERAGE_RULE = "COVERAGE_RULE"
    ELIGIBILITY_RULE = "ELIGIBILITY_RULE"
    AUTHORIZATION_RULE = "AUTHORIZATION_RULE"
    EXCLUSION_RULE = "EXCLUSION_RULE"
    PAYMENT_RULE = "PAYMENT_RULE"
    CLINICAL_REQUIREMENT_RULE = "CLINICAL_REQUIREMENT_RULE"


class LogicalOperator(str, Enum):
    """Supported deterministic logical operators."""

    AND = "AND"
    OR = "OR"
    NOT = "NOT"
    SINGLE = "SINGLE"
    UNKNOWN = "UNKNOWN"


class ConditionType(str, Enum):
    """Atomic condition classifications supported by `ConditionEvaluator`."""

    CLINICAL_CONDITION = "clinical_condition"
    PROCEDURE_OR_TREATMENT = "procedure_or_treatment"
    AGE_CRITERIA = "age_criteria"
    NUMERICAL_THRESHOLD = "numerical_threshold"
    DURATION_REQUIREMENT = "duration_requirement"
    PREVIOUS_TREATMENT = "previous_treatment"
    AUTHORIZATION_REQUIREMENT = "authorization_requirement"
    DOCUMENTATION_REQUIREMENT = "documentation_requirement"
    EXCLUSION_CONDITION = "exclusion_condition"
    PAYMENT_CONDITION = "payment_condition"


class EvaluationStatus(str, Enum):
    """Deterministic evaluation status for a condition or policy rule."""

    SATISFIED = "SATISFIED"
    NOT_SATISFIED = "NOT_SATISFIED"
    PARTIALLY_SATISFIED = "PARTIALLY_SATISFIED"
    INSUFFICIENT_INFORMATION = "INSUFFICIENT_INFORMATION"
    REQUIRES_MANUAL_REVIEW = "REQUIRES_MANUAL_REVIEW"


class TruthValue(str, Enum):
    """Three-valued Kleene truth value for conservative logical evaluation."""

    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"


ThresholdOperator = Literal[
    "=",
    "!=",
    "<",
    "<=",
    ">",
    ">=",
    "between",
    "range",
    "not_specified",
]


class _RuleBaseModel(BaseModel):
    """Shared strict base configuration for Module 6 schemas."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        use_enum_values=False,
    )


class ThresholdSpec(_RuleBaseModel):
    """Structured quantitative threshold, range, age, or duration specification."""

    metric_name: str = Field(..., min_length=1)
    metric_concept: Optional[str] = None
    operator: ThresholdOperator = "not_specified"
    value: str = NOT_SPECIFIED
    max_value: Optional[str] = None
    unit: str = NOT_SPECIFIED
    raw_expression: str = Field(..., min_length=1)
    is_duration: bool = False
    is_age: bool = False

    @field_validator("value", "unit", mode="before")
    @classmethod
    def _default_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)


class RuleCondition(_RuleBaseModel):
    """Single atomic policy condition extracted from Module 5 graph nodes."""

    condition_id: str = Field(..., min_length=1)
    condition_type: ConditionType
    description: str = Field(..., min_length=1)
    negated: bool = False
    target_concept_ids: list[str] = Field(default_factory=list)
    target_terms: list[str] = Field(default_factory=list)
    code_hints: list[str] = Field(default_factory=list)
    threshold: Optional[ThresholdSpec] = None
    required_value: Optional[str] = None
    required_unit: Optional[str] = None
    source_node_id: Optional[str] = None
    uncertain: bool = False
    uncertainty_reason: Optional[str] = None


class LogicalExpression(_RuleBaseModel):
    """Recursive boolean expression tree over `RuleCondition` leaves."""

    operator: LogicalOperator = LogicalOperator.SINGLE
    condition: Optional[RuleCondition] = None
    children: list["LogicalExpression"] = Field(default_factory=list)


class PolicyRule(_RuleBaseModel):
    """Structured policy rule constructed from Module 5 graph nodes and edges."""

    rule_id: str = Field(..., min_length=1)
    source_policy_id: str = NOT_SPECIFIED
    source_graph_node_ids: list[str] = Field(default_factory=list)
    source_relationship_ids: list[str] = Field(default_factory=list)
    rule_type: RuleType
    original_statement: str = Field(..., min_length=1)
    normalized_statement: Optional[str] = None
    conditions: list[RuleCondition] = Field(default_factory=list)
    logical_operator: LogicalOperator = LogicalOperator.SINGLE
    logical_expression: Optional[LogicalExpression] = None
    required_values: list[str] = Field(default_factory=list)
    required_units: list[str] = Field(default_factory=list)
    thresholds: list[ThresholdSpec] = Field(default_factory=list)
    durations: list[ThresholdSpec] = Field(default_factory=list)
    evidence_references: list[EvidenceProvenanceRef] = Field(default_factory=list)
    verification_status: Optional[VerificationStatus] = None
    requires_manual_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    provenance: Optional[ProvenanceRecord] = None

    @field_validator("source_policy_id", mode="before")
    @classmethod
    def _default_policy_id(cls, value: object) -> str:
        return _coerce_not_specified(value)


class CaseMeasurement(_RuleBaseModel):
    """A quantitative measurement or duration supplied for case evaluation."""

    value: Union[float, int, str]
    unit: str = NOT_SPECIFIED
    metric_concept: Optional[str] = None

    @field_validator("unit", mode="before")
    @classmethod
    def _default_unit(cls, value: object) -> str:
        return _coerce_not_specified(value)


class CaseInformation(BaseModel):
    """Caller-supplied patient or case facts evaluated against policy rules."""

    model_config = ConfigDict(str_strip_whitespace=True)

    case_id: str = "case_001"
    age: Optional[float] = Field(default=None, ge=0)
    age_unit: str = "years"
    clinical_conditions: list[str] = Field(default_factory=list)
    procedures: list[str] = Field(default_factory=list)
    treatments: list[str] = Field(default_factory=list)
    previous_treatments: list[str] = Field(default_factory=list)
    treatment_durations: dict[str, Union[CaseMeasurement, float, int, str]] = Field(
        default_factory=dict
    )
    symptom_duration: Optional[Union[CaseMeasurement, float, int, str]] = None
    measurements: dict[str, Union[CaseMeasurement, float, int, str]] = Field(
        default_factory=dict
    )
    prior_authorization_obtained: Optional[bool] = None
    documentation_provided: list[str] = Field(default_factory=list)
    billing_codes: list[str] = Field(default_factory=list)
    service_frequency_count: Optional[int] = Field(default=None, ge=0)
    service_frequency_period_months: Optional[int] = Field(default=None, ge=1)
    exclusions_present: list[str] = Field(default_factory=list)
    is_emergency: Optional[bool] = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class ConditionEvaluationResult(_RuleBaseModel):
    """Outcome of evaluating a single `RuleCondition`."""

    condition_id: str = Field(..., min_length=1)
    condition_type: ConditionType
    description: str = Field(..., min_length=1)
    truth_value: TruthValue
    status: EvaluationStatus
    actual_value: Optional[str] = None
    required_value: Optional[str] = None
    explanation: str = Field(..., min_length=1)
    missing_information: list[str] = Field(default_factory=list)
    requires_manual_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)


class RuleEvaluationResult(_RuleBaseModel):
    """Complete deterministic evaluation outcome for a single `PolicyRule`."""

    rule_id: str = Field(..., min_length=1)
    policy_id: str = NOT_SPECIFIED
    rule_type: RuleType
    original_statement: str = Field(..., min_length=1)
    evaluation_status: EvaluationStatus
    logical_operator: LogicalOperator
    evaluated_conditions: list[ConditionEvaluationResult] = Field(default_factory=list)
    actual_supplied_values: dict[str, str] = Field(default_factory=dict)
    required_values: list[str] = Field(default_factory=list)
    explanation: str = Field(..., min_length=1)
    supporting_evidence_references: list[EvidenceProvenanceRef] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    requires_manual_review: bool = False
    manual_review_reasons: list[str] = Field(default_factory=list)
    verification_status: Optional[VerificationStatus] = None
    source_provenance: Optional[ProvenanceRecord] = None


class PolicyEvaluationReport(_RuleBaseModel):
    """Structured per-policy evaluation report (no fabricated coverage approval decisions)."""

    policy_id: str = NOT_SPECIFIED
    total_rules_evaluated: int = Field(default=0, ge=0)
    satisfied_rules: int = Field(default=0, ge=0)
    not_satisfied_rules: int = Field(default=0, ge=0)
    partially_satisfied_rules: int = Field(default=0, ge=0)
    insufficient_information_rules: int = Field(default=0, ge=0)
    manual_review_rules: int = Field(default=0, ge=0)
    results: list[RuleEvaluationResult] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    evidence_and_provenance_references: list[EvidenceProvenanceRef] = Field(default_factory=list)
    disclaimer: str = (
        "Policy-condition evaluation only; not a clinical appropriateness determination "
        "or final insurance coverage adjudication."
    )


class RuleValidationIssue(_RuleBaseModel):
    """A rule validation error or warning identified by `RuleValidator`."""

    severity: Literal["error", "warning"]
    code: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    rule_ids: list[str] = Field(default_factory=list)
    node_ids: list[str] = Field(default_factory=list)
    requires_manual_review: bool = True


class RuleValidationReport(_RuleBaseModel):
    """Structured validation outcome for constructed `PolicyRule` objects."""

    is_valid: bool
    status: Literal["valid", "valid_with_warnings", "invalid"]
    errors: list[RuleValidationIssue] = Field(default_factory=list)
    warnings: list[RuleValidationIssue] = Field(default_factory=list)
    affected_rule_ids: list[str] = Field(default_factory=list)
    manual_review_recommendations: list[str] = Field(default_factory=list)


class EngineEvaluationReport(_RuleBaseModel):
    """Top-level report returned by `PolicyRuleEngine.evaluate`."""

    engine_version: str = "1.0.0"
    case_id: str
    evaluated_at_utc: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    policy_ids: list[str] = Field(default_factory=list)
    policy_reports: list[PolicyEvaluationReport] = Field(default_factory=list)
    total_rules_evaluated: int = Field(default=0, ge=0)
    rule_validation: Optional[RuleValidationReport] = None
    disclaimer: str = (
        "Policy-condition evaluation only; not a clinical appropriateness determination "
        "or final insurance coverage adjudication."
    )
