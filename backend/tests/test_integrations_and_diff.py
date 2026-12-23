from __future__ import annotations

from app.integrations.member1_ingestion import MockMember1IngestionAdapter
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
