from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.enums import PayerType
from app.schemas.common import ErrorResponse, PaginatedResponse
from app.schemas.policy import PolicyDetailOut, PolicySummaryOut, PolicyVersionsResponse
from app.services.policy_service import PolicyService

router = APIRouter(prefix="/policies", tags=["Policies"])


@router.get(
    "",
    response_model=PaginatedResponse[PolicySummaryOut],
    summary="List and filter tracked policies",
)
def list_policies(
    search: str | None = Query(default=None, max_length=120),
    payer_id: str | None = Query(default=None),
    payer_type: PayerType | None = Query(default=None),
    service_category: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> PaginatedResponse[PolicySummaryOut]:
    return PolicyService(db).list_policies(
        search=search,
        payer_id=payer_id,
        payer_type=payer_type.value if payer_type else None,
        service_category=service_category,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/{policy_id}",
    response_model=PolicyDetailOut,
    responses={404: {"model": ErrorResponse}},
    summary="Get full details for a policy",
)
def get_policy(policy_id: str, db: Session = Depends(get_db)) -> PolicyDetailOut:
    return PolicyService(db).get_policy(policy_id)


@router.get(
    "/{policy_id}/versions",
    response_model=PolicyVersionsResponse,
    responses={404: {"model": ErrorResponse}},
    summary="Get version history distinguishing wording vs requirement changes",
)
def get_policy_versions(policy_id: str, db: Session = Depends(get_db)) -> PolicyVersionsResponse:
    return PolicyService(db).get_policy_versions(policy_id)
