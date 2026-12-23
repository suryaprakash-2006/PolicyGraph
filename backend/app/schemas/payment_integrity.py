from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import (
    EvidenceCompleteness,
    ReviewPriority,
    ReviewStatusValue,
    VariationCategory,
)
from app.schemas.evidence import EvidenceReferenceOut


class InsightPolicyRef(BaseModel):
    policy_id: str
    policy_code: str
    payer_name: str
    version_label: str


class PriorityComponent(BaseModel):
    factor: str
    points: int
    max_points: int
    rationale: str


class PriorityBreakdown(BaseModel):
    total_score: int = Field(ge=0, le=100)
    priority_level: ReviewPriority
    rubric_version: str = "rule_rubric_v1"
    thresholds: dict[str, str] = Field(
        default_factory=lambda: {"high": ">= 70", "medium": "40 - 69", "low": "< 40"}
    )
    components: list[PriorityComponent]
    interpretation_note: str = (
        "Transparent review-priority heuristic only — not a fraud probability, "
        "proof of overpayment, or financial loss estimate."
    )


class ReviewStatusHistoryOut(BaseModel):
    id: str
    insight_id: str
    previous_status: ReviewStatusValue | None = None
    new_status: ReviewStatusValue
    reviewer_name: str
    rationale: str
    action_source: str
    created_at: datetime


class InsightSummaryOut(BaseModel):
    id: str
    insight_code: str
    variation_id: str
    payer_names: list[str]
    policy_refs: list[InsightPolicyRef]
    service_reference: str
    category: VariationCategory
    title: str
    variation_description: str
    supporting_evidence_ids: list[str]
    evidence_completeness: EvidenceCompleteness
    completeness_ratio: float = Field(ge=0.0, le=1.0)
    priority_score: int = Field(ge=0, le=100)
    priority_level: ReviewPriority
    current_status: ReviewStatusValue
    generated_by: str
    is_mock: bool
    created_at: datetime
    updated_at: datetime


class InsightDetailOut(InsightSummaryOut):
    why_it_may_matter: str
    suggested_questions: list[str]
    unknowns_and_limitations: list[str]
    priority_breakdown: PriorityBreakdown
    supporting_evidence: list[EvidenceReferenceOut]
    review_history: list[ReviewStatusHistoryOut]
    disclaimer: str = (
        "Potential review lead for human audit only. Does not establish fraud, "
        "confirmed overpayment, improper payment, or financial loss."
    )


class InsightsListOut(BaseModel):
    items: list[InsightSummaryOut]
    total: int
    pending_count: int
    high_priority_count: int
    mock_data_active: bool


class InsightStatusUpdateIn(BaseModel):
    new_status: ReviewStatusValue
    reviewer_name: str = Field(min_length=2, max_length=150)
    rationale: str = Field(min_length=5, max_length=2000)


class InsightFilterParams(BaseModel):
    category: VariationCategory | None = None
    priority: ReviewPriority | None = None
    status: ReviewStatusValue | None = None
    evidence_completeness: EvidenceCompleteness | None = None
    payer: str | None = None
    search: str | None = None
    extra: dict[str, Any] | None = None
