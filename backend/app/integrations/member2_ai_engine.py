from __future__ import annotations

from abc import ABC, abstractmethod

import httpx

from app.core.config import Settings
from app.core.exceptions import IntegrationUnavailableError
from app.integrations.mock_data.seed_dataset import (
    build_mock_member2_comparisons,
    build_mock_member2_extractions,
    build_mock_reasoning_graph,
)
from app.schemas.common import HealthComponent
from app.schemas.integrations import (
    M2ComparisonBundle,
    M2PolicyVersionExtraction,
)
from app.schemas.reasoning_graph import ReasoningGraphOut


class Member2AIEngineAdapter(ABC):
    """Contract interface for Member 2's Groq extraction, rule engine, and Neo4j graph store."""

    mode: str

    @abstractmethod
    def fetch_extractions(self) -> list[M2PolicyVersionExtraction]:
        """Return verified/typed extractions and evidence verification outputs."""

    @abstractmethod
    def fetch_comparisons(self) -> list[M2ComparisonBundle]:
        """Return rule-engine comparison matrices and detected policy variations."""

    @abstractmethod
    def fetch_reasoning_graph(
        self,
        *,
        policy_id: str,
        policy_code: str,
        payer_name: str,
        version_label: str | None,
        neo4j_graph_id: str | None,
    ) -> ReasoningGraphOut | None:
        """Retrieve a React Flow-ready Policy Reasoning Graph from Neo4j (not duplicated in PG)."""

    @abstractmethod
    def health(self) -> HealthComponent:
        """Report upstream AI extraction / rule engine service status."""

    @abstractmethod
    def neo4j_health(self) -> HealthComponent:
        """Report Neo4j reasoning graph store status."""


class MockMember2AIEngineAdapter(Member2AIEngineAdapter):
    """Temporary mock adapter returning clearly labeled MOCK extractions, diffs, and graphs."""

    mode = "mock"

    def fetch_extractions(self) -> list[M2PolicyVersionExtraction]:
        return build_mock_member2_extractions()

    def fetch_comparisons(self) -> list[M2ComparisonBundle]:
        return build_mock_member2_comparisons()

    def fetch_reasoning_graph(
        self,
        *,
        policy_id: str,
        policy_code: str,
        payer_name: str,
        version_label: str | None,
        neo4j_graph_id: str | None,
    ) -> ReasoningGraphOut | None:
        return build_mock_reasoning_graph(
            policy_id=policy_id,
            policy_code=policy_code,
            payer_name=payer_name,
            version_label=version_label,
            neo4j_graph_id=neo4j_graph_id,
        )

    def health(self) -> HealthComponent:
        return HealthComponent(
            status="mock",
            detail="Using MockMember2AIEngineAdapter (synthetic Groq/rule-engine outputs).",
        )

    def neo4j_health(self) -> HealthComponent:
        return HealthComponent(
            status="mock",
            detail="Graphs served via MockMember2AIEngineAdapter (live Neo4j not yet connected).",
        )


class HttpNeo4jMember2Adapter(Member2AIEngineAdapter):
    """HTTP client adapter for Member 2's live extraction, rule engine, and Neo4j graph API."""

    mode = "http"

    def __init__(self, base_url: str, neo4j_uri: str, timeout_seconds: float = 10.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.neo4j_uri = neo4j_uri
        self.timeout_seconds = timeout_seconds

    def fetch_extractions(self) -> list[M2PolicyVersionExtraction]:
        url = f"{self.base_url}/api/v1/extractions"
        try:
            response = httpx.get(url, timeout=self.timeout_seconds)
            response.raise_for_status()
            return [M2PolicyVersionExtraction.model_validate(item) for item in response.json()]
        except Exception as exc:
            raise IntegrationUnavailableError(
                f"Member 2 extraction service unavailable at {url}.",
                details={"error": str(exc)},
            ) from exc

    def fetch_comparisons(self) -> list[M2ComparisonBundle]:
        url = f"{self.base_url}/api/v1/comparisons"
        try:
            response = httpx.get(url, timeout=self.timeout_seconds)
            response.raise_for_status()
            return [M2ComparisonBundle.model_validate(item) for item in response.json()]
        except Exception as exc:
            raise IntegrationUnavailableError(
                f"Member 2 comparison service unavailable at {url}.",
                details={"error": str(exc)},
            ) from exc

    def fetch_reasoning_graph(
        self,
        *,
        policy_id: str,
        policy_code: str,
        payer_name: str,
        version_label: str | None,
        neo4j_graph_id: str | None,
    ) -> ReasoningGraphOut | None:
        url = f"{self.base_url}/api/v1/reasoning-graph/{policy_code}"
        try:
            response = httpx.get(url, timeout=self.timeout_seconds)
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return ReasoningGraphOut.model_validate(response.json())
        except IntegrationUnavailableError:
            raise
        except Exception as exc:
            raise IntegrationUnavailableError(
                f"Member 2 Neo4j reasoning graph API failed for '{policy_code}'.",
                details={"error": str(exc)},
            ) from exc

    def health(self) -> HealthComponent:
        url = f"{self.base_url}/api/v1/health"
        try:
            response = httpx.get(url, timeout=min(self.timeout_seconds, 3.0))
            if response.status_code == 200:
                return HealthComponent(status="ok", detail=f"Connected to {self.base_url}")
            return HealthComponent(
                status="degraded", detail=f"Unexpected HTTP {response.status_code} from {url}"
            )
        except Exception as exc:
            return HealthComponent(status="unavailable", detail=f"{url} unreachable: {exc}")

    def neo4j_health(self) -> HealthComponent:
        return HealthComponent(
            status="degraded",
            detail=f"Delegated to Member 2 API ({self.base_url}) targeting {self.neo4j_uri}",
        )


def get_member2_adapter(settings: Settings) -> Member2AIEngineAdapter:
    if settings.member2_adapter_mode == "http":
        return HttpNeo4jMember2Adapter(
            base_url=settings.member2_base_url,
            neo4j_uri=settings.neo4j_uri,
            timeout_seconds=settings.member2_timeout_seconds,
        )
    return MockMember2AIEngineAdapter()
