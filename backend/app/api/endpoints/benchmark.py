from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.enums import VariationCategory, VariationVerificationStatus
from app.schemas.benchmark import (
    BenchmarkCompareOut,
    BenchmarkOverviewOut,
    VariationsListOut,
)
from app.schemas.common import ErrorResponse
from app.services.benchmark_service import BenchmarkService

router = APIRouter(prefix="/benchmark", tags=["Benchmarking"])


@router.get(
    "/overview",
    response_model=BenchmarkOverviewOut,
    summary="Get high-level KPIs and benchmarking summary metrics",
)
def get_overview(db: Session = Depends(get_db)) -> BenchmarkOverviewOut:
    return BenchmarkService(db).get_overview()


@router.get(
    "/compare",
    response_model=BenchmarkCompareOut,
    responses={404: {"model": ErrorResponse}},
    summary="Compare multiple payers across comparable criteria",
)
def compare_policies(
    comparison_id: str | None = Query(default=None),
    service_category: str | None = Query(default=None),
    payer_ids: list[str] | None = Query(default=None),
    db: Session = Depends(get_db),
) -> BenchmarkCompareOut:
    return BenchmarkService(db).compare_policies(
        comparison_id=comparison_id,
        service_category=service_category,
        payer_ids=payer_ids,
    )


@router.get(
    "/variations",
    response_model=VariationsListOut,
    summary="List detected cross-payer policy variations",
)
def list_variations(
    comparison_id: str | None = Query(default=None),
    category: VariationCategory | None = Query(default=None),
    verification_status: VariationVerificationStatus | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
) -> VariationsListOut:
    return BenchmarkService(db).list_variations(
        comparison_id=comparison_id,
        category=category.value if category else None,
        verification_status=verification_status.value if verification_status else None,
        search=search,
    )
