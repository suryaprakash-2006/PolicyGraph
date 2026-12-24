"""Pydantic data models for PolicyGraph Sentinel Module 5 (Policy Reasoning Graph).

Reuses Module 1 (`NOT_SPECIFIED`), Module 2 (`VerificationStatus`), Module 3
(`NormalizedTermMapping`), and Module 4 (`MatchClassification`) types without
modifying any previous module interfaces.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from normalization.normalization_schema import NormalizedTermMapping
from schemas.policy_schema import NOT_SPECIFIED, _coerce_not_specified
from semantic_matching.matching_schema import MatchClassification
from verification.verification_schema import VerificationStatus


class NodeType(str, Enum):
    """Canonical node types in the Policy Reasoning Graph."""

    POLICY = "POLICY"
    CLINICAL_CONDITION = "CLINICAL_CONDITION"
    PROCEDURE = "PROCEDURE"
    TREATMENT = "TREATMENT"
    COVERAGE_REQUIREMENT = "COVERAGE_REQUIREMENT"
    ELIGIBILITY_CRITERION = "ELIGIBILITY_CRITERION"
    AUTHORIZATION_REQUIREMENT = "AUTHORIZATION_REQUIREMENT"
    EXCLUSION = "EXCLUSION"
    PAYMENT_CONDITION = "PAYMENT_CONDITION"
    EVIDENCE = "EVIDENCE"
    POLICY_STATEMENT = "POLICY_STATEMENT"
    CLINICAL_METRIC = "CLINICAL_METRIC"


class RelationshipType(str, Enum):
    """Canonical directed relationship types in the Policy Reasoning Graph."""

    CONTAINS = "CONTAINS"
    APPLIES_TO = "APPLIES_TO"
    REQUIRES = "REQUIRES"
    COVERS = "COVERS"
    EXCLUDES = "EXCLUDES"
    TREATS = "TREATS"
    HAS_THRESHOLD = "HAS_THRESHOLD"
    HAS_DURATION = "HAS_DURATION"
    REQUIRES_AUTHORIZATION = "REQUIRES_AUTHORIZATION"
    SUPPORTED_BY = "SUPPORTED_BY"
    VERIFIED_BY = "VERIFIED_BY"
    SEMANTICALLY_MATCHES = "SEMANTICALLY_MATCHES"
    PARTIALLY_MATCHES = "PARTIALLY_MATCHES"
    RELATED_TO = "RELATED_TO"
    DIFFERS_FROM = "DIFFERS_FROM"
    UNRESOLVED_MATCH = "UNRESOLVED_MATCH"


class _GraphBaseModel(BaseModel):
    """Strict shared base model for all Module 5 graph schemas."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        use_enum_values=False,
    )


class EvidenceProvenanceRef(_GraphBaseModel):
    """Reference linking a graph node or edge to its original supporting evidence."""

    evidence_id: Optional[str] = None
    evidence_node_id: Optional[str] = None
    quote: str = Field(..., min_length=1)
    page_number: Optional[int] = Field(default=None, ge=1)
    section: str = NOT_SPECIFIED
    source_document_name: str = NOT_SPECIFIED
    char_start: Optional[int] = Field(default=None, ge=0)
    char_end: Optional[int] = Field(default=None, ge=0)
    verified_in_source: Optional[bool] = None

    @field_validator("section", "source_document_name", mode="before")
    @classmethod
    def _default_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)


class ProvenanceRecord(_GraphBaseModel):
    """Full cross-module provenance attached to a graph node or relationship."""

    policy_id: str = NOT_SPECIFIED
    statement_id: Optional[str] = None
    field_path: str = NOT_SPECIFIED
    original_statement: Optional[str] = None
    normalized_statement: Optional[str] = None
    evidence_refs: list[EvidenceProvenanceRef] = Field(default_factory=list)
    verification_status: Optional[VerificationStatus] = None
    verification_reasons: list[str] = Field(default_factory=list)
    normalization_mappings: list[NormalizedTermMapping] = Field(default_factory=list)
    matching_result_id: Optional[str] = None
    matching_classification: Optional[MatchClassification] = None

    @field_validator("policy_id", "field_path", mode="before")
    @classmethod
    def _default_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)


class GraphNode(_GraphBaseModel):
    """Validated node representation inside the Policy Reasoning Graph."""

    node_id: str = Field(..., min_length=1)
    node_type: NodeType
    display_name: str = Field(..., min_length=1)
    normalized_name: Optional[str] = None
    original_terminology: list[str] = Field(default_factory=list)
    concept_id: Optional[str] = None
    source_policy_id: str = NOT_SPECIFIED
    statement_id: Optional[str] = None
    attributes: dict[str, Any] = Field(default_factory=dict)
    evidence_references: list[EvidenceProvenanceRef] = Field(default_factory=list)
    verification_status: Optional[VerificationStatus] = None
    confidence_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    confidence_is_calibrated: bool = False
    requires_manual_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    provenance: Optional[ProvenanceRecord] = None

    @field_validator("source_policy_id", mode="before")
    @classmethod
    def _default_policy_id(cls, value: object) -> str:
        return _coerce_not_specified(value)


class GraphRelationship(_GraphBaseModel):
    """Validated directed relationship representation inside the Policy Reasoning Graph."""

    relationship_id: str = Field(..., min_length=1)
    source_node_id: str = Field(..., min_length=1)
    target_node_id: str = Field(..., min_length=1)
    relationship_type: RelationshipType
    source_policy_id: str = NOT_SPECIFIED
    evidence_references: list[EvidenceProvenanceRef] = Field(default_factory=list)
    confidence_score: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    confidence_is_calibrated: bool = False
    explanation: str = NOT_SPECIFIED
    attributes: dict[str, Any] = Field(default_factory=dict)
    requires_manual_review: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    provenance: Optional[ProvenanceRecord] = None

    @field_validator("source_policy_id", "explanation", mode="before")
    @classmethod
    def _default_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)


class GraphValidationIssue(_GraphBaseModel):
    """A single validation error or warning identified by `GraphValidator`."""

    severity: Literal["error", "warning"]
    code: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    node_ids: list[str] = Field(default_factory=list)
    relationship_ids: list[str] = Field(default_factory=list)
    requires_manual_review: bool = True


class GraphValidationReport(_GraphBaseModel):
    """Structured validation outcome without silently dropping invalid entries."""

    is_valid: bool
    status: Literal["valid", "valid_with_warnings", "invalid"]
    errors: list[GraphValidationIssue] = Field(default_factory=list)
    warnings: list[GraphValidationIssue] = Field(default_factory=list)
    affected_node_ids: list[str] = Field(default_factory=list)
    affected_relationship_ids: list[str] = Field(default_factory=list)
    manual_review_recommendations: list[str] = Field(default_factory=list)


class PolicyGraphSummary(_GraphBaseModel):
    """Aggregate summary statistics for a `SerializedPolicyGraph`."""

    total_nodes: int = Field(default=0, ge=0)
    total_relationships: int = Field(default=0, ge=0)
    policy_count: int = Field(default=0, ge=0)
    node_counts_by_type: dict[str, int] = Field(default_factory=dict)
    relationship_counts_by_type: dict[str, int] = Field(default_factory=dict)
    manual_review_nodes_count: int = Field(default=0, ge=0)
    manual_review_relationships_count: int = Field(default=0, ge=0)


class SerializedPolicyGraph(_GraphBaseModel):
    """JSON-serializable snapshot of a validated Policy Reasoning Graph."""

    graph_version: str = "1.0.0"
    created_at_utc: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    policy_ids: list[str] = Field(default_factory=list)
    summary: PolicyGraphSummary
    nodes: list[GraphNode] = Field(default_factory=list)
    relationships: list[GraphRelationship] = Field(default_factory=list)
    validation: Optional[GraphValidationReport] = None
