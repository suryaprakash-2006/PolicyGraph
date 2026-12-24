from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

import httpx

from app.core.config import Settings
from app.core.exceptions import IntegrationUnavailableError
from app.integrations.member2_translator import (
    index_m1_provenance,
    translate_comparison_report,
    translate_extraction,
    translate_serialized_graph,
)
from app.integrations.mock_data.seed_dataset import (
    build_mock_member2_comparisons,
    build_mock_member2_extractions,
    build_mock_reasoning_graph,
)
from app.schemas.common import HealthComponent
from app.schemas.integrations import (
    M1PolicyDocumentBundle,
    M2ComparisonBundle,
    M2PolicyVersionExtraction,
)
from app.schemas.reasoning_graph import ReasoningGraphOut

logger = logging.getLogger(__name__)


class Member2AIEngineAdapter(ABC):
    """Contract interface for Member 2's Groq extraction, rule engine, and reasoning graph."""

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
        """Retrieve a React Flow-ready Policy Reasoning Graph (not duplicated in PG)."""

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


class FileMember2Adapter(Member2AIEngineAdapter):
    """File-based adapter translating Member 2 Modules 1-7 JSON outputs into M3 contracts.

    Expected optional files inside `outputs_dir`:
    - `extractions.json`: list of `{extracted_policy, verification_report?, version_label?,
      version_diff_report?, is_initial?}` records.
    - `comparisons.json`: list of `{comparison_key, title, service_category, report, ...}`.
    - `graphs.json`: dict keyed by `policy_code` mapping to `SerializedPolicyGraph` JSON.

    Member 2 currently produces NetworkX `SerializedPolicyGraph` JSON (not live Neo4j).
    """

    mode = "file"

    def __init__(
        self,
        outputs_dir: str | Path,
        *,
        m1_bundles_path: str | Path | None = None,
        is_mock: bool = False,
    ) -> None:
        self.outputs_dir = Path(outputs_dir)
        self.m1_bundles_path = Path(m1_bundles_path) if m1_bundles_path else None
        self.is_mock = is_mock

    def _read_json(self, filename: str) -> Any:
        path = self.outputs_dir / filename
        if not path.exists():
            raise IntegrationUnavailableError(
                f"Member 2 artifact file not found: '{path}'.",
            )
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise IntegrationUnavailableError(
                f"Failed to parse Member 2 JSON file '{path}'.",
                details={"error": str(exc)},
            ) from exc

    def _load_m1_index(self) -> dict[tuple[str, str], tuple[M1PolicyDocumentBundle, Any]]:
        if not self.m1_bundles_path or not self.m1_bundles_path.exists():
            return {}
        try:
            raw = json.loads(self.m1_bundles_path.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                return {}
            bundles = [M1PolicyDocumentBundle.model_validate(item) for item in raw]
            return index_m1_provenance(bundles)
        except Exception as exc:
            logger.warning(
                "Could not load Member 1 bundles from '%s' for provenance join: %s",
                self.m1_bundles_path,
                exc,
            )
            return {}

    def fetch_extractions(self) -> list[M2PolicyVersionExtraction]:
        raw = self._read_json("extractions.json")
        if not isinstance(raw, list):
            raise IntegrationUnavailableError(
                "Expected a JSON array in Member 2 'extractions.json'."
            )
        m1_index = self._load_m1_index()
        translated: list[M2PolicyVersionExtraction] = []
        for idx, entry in enumerate(raw):
            if not isinstance(entry, dict) or "extracted_policy" not in entry:
                raise IntegrationUnavailableError(
                    f"Invalid extraction record at index {idx}: missing 'extracted_policy'."
                )
            translated.append(
                translate_extraction(
                    extracted_policy=entry["extracted_policy"],
                    verification_report=entry.get("verification_report"),
                    version_label=entry.get("version_label"),
                    version_diff_report=entry.get("version_diff_report"),
                    is_initial=bool(entry.get("is_initial", False)),
                    m1_index=m1_index,
                )
            )
        return translated

    def fetch_comparisons(self) -> list[M2ComparisonBundle]:
        path = self.outputs_dir / "comparisons.json"
        if not path.exists():
            return []
        raw = self._read_json("comparisons.json")
        if not isinstance(raw, list):
            raise IntegrationUnavailableError(
                "Expected a JSON array in Member 2 'comparisons.json'."
            )
        bundles: list[M2ComparisonBundle] = []
        for idx, entry in enumerate(raw):
            if not isinstance(entry, dict) or "report" not in entry:
                raise IntegrationUnavailableError(
                    f"Invalid comparison record at index {idx}: missing 'report'."
                )
            bundles.append(
                translate_comparison_report(
                    diff_report=entry["report"],
                    comparison_key=str(entry.get("comparison_key") or f"comp-m2-{idx + 1}"),
                    title=str(entry.get("title") or f"Policy Comparison {idx + 1}"),
                    service_category=str(entry.get("service_category") or "Unspecified"),
                    procedure_codes=list(entry.get("procedure_codes") or []),
                    baseline_policy_code=entry.get("baseline_policy_code"),
                    baseline_label=str(
                        entry.get("baseline_label")
                        or "No directly applicable Medicare baseline identified"
                    ),
                    applicability_aligned=bool(entry.get("applicability_aligned", False)),
                    applicability_notes=str(entry.get("applicability_notes") or ""),
                    payer_name_by_policy=entry.get("payer_name_by_policy"),
                    version_by_policy=entry.get("version_by_policy"),
                    is_mock=bool(entry.get("is_mock", self.is_mock)),
                )
            )
        return bundles

    def fetch_reasoning_graph(
        self,
        *,
        policy_id: str,
        policy_code: str,
        payer_name: str,
        version_label: str | None,
        neo4j_graph_id: str | None,
    ) -> ReasoningGraphOut | None:
        path = self.outputs_dir / "graphs.json"
        if not path.exists():
            return None
        raw = self._read_json("graphs.json")
        if not isinstance(raw, dict):
            raise IntegrationUnavailableError(
                "Expected a JSON object keyed by policy_code in Member 2 'graphs.json'."
            )
        serialized = raw.get(policy_code) or raw.get(policy_id)
        if serialized is None:
            return None
        if not isinstance(serialized, dict):
            raise IntegrationUnavailableError(
                f"Invalid graph payload for '{policy_code}' in Member 2 'graphs.json': "
                "expected a JSON object."
            )
        return translate_serialized_graph(
            serialized_graph=serialized,
            policy_id=policy_id,
            policy_code=policy_code,
            payer_name=payer_name,
            version_label=version_label,
            neo4j_graph_id=neo4j_graph_id,
            is_mock=self.is_mock,
        )

    def health(self) -> HealthComponent:
        if not self.outputs_dir.exists():
            return HealthComponent(
                status="unavailable",
                detail=f"Member 2 outputs directory missing: '{self.outputs_dir}'.",
            )
        extractions_path = self.outputs_dir / "extractions.json"
        status_path = self.outputs_dir / "pilot_processing_status.json"
        failed_summary = ""
        if status_path.exists():
            try:
                status_rows = json.loads(status_path.read_text(encoding="utf-8"))
                if isinstance(status_rows, list):
                    failed = sum(
                        1
                        for row in status_rows
                        if isinstance(row, dict) and str(row.get("status", "")).lower() == "failed"
                    )
                    if failed:
                        failed_summary = f"; {failed} document(s) failed in processing status log"
            except Exception:
                failed_summary = "; processing status log unreadable"

        if not extractions_path.exists():
            if failed_summary:
                return HealthComponent(
                    status="degraded",
                    detail=(
                        f"Member 2 extractions.json missing at '{extractions_path}'"
                        f"{failed_summary}."
                    ),
                )
            return HealthComponent(
                status="unavailable",
                detail=(
                    f"Member 2 outputs configured at '{self.outputs_dir}' but not yet processed "
                    f"(missing '{extractions_path.name}')."
                ),
            )
        try:
            items = self.fetch_extractions()
        except IntegrationUnavailableError as exc:
            return HealthComponent(status="degraded", detail=exc.message)
        if not items:
            return HealthComponent(
                status="degraded",
                detail=(
                    f"Member 2 outputs at '{self.outputs_dir}' contain 0 extraction(s) "
                    f"(empty results{failed_summary})."
                ),
            )
        if failed_summary:
            return HealthComponent(
                status="degraded",
                detail=(
                    f"Loaded {len(items)} Member 2 extraction(s) from {self.outputs_dir} "
                    f"(partial{failed_summary})."
                ),
            )
        return HealthComponent(
            status="mock" if self.is_mock else "ok",
            detail=(
                f"Loaded {len(items)} Member 2 extraction(s) from {self.outputs_dir} "
                "(NetworkX JSON pipeline)."
            ),
        )

    def neo4j_health(self) -> HealthComponent:
        return HealthComponent(
            status="unavailable",
            detail=(
                "Live Neo4j not connected; FileMember2Adapter translates Member 2 NetworkX "
                "SerializedPolicyGraph JSON via graph_source='networkx_adapter'."
            ),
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
    if settings.member2_adapter_mode == "file":
        return FileMember2Adapter(
            outputs_dir=settings.member2_outputs_dir,
            m1_bundles_path=settings.member1_bundles_path,
        )
    return MockMember2AIEngineAdapter()
