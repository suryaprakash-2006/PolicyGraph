from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.enums import EvidenceVerificationStatus
from app.schemas.common import ErrorResponse
from app.schemas.evidence import EvidenceReferenceOut
from app.services.evidence_service import EvidenceService

router = APIRouter(prefix="/evidence", tags=["Evidence"])


@router.get(
    "",
    response_model=list[EvidenceReferenceOut],
    summary="List and search stored evidence references",
)
def list_evidence(
    policy_id: str | None = Query(default=None),
    verification_status: EvidenceVerificationStatus | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
) -> list[EvidenceReferenceOut]:
    return EvidenceService(db).list_evidence(
        policy_id=policy_id,
        verification_status=verification_status.value if verification_status else None,
        search=search,
    )


@router.get(
    "/{evidence_id}",
    response_model=EvidenceReferenceOut,
    responses={404: {"model": ErrorResponse}},
    summary="Retrieve a specific evidence passage and its verification status",
)
def get_evidence(evidence_id: str, db: Session = Depends(get_db)) -> EvidenceReferenceOut:
    return EvidenceService(db).get_evidence(evidence_id)
