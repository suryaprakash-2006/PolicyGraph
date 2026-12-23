from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import (
    ApplicabilityStatus,
    ComparisonStatus,
    SeveritySignal,
    VariationCategory,
    VariationVerificationStatus,
)


class CategoryCount(BaseModel):
    category: str
    label: str
    count: int


class PriorityCount(BaseModel):
    priority: str
    count: int


class StatusCount(BaseModel):
    status: str
    count: int


class BenchmarkOverviewOut(BaseModel):
    payer_count: int
    commercial_payer_count: int
    medicare_baseline_count: int
    policy_count: int
    policy_version_count: int
    comparison_count: int
    variation_count: int
    verified_variation_count: int
    insight_count: int
    pending_review_count: int
    high_priority_count: int
    evidence_reference_count: int
    incomplete_evidence_count: int
    variations_by_category: list[CategoryCount]
    insights_by_priority: list[PriorityCount]
    insights_by_status: list[StatusCount]
    applicability_summary: dict[str, Any]
    mock_data_active: bool


class ComparisonPolicyColumn(BaseModel):
    policy_id: str
    policy_code: str
    payer_id: str
    payer_name: str
    payer_type: str
    version_label: str | None = None
    effective_date: str | None = None
    jurisdiction: str
    product_line: str


class ComparisonCellOut(BaseModel):
    policy_id: str
    payer_name: str
    status: ComparisonStatus
    normalized_value: str
    display_summary: str
    evidence_ids: list[str] = Field(default_factory=list)
    notes: str | None = None


class ComparisonRowOut(BaseModel):
    criterion_key: str
    criterion_label: str
    category: VariationCategory
    row_status: ComparisonStatus
    cells: list[ComparisonCellOut]


class BenchmarkCompareOut(BaseModel):
    comparison_id: str
    comparison_key: str
    title: str
    service_category: str
    procedure_codes: list[str]
    baseline_policy_id: str | None = None
    baseline_label: str
    applicability_aligned: bool
    applicability_notes: str
    columns: list[ComparisonPolicyColumn]
    rows: list[ComparisonRowOut]
    summary_counts: dict[str, int]
    available_comparisons: list[dict[str, str]]
    is_mock: bool


class VariationPolicyDetail(BaseModel):
    payer_name: str
    policy_id: str
    policy_code: str
    version_label: str
    value: str
    status: ComparisonStatus
    evidence_ids: list[str] = Field(default_factory=list)


class PolicyVariationOut(BaseModel):
    id: str
    comparison_id: str
    variation_key: str
    service_reference: str
    criterion_key: str
    category: VariationCategory
    title: str
    description: str
    severity_signal: SeveritySignal
    applicability_status: ApplicabilityStatus
    verification_status: VariationVerificationStatus
    policy_details: list[VariationPolicyDetail]
    evidence_ids: list[str]
    rule_engine_flag: str | None = None
    linked_insight_id: str | None = None
    is_mock: bool


class VariationsListOut(BaseModel):
    items: list[PolicyVariationOut]
    total: int
    verified_count: int
    unverified_or_review_count: int
    mock_data_active: bool
