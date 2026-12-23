"""Strict Pydantic integration contracts for Member 1 and Member 2 upstream modules."""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import (
    ApplicabilityStatus,
    ChangeType,
    ComparisonStatus,
    EvidenceVerificationStatus,
    PayerType,
    SeveritySignal,
    VariationCategory,
    VariationVerificationStatus,
)
from app.schemas.policy import StructuredDiffOut
from app.schemas.reasoning_graph import ReasoningGraphOut

# ---------- Member 1: Data Ingestion & Document Processing ----------


class M1PayerMetadata(BaseModel):
    code: str
    name: str
    payer_type: PayerType
    jurisdiction: str
    line_of_business: str
    website_url: str | None = None


class M1ExtractedPagePassage(BaseModel):
    source_document_id: str
    page_number: int | None = None
    section_heading: str | None = None
    extracted_text: str


class M1PolicyVersionPayload(BaseModel):
    version_label: str
    version_number: int = Field(ge=1)
    is_current: bool = False
    effective_date: date
    publication_date: date | None = None
    retrieval_date: date
    source_url: str
    source_document_id: str
    document_hash: str = Field(min_length=64, max_length=64, description="SHA-256 hex digest")
    change_type: ChangeType
    change_summary: str
    text_diff_summary: str | None = None
    passages: list[M1ExtractedPagePassage] = Field(default_factory=list)


class M1PolicyDocumentBundle(BaseModel):
    """Canonical payload emitted by Member 1's ingestion pipeline."""

    payer: M1PayerMetadata
    policy_code: str
    title: str
    service_category: str
    procedure_codes: list[str]
    product_line: str
    jurisdiction: str
    population: str
    applicability_context: dict[str, Any] = Field(default_factory=dict)
    versions: list[M1PolicyVersionPayload]
    is_mock: bool = False


# ---------- Member 2: AI Extraction, Reasoning Graph & Rule Engine ----------


class M2NormalizedEntity(BaseModel):
    entity_type: str = Field(description="procedure | diagnosis | clinical_concept | modifier | limit")
    code: str | None = None
    code_system: str | None = None
    normalized_label: str
    source_text: str


class M2EvidenceVerification(BaseModel):
    evidence_id: str
    policy_code: str
    version_label: str
    source_document_id: str
    source_url: str
    page_number: int | None = None
    section_heading: str | None = None
    excerpt_text: str
    field_path: str | None = None
    quote_exists: bool | None = None
    quote_to_field_match: bool | None = None
    semantic_support: bool | None = None
    verification_status: EvidenceVerificationStatus
    verification_notes: str | None = None


class M2RuleEvaluationOutput(BaseModel):
    rule_id: str
    criterion_key: str
    logic_summary: str
    outcome: str = Field(description="satisfied | not_satisfied | unknown | needs_human_review")
    unsupported_or_ambiguous: bool = False
    evidence_ids: list[str] = Field(default_factory=list)


class M2PolicyVersionExtraction(BaseModel):
    policy_code: str
    version_label: str
    structured_snapshot: dict[str, Any]
    structured_diff: StructuredDiffOut
    normalized_entities: list[M2NormalizedEntity] = Field(default_factory=list)
    rule_outputs: list[M2RuleEvaluationOutput] = Field(default_factory=list)
    evidence_items: list[M2EvidenceVerification] = Field(default_factory=list)
    neo4j_graph_id: str


class M2ComparisonCell(BaseModel):
    policy_code: str
    payer_name: str
    status: ComparisonStatus
    normalized_value: str
    display_summary: str
    evidence_ids: list[str] = Field(default_factory=list)
    notes: str | None = None


class M2ComparisonRow(BaseModel):
    criterion_key: str
    criterion_label: str
    category: VariationCategory
    row_status: ComparisonStatus
    cells: list[M2ComparisonCell]


class M2VariationPolicyDetail(BaseModel):
    payer_name: str
    policy_code: str
    version_label: str
    value: str
    status: ComparisonStatus
    evidence_ids: list[str] = Field(default_factory=list)


class M2DetectedVariation(BaseModel):
    variation_key: str
    service_reference: str
    criterion_key: str
    category: VariationCategory
    title: str
    description: str
    severity_signal: SeveritySignal
    applicability_status: ApplicabilityStatus
    verification_status: VariationVerificationStatus
    policy_details: list[M2VariationPolicyDetail]
    evidence_ids: list[str]
    rule_engine_flag: str | None = None


class M2ComparisonBundle(BaseModel):
    comparison_key: str
    title: str
    service_category: str
    procedure_codes: list[str]
    baseline_policy_code: str | None = None
    baseline_label: str
    compared_policy_codes: list[str]
    applicability_aligned: bool
    applicability_notes: str
    criteria_matrix: list[M2ComparisonRow]
    variations: list[M2DetectedVariation]
    is_mock: bool = False


class M2GraphBundle(BaseModel):
    """Wrapper linking Neo4j graph payload returned by Member 2."""

    policy_code: str
    graph: ReasoningGraphOut
