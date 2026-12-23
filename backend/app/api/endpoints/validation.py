from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.enums import ValidationArea
from app.schemas.validation import ValidationMetricsResponse
from app.services.validation_service import ValidationService

router = APIRouter(prefix="/validation", tags=["Validation"])


@router.get(
    "/metrics",
    response_model=ValidationMetricsResponse,
    summary="List validation metrics (unmeasured entries stay null with explicit status)",
)
def get_validation_metrics(
    area: ValidationArea | None = Query(default=None),
    db: Session = Depends(get_db),
) -> ValidationMetricsResponse:
    return ValidationService(db).list_metrics(area=area.value if area else None)
