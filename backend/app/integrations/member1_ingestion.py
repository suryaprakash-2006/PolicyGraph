from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path

import httpx
from pydantic import ValidationError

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


class FileMember1IngestionAdapter(Member1IngestionAdapter):
    """File-based adapter reading Member 1's exported m1_policy_bundles.json array.

    Enforces strict M1PolicyDocumentBundle validation: policies lacking a valid
    effective_date or 64-char SHA-256 document_hash are never fabricated or promoted.
    """

    mode = "file"

    def __init__(self, bundles_path: str | Path) -> None:
        self.bundles_path = Path(bundles_path)

    def _load_validated_bundles(self) -> list[M1PolicyDocumentBundle]:
        if not self.bundles_path.exists():
            raise IntegrationUnavailableError(
                f"Member 1 bundle file not found at '{self.bundles_path}'. "
                "Run `python -m ingestion.pipeline --registry data/source-registry/sources.json` first.",
            )
        try:
            raw = json.loads(self.bundles_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise IntegrationUnavailableError(
                f"Failed to read Member 1 bundle JSON at '{self.bundles_path}'.",
                details={"error": str(exc)},
            ) from exc

        if not isinstance(raw, list):
            raise IntegrationUnavailableError(
                f"Expected a JSON array of M1PolicyDocumentBundle records in '{self.bundles_path}'.",
            )

        bundles: list[M1PolicyDocumentBundle] = []
        for idx, item in enumerate(raw):
            try:
                bundle = M1PolicyDocumentBundle.model_validate(item)
            except ValidationError as exc:
                raise IntegrationUnavailableError(
                    f"Invalid M1PolicyDocumentBundle at index {idx} in '{self.bundles_path}'. "
                    "Records missing effective_date or valid SHA-256 hash cannot be ingested silently.",
                    details={"errors": exc.errors()},
                ) from exc
            bundles.append(bundle)
        return bundles

    def fetch_policies(self) -> list[M1PolicyDocumentBundle]:
        return self._load_validated_bundles()

    def fetch_policy(self, policy_code: str) -> M1PolicyDocumentBundle | None:
        for bundle in self._load_validated_bundles():
            if bundle.policy_code == policy_code:
                return bundle
        return None

    def health(self) -> HealthComponent:
        if not self.bundles_path.exists():
            return HealthComponent(
                status="unavailable",
                detail=(
                    f"Bundle file missing: {self.bundles_path} "
                    "(run `python -m ingestion.pipeline` to generate)."
                ),
            )
        try:
            bundles = self._load_validated_bundles()
        except IntegrationUnavailableError as exc:
            return HealthComponent(status="degraded", detail=exc.message)
        version_count = sum(len(b.versions) for b in bundles)
        has_mock = any(b.is_mock for b in bundles)
        return HealthComponent(
            status="mock" if has_mock else "ok",
            detail=(
                f"Loaded {len(bundles)} bundle(s), {version_count} version(s) "
                f"from {self.bundles_path}"
            ),
        )


def get_member1_adapter(settings: Settings) -> Member1IngestionAdapter:
    if settings.member1_adapter_mode == "http":
        return HttpMember1IngestionAdapter(
            base_url=settings.member1_base_url,
            timeout_seconds=settings.member1_timeout_seconds,
        )
    if settings.member1_adapter_mode == "file":
        return FileMember1IngestionAdapter(bundles_path=settings.member1_bundles_path)
    return MockMember1IngestionAdapter()
