from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.entities import EvidenceReference, Policy, PolicyComparison, PolicyVariation


class BenchmarkRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_comparisons(self) -> list[PolicyComparison]:
        return list(
            self.db.scalars(select(PolicyComparison).order_by(PolicyComparison.created_at.asc()))
        )

    def get_comparison(
        self,
        *,
        comparison_id: str | None = None,
        service_category: str | None = None,
    ) -> PolicyComparison | None:
        stmt = select(PolicyComparison)
        if comparison_id:
            stmt = stmt.where(
                or_(
                    PolicyComparison.id == comparison_id,
                    PolicyComparison.comparison_key == comparison_id,
                )
            )
        elif service_category:
            stmt = stmt.where(PolicyComparison.service_category == service_category)
        else:
            stmt = stmt.order_by(PolicyComparison.created_at.asc())
        return self.db.scalars(stmt).first()

    def get_policies_by_ids(self, policy_ids: list[str]) -> list[Policy]:
        if not policy_ids:
            return []
        stmt = (
            select(Policy)
            .options(joinedload(Policy.payer), joinedload(Policy.versions))
            .where(Policy.id.in_(policy_ids))
        )
        return list(self.db.scalars(stmt).unique())

    def list_variations(
        self,
        *,
        comparison_id: str | None = None,
        category: str | None = None,
        verification_status: str | None = None,
        search: str | None = None,
    ) -> list[PolicyVariation]:
        stmt = select(PolicyVariation).options(joinedload(PolicyVariation.insight))
        if comparison_id:
            stmt = stmt.where(PolicyVariation.comparison_id == comparison_id)
        if category:
            stmt = stmt.where(PolicyVariation.category == category)
        if verification_status:
            stmt = stmt.where(PolicyVariation.verification_status == verification_status)
        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    PolicyVariation.title.ilike(pattern),
                    PolicyVariation.description.ilike(pattern),
                    PolicyVariation.service_reference.ilike(pattern),
                )
            )
        return list(
            self.db.scalars(stmt.order_by(PolicyVariation.severity_signal, PolicyVariation.title))
        )

    def count_variations_by_category(self) -> list[tuple[str, int]]:
        rows = self.db.execute(
            select(PolicyVariation.category, func.count(PolicyVariation.id)).group_by(
                PolicyVariation.category
            )
        ).all()
        return [(cat, int(cnt)) for cat, cnt in rows]


class EvidenceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, evidence_id: str) -> EvidenceReference | None:
        stmt = (
            select(EvidenceReference)
            .options(
                joinedload(EvidenceReference.policy).joinedload(Policy.payer),
                joinedload(EvidenceReference.policy_version),
            )
            .where(EvidenceReference.id == evidence_id)
        )
        return self.db.scalars(stmt).first()

    def get_many_by_ids(self, evidence_ids: list[str]) -> list[EvidenceReference]:
        if not evidence_ids:
            return []
        stmt = (
            select(EvidenceReference)
            .options(
                joinedload(EvidenceReference.policy).joinedload(Policy.payer),
                joinedload(EvidenceReference.policy_version),
            )
            .where(EvidenceReference.id.in_(evidence_ids))
        )
        return list(self.db.scalars(stmt))

    def list_evidence(
        self,
        *,
        policy_id: str | None = None,
        verification_status: str | None = None,
        search: str | None = None,
    ) -> list[EvidenceReference]:
        stmt = select(EvidenceReference).options(
            joinedload(EvidenceReference.policy).joinedload(Policy.payer),
            joinedload(EvidenceReference.policy_version),
        )
        if policy_id:
            stmt = stmt.where(EvidenceReference.policy_id == policy_id)
        if verification_status:
            stmt = stmt.where(EvidenceReference.verification_status == verification_status)
        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    EvidenceReference.id.ilike(pattern),
                    EvidenceReference.excerpt_text.ilike(pattern),
                    EvidenceReference.section_heading.ilike(pattern),
                    EvidenceReference.source_document_id.ilike(pattern),
                )
            )
        return list(
            self.db.scalars(
                stmt.order_by(EvidenceReference.verification_status, EvidenceReference.id)
            )
        )
