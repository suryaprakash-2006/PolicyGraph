from __future__ import annotations

from abc import ABC, abstractmethod

import httpx

from app.core.config import Settings
from app.core.exceptions import IntegrationUnavailableError
from app.integrations.mock_data.seed_dataset import build_mock_member1_policies
from app.schemas.common import HealthComponent
from app.schemas.integrations import M1PolicyDocumentBundle


class Member1IngestionAdapter(ABC):
    """Contract interface for Member 1's document ingestion and versioning pipeline."""

    mode: str

    @abstractmethod
    def fetch_policies(self) -> list[M1PolicyDocumentBundle]:
        """Return ingested policy bundles with versions, hashes, URLs and page passages."""

    @abstractmethod
    def fetch_policy(self, policy_code: str) -> M1PolicyDocumentBundle | None:
        """Return a single ingested policy bundle by policy code."""

    @abstractmethod
    def health(self) -> HealthComponent:
        """Report upstream ingestion module availability."""


class MockMember1IngestionAdapter(Member1IngestionAdapter):
    """Temporary mock adapter returning clearly labeled MOCK policy document bundles."""

    mode = "mock"

    def fetch_policies(self) -> list[M1PolicyDocumentBundle]:
        return build_mock_member1_policies()

    def fetch_policy(self, policy_code: str) -> M1PolicyDocumentBundle | None:
        for bundle in build_mock_member1_policies():
            if bundle.policy_code == policy_code:
                return bundle
        return None

    def health(self) -> HealthComponent:
        return HealthComponent(
            status="mock",
            detail="Using MockMember1IngestionAdapter (synthetic placeholder policy metadata).",
        )


class HttpMember1IngestionAdapter(Member1IngestionAdapter):
    """HTTP client adapter for Member 1's live ingestion service."""

    mode = "http"

    def __init__(self, base_url: str, timeout_seconds: float = 10.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    def fetch_policies(self) -> list[M1PolicyDocumentBundle]:
        url = f"{self.base_url}/api/v1/ingested-policies"
        try:
            response = httpx.get(url, timeout=self.timeout_seconds)
            response.raise_for_status()
            payload = response.json()
            return [M1PolicyDocumentBundle.model_validate(item) for item in payload]
        except Exception as exc:
            raise IntegrationUnavailableError(
                f"Member 1 ingestion service unavailable at {url}.",
                details={"error": str(exc)},
            ) from exc

    def fetch_policy(self, policy_code: str) -> M1PolicyDocumentBundle | None:
        url = f"{self.base_url}/api/v1/ingested-policies/{policy_code}"
        try:
            response = httpx.get(url, timeout=self.timeout_seconds)
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return M1PolicyDocumentBundle.model_validate(response.json())
        except IntegrationUnavailableError:
            raise
        except Exception as exc:
            raise IntegrationUnavailableError(
                f"Member 1 ingestion lookup failed for '{policy_code}'.",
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


def get_member1_adapter(settings: Settings) -> Member1IngestionAdapter:
    if settings.member1_adapter_mode == "http":
        return HttpMember1IngestionAdapter(
            base_url=settings.member1_base_url,
            timeout_seconds=settings.member1_timeout_seconds,
        )
    return MockMember1IngestionAdapter()
