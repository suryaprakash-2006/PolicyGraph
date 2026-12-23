from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import ChangeType, PayerType
from app.schemas.common import ORMModel


class PayerOut(ORMModel):
    id: str
    code: str
    name: str
    payer_type: PayerType
    jurisdiction: str
    line_of_business: str
    website_url: str | None = None
    is_mock: bool


class RequirementChangeItem(BaseModel):
    field: str
    label: str
    previous_value: Any = None
    new_value: Any = None
    change_kind: str = Field(
        description="added | removed | modified | clarified"
    )
    impact_note: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)


class StructuredDiffOut(BaseModel):
    has_requirement_changes: bool = False
    has_wording_changes: bool = False
    changed_requirements: list[RequirementChangeItem] = Field(default_factory=list)
    wording_changes: list[str] = Field(default_factory=list)


class PolicyVersionOut(ORMModel):
    id: str
    policy_id: str
    version_label: str
    version_number: int
    is_current: bool
    effective_date: date
    publication_date: date | None = None
    retrieval_date: date
    source_url: str
    source_document_id: str
    document_hash: str
    change_type: ChangeType
    change_summary: str
    structured_snapshot: dict[str, Any]
    structured_diff: StructuredDiffOut
    text_diff_summary: str | None = None
    is_mock: bool
    created_at: datetime


class PolicySummaryOut(BaseModel):
    id: str
    policy_code: str
    payer: PayerOut
    title: str
    service_category: str
    procedure_codes: list[str]
    product_line: str
    jurisdiction: str
    population: str
    current_version: str | None = None
    effective_date: date | None = None
    source_url: str | None = None
    version_count: int = 0
    evidence_count: int = 0
    neo4j_graph_id: str | None = None
    is_active: bool
    is_mock: bool


class PolicyDetailOut(PolicySummaryOut):
    applicability_context: dict[str, Any]
    current_version_record: PolicyVersionOut | None = None
    created_at: datetime
    updated_at: datetime


class PolicyVersionsResponse(BaseModel):
    policy_id: str
    policy_code: str
    payer_name: str
    title: str
    versions: list[PolicyVersionOut]
    total_versions: int
    requirement_change_count: int
    wording_only_count: int
    is_mock: bool
