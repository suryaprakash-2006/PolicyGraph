from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_m1_adapter, get_m2_adapter
from app.core.config import Settings, get_settings
from app.core.database import check_database_connection, get_db
from app.integrations.member1_ingestion import Member1IngestionAdapter
from app.integrations.member2_ai_engine import Member2AIEngineAdapter
from app.schemas.common import HealthComponent, HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, summary="Service and dependency health")
def get_health(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    member1: Member1IngestionAdapter = Depends(get_m1_adapter),
    member2: Member2AIEngineAdapter = Depends(get_m2_adapter),
) -> HealthResponse:
    db_ok, db_err = check_database_connection(db)
    m1_status = member1.health()
    m2_status = member2.health()
    neo4j_status = member2.neo4j_health()

    overall_ok = (
        db_ok
        and m1_status.status in ("ok", "mock")
        and m2_status.status in ("ok", "mock")
    )

    return HealthResponse(
        status="ok" if overall_ok else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        timestamp=datetime.now(UTC),
        database=HealthComponent(
            status="ok" if db_ok else "unavailable",
            detail=f"Connected ({settings.database_dialect})" if db_ok else db_err,
        ),
        member1_ingestion=m1_status,
        member2_ai_engine=m2_status,
        neo4j_graph_store=neo4j_status,
        mock_data_active=settings.is_mock_mode,
    )
