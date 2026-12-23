from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.integrations.member2_ai_engine import Member2AIEngineAdapter
from app.repositories.policy_repo import PolicyRepository
from app.schemas.reasoning_graph import ReasoningGraphOut


class ReasoningGraphService:
    """Fetches Policy Reasoning Graphs from Member 2's Neo4j adapter (no PG graph duplication)."""

    def __init__(self, db: Session, member2_adapter: Member2AIEngineAdapter) -> None:
        self.policy_repo = PolicyRepository(db)
        self.member2_adapter = member2_adapter

    def get_graph_for_policy(self, policy_id_or_code: str) -> ReasoningGraphOut:
        policy = self.policy_repo.get_policy(policy_id_or_code)
        if not policy:
            raise NotFoundError(f"Policy '{policy_id_or_code}' was not found.")
        current_ver = None
        if policy.versions:
            current_ver = next((v for v in policy.versions if v.is_current), policy.versions[0])
        graph = self.member2_adapter.fetch_reasoning_graph(
            policy_id=policy.id,
            policy_code=policy.policy_code,
            payer_name=policy.payer.name,
            version_label=current_ver.version_label if current_ver else None,
            neo4j_graph_id=policy.neo4j_graph_id,
        )
        if not graph:
            raise NotFoundError(
                f"No Neo4j reasoning graph found for policy '{policy.policy_code}'."
            )
        return graph
