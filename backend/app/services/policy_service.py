from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.entities import Policy, PolicyVersion
from app.models.enums import ChangeType
from app.repositories.policy_repo import PolicyRepository
from app.schemas.common import PaginatedResponse
from app.schemas.policy import (
    PayerOut,
    PolicyDetailOut,
    PolicySummaryOut,
    PolicyVersionOut,
    PolicyVersionsResponse,
    StructuredDiffOut,
)
from app.services.version_diff_service import summarize_version_changes


def _version_to_out(version: PolicyVersion) -> PolicyVersionOut:
    raw_diff = version.structured_diff or {}
    parsed_diff = StructuredDiffOut.model_validate(raw_diff)
    return PolicyVersionOut(
        id=version.id,
        policy_id=version.policy_id,
        version_label=version.version_label,
        version_number=version.version_number,
        is_current=version.is_current,
        effective_date=version.effective_date,
        publication_date=version.publication_date,
        retrieval_date=version.retrieval_date,
        source_url=version.source_url,
        source_document_id=version.source_document_id,
        document_hash=version.document_hash,
        change_type=ChangeType(version.change_type),
        change_summary=version.change_summary,
        structured_snapshot=version.structured_snapshot or {},
        structured_diff=parsed_diff,
        text_diff_summary=version.text_diff_summary,
        is_mock=version.is_mock,
        created_at=version.created_at,
    )


def _pick_current_version(policy: Policy) -> PolicyVersion | None:
    if not policy.versions:
        return None
    for version in policy.versions:
        if version.is_current:
            return version
    return max(policy.versions, key=lambda v: v.version_number)


class PolicyService:
    def __init__(self, db: Session) -> None:
        self.repo = PolicyRepository(db)

    def list_policies(
        self,
        *,
        search: str | None = None,
        payer_id: str | None = None,
        payer_type: str | None = None,
        service_category: str | None = None,
        is_active: bool | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> PaginatedResponse[PolicySummaryOut]:
        policies, total = self.repo.list_policies(
            search=search,
            payer_id=payer_id,
            payer_type=payer_type,
            service_category=service_category,
            is_active=is_active,
            limit=limit,
            offset=offset,
        )
        ev_counts = self.repo.count_evidence_by_policy([p.id for p in policies])
        items: list[PolicySummaryOut] = []
        for p in policies:
            cur = _pick_current_version(p)
            items.append(
                PolicySummaryOut(
                    id=p.id,
                    policy_code=p.policy_code,
                    payer=PayerOut.model_validate(p.payer),
                    title=p.title,
                    service_category=p.service_category,
                    procedure_codes=list(p.procedure_codes or []),
                    product_line=p.product_line,
                    jurisdiction=p.jurisdiction,
                    population=p.population,
                    current_version=cur.version_label if cur else None,
                    effective_date=cur.effective_date if cur else None,
                    source_url=cur.source_url if cur else None,
                    version_count=len(p.versions),
                    evidence_count=ev_counts.get(p.id, 0),
                    neo4j_graph_id=p.neo4j_graph_id,
                    is_active=p.is_active,
                    is_mock=p.is_mock,
                )
            )
        return PaginatedResponse(
            items=items,
            total=total,
            limit=limit,
            offset=offset,
            mock_data_active=any(item.is_mock for item in items),
        )

    def get_policy(self, policy_id_or_code: str) -> PolicyDetailOut:
        policy = self.repo.get_policy(policy_id_or_code)
        if not policy:
            raise NotFoundError(f"Policy '{policy_id_or_code}' was not found.")
        cur = _pick_current_version(policy)
        ev_counts = self.repo.count_evidence_by_policy([policy.id])
        return PolicyDetailOut(
            id=policy.id,
            policy_code=policy.policy_code,
            payer=PayerOut.model_validate(policy.payer),
            title=policy.title,
            service_category=policy.service_category,
            procedure_codes=list(policy.procedure_codes or []),
            product_line=policy.product_line,
            jurisdiction=policy.jurisdiction,
            population=policy.population,
            current_version=cur.version_label if cur else None,
            effective_date=cur.effective_date if cur else None,
            source_url=cur.source_url if cur else None,
            version_count=len(policy.versions),
            evidence_count=ev_counts.get(policy.id, 0),
            neo4j_graph_id=policy.neo4j_graph_id,
            is_active=policy.is_active,
            is_mock=policy.is_mock,
            applicability_context=policy.applicability_context or {},
            current_version_record=_version_to_out(cur) if cur else None,
            created_at=policy.created_at,
            updated_at=policy.updated_at,
        )

    def get_policy_versions(self, policy_id_or_code: str) -> PolicyVersionsResponse:
        policy = self.repo.get_policy(policy_id_or_code)
        if not policy:
            raise NotFoundError(f"Policy '{policy_id_or_code}' was not found.")
        versions = self.repo.get_policy_versions(policy.id)
        req_count, wording_count = summarize_version_changes(versions)
        return PolicyVersionsResponse(
            policy_id=policy.id,
            policy_code=policy.policy_code,
            payer_name=policy.payer.name,
            title=policy.title,
            versions=[_version_to_out(v) for v in versions],
            total_versions=len(versions),
            requirement_change_count=req_count,
            wording_only_count=wording_count,
            is_mock=policy.is_mock,
        )
