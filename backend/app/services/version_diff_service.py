from __future__ import annotations

from app.models.entities import PolicyVersion
from app.models.enums import ChangeType
from app.schemas.policy import StructuredDiffOut


def classify_change_type(diff: StructuredDiffOut, *, is_initial: bool = False) -> ChangeType:
    """Deterministically classify a version update without conflating wording vs rule edits."""
    if is_initial:
        return ChangeType.INITIAL
    if diff.has_requirement_changes and diff.has_wording_changes:
        return ChangeType.MIXED
    if diff.has_requirement_changes:
        return ChangeType.REQUIREMENT_CHANGE
    if diff.has_wording_changes:
        return ChangeType.WORDING_ONLY
    return ChangeType.WORDING_ONLY


def summarize_version_changes(versions: list[PolicyVersion]) -> tuple[int, int]:
    """Return (requirement_change_or_mixed_count, wording_only_count)."""
    req_count = sum(
        1
        for v in versions
        if v.change_type in (ChangeType.REQUIREMENT_CHANGE.value, ChangeType.MIXED.value)
    )
    wording_count = sum(1 for v in versions if v.change_type == ChangeType.WORDING_ONLY.value)
    return req_count, wording_count
