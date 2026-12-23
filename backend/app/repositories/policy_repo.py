from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.entities import EvidenceReference, Payer, Policy, PolicyVersion


class PolicyRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_payers(self) -> list[Payer]:
        return list(self.db.scalars(select(Payer).order_by(Payer.payer_type, Payer.name)))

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
    ) -> tuple[list[Policy], int]:
        stmt = select(Policy).join(Payer).options(joinedload(Policy.payer), joinedload(Policy.versions))
        count_stmt = select(func.count(Policy.id)).join(Payer)

        filters = []
        if search:
            pattern = f"%{search.strip()}%"
            filters.append(
                or_(
                    Policy.policy_code.ilike(pattern),
                    Policy.title.ilike(pattern),
                    Policy.service_category.ilike(pattern),
                    Payer.name.ilike(pattern),
                )
            )
        if payer_id:
            filters.append(Policy.payer_id == payer_id)
        if payer_type:
            filters.append(Payer.payer_type == payer_type)
        if service_category:
            filters.append(Policy.service_category == service_category)
        if is_active is not None:
            filters.append(Policy.is_active == is_active)

        for cond in filters:
            stmt = stmt.where(cond)
            count_stmt = count_stmt.where(cond)

        total = self.db.scalar(count_stmt) or 0
        rows = list(
            self.db.scalars(
                stmt.order_by(Policy.service_category, Payer.payer_type, Policy.policy_code)
                .limit(limit)
                .offset(offset)
            ).unique()
        )
        return rows, total

    def get_policy(self, policy_id_or_code: str) -> Policy | None:
        stmt = (
            select(Policy)
            .options(joinedload(Policy.payer), joinedload(Policy.versions))
            .where(
                or_(
                    Policy.id == policy_id_or_code,
                    Policy.policy_code == policy_id_or_code,
                )
            )
        )
        return self.db.scalars(stmt).unique().first()

    def get_policy_versions(self, policy_id: str) -> list[PolicyVersion]:
        stmt = (
            select(PolicyVersion)
            .where(PolicyVersion.policy_id == policy_id)
            .order_by(PolicyVersion.version_number.desc())
        )
        return list(self.db.scalars(stmt))

    def count_evidence_by_policy(self, policy_ids: list[str]) -> dict[str, int]:
        if not policy_ids:
            return {}
        rows = self.db.execute(
            select(EvidenceReference.policy_id, func.count(EvidenceReference.id))
            .where(EvidenceReference.policy_id.in_(policy_ids))
            .group_by(EvidenceReference.policy_id)
        ).all()
        return {pid: int(cnt) for pid, cnt in rows}
