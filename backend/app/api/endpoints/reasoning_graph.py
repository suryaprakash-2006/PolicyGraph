from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_m2_adapter
from app.core.database import get_db
from app.integrations.member2_ai_engine import Member2AIEngineAdapter
from app.schemas.common import ErrorResponse
from app.schemas.reasoning_graph import ReasoningGraphOut
from app.services.reasoning_graph_service import ReasoningGraphService

router = APIRouter(prefix="/reasoning-graph", tags=["Policy Reasoning"])


@router.get(
    "/{policy_id}",
    response_model=ReasoningGraphOut,
    responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
    summary="Fetch React Flow Policy Reasoning Graph from Member 2 Neo4j adapter",
)
def get_reasoning_graph(
    policy_id: str,
    db: Session = Depends(get_db),
    member2: Member2AIEngineAdapter = Depends(get_m2_adapter),
) -> ReasoningGraphOut:
    return ReasoningGraphService(db, member2).get_graph_for_policy(policy_id)
