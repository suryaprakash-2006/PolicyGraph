from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.exceptions import IntegrationUnavailableError
from app.integrations.member1_ingestion import (
    FileMember1IngestionAdapter,
    MockMember1IngestionAdapter,
    get_member1_adapter,
)
from app.integrations.member2_ai_engine import MockMember2AIEngineAdapter
from app.models.enums import ChangeType
from app.schemas.policy import RequirementChangeItem, StructuredDiffOut
from app.services.version_diff_service import classify_change_type


def test_member1_and_member2_mock_contracts_validate() -> None:
    m1 = MockMember1IngestionAdapter()
    policies = m1.fetch_policies()
    assert len(policies) == 6
    assert all(p.is_mock for p in policies)
    assert all(len(v.document_hash) == 64 for p in policies for v in p.versions)

    m2 = MockMember2AIEngineAdapter()
    extractions = m2.fetch_extractions()
    assert len(extractions) >= 6
    comparisons = m2.fetch_comparisons()
    assert len(comparisons) == 2


def test_classify_change_type_separates_wording_from_requirements() -> None:
    assert (
        classify_change_type(StructuredDiffOut(), is_initial=True) == ChangeType.INITIAL
    )
    assert (
        classify_change_type(
            StructuredDiffOut(
                has_requirement_changes=False,
                has_wording_changes=True,
                wording_changes=["Renamed heading"],
            )
        )
        == ChangeType.WORDING_ONLY
    )
    assert (
        classify_change_type(
            StructuredDiffOut(
                has_requirement_changes=True,
                has_wording_changes=False,
                changed_requirements=[
                    RequirementChangeItem(
                        field="conservative_therapy_weeks",
                        label="Weeks",
                        previous_value="4",
                        new_value="6",
                        change_kind="modified",
                    )
                ],
            )
        )
        == ChangeType.REQUIREMENT_CHANGE
    )
    assert (
        classify_change_type(
            StructuredDiffOut(
                has_requirement_changes=True,
                has_wording_changes=True,
                changed_requirements=[
                    RequirementChangeItem(
                        field="limit",
                        label="Cap",
                        previous_value="2",
                        new_value="1",
                        change_kind="modified",
                    )
                ],
                wording_changes=["Clarified intro"],
            )
        )
        == ChangeType.MIXED
    )


def test_file_member1_adapter_reads_valid_bundle_and_rejects_missing_dates(tmp_path: Path) -> None:
    missing_path = tmp_path / "m1_policy_bundles.json"
    missing_adapter = FileMember1IngestionAdapter(missing_path)
    assert missing_adapter.health().status == "unavailable"
    with pytest.raises(IntegrationUnavailableError):
        missing_adapter.fetch_policies()

    sample_bundle = MockMember1IngestionAdapter().fetch_policies()[0].model_copy(
        update={"is_mock": False}
    )
    bundle_file = tmp_path / "m1_policy_bundles.json"
    bundle_file.write_text(
        json.dumps([sample_bundle.model_dump(mode="json")]), encoding="utf-8"
    )
    adapter = get_member1_adapter(
        Settings(member1_adapter_mode="file", member1_bundles_path=str(bundle_file))
    )
    assert isinstance(adapter, FileMember1IngestionAdapter)
    assert adapter.health().status == "ok"
    loaded = adapter.fetch_policies()
    assert len(loaded) == 1
    assert loaded[0].is_mock is False
    assert adapter.fetch_policy(sample_bundle.policy_code) is not None
    assert adapter.fetch_policy("UNKNOWN") is None

    # Record missing effective_date must be rejected rather than fabricated.
    bad_payload = sample_bundle.model_dump(mode="json")
    bad_payload["versions"][0]["effective_date"] = None
    bad_file = tmp_path / "bad_bundles.json"
    bad_file.write_text(json.dumps([bad_payload]), encoding="utf-8")
    bad_adapter = FileMember1IngestionAdapter(bad_file)
    assert bad_adapter.health().status == "degraded"
    with pytest.raises(IntegrationUnavailableError):
        bad_adapter.fetch_policies()
