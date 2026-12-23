from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.enums import (
    EvidenceCompleteness,
    ReviewPriority,
    ReviewStatusValue,
    VariationCategory,
)
from app.schemas.common import ErrorResponse
from app.schemas.payment_integrity import (
    InsightDetailOut,
    InsightsListOut,
    InsightStatusUpdateIn,
)
from app.services.insight_engine import PaymentIntegrityInsightEngine

router = APIRouter(prefix="/payment-integrity", tags=["Payment Integrity"])


@router.get(
    "/insights",
    response_model=InsightsListOut,
    summary="List prioritized potential Payment Integrity review leads",
)
def list_insights(
    category: VariationCategory | None = Query(default=None),
    priority: ReviewPriority | None = Query(default=None),
    status: ReviewStatusValue | None = Query(default=None),
    evidence_completeness: EvidenceCompleteness | None = Query(default=None),
    payer: str | None = Query(default=None, max_length=120),
    search: str | None = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
) -> InsightsListOut:
    return PaymentIntegrityInsightEngine(db).list_insights(
        category=category.value if category else None,
        priority=priority.value if priority else None,
        status=status.value if status else None,
        evidence_completeness=evidence_completeness.value if evidence_completeness else None,
        payer=payer,
        search=search,
    )


@router.get(
    "/insights/{insight_id}",
    response_model=InsightDetailOut,
    responses={404: {"model": ErrorResponse}},
    summary="Retrieve full review lead rationale, score breakdown, evidence, and audit history",
)
def get_insight(insight_id: str, db: Session = Depends(get_db)) -> InsightDetailOut:
    return PaymentIntegrityInsightEngine(db).get_insight_detail(insight_id)


@router.patch(
    "/insights/{insight_id}/status",
    response_model=InsightDetailOut,
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    summary="Update human review status with required reviewer attribution and rationale",
)
def update_insight_status(
    insight_id: str,
    payload: InsightStatusUpdateIn,
    db: Session = Depends(get_db),
) -> InsightDetailOut:
    return PaymentIntegrityInsightEngine(db).update_status(insight_id, payload)
