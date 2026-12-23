from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.entities import PaymentIntegrityInsight, ReviewStatus, ValidationMetric


class InsightRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_insights(
        self,
        *,
        category: str | None = None,
        priority: str | None = None,
        status: str | None = None,
        evidence_completeness: str | None = None,
        payer: str | None = None,
        search: str | None = None,
    ) -> list[PaymentIntegrityInsight]:
        stmt = select(PaymentIntegrityInsight)
        if category:
            stmt = stmt.where(PaymentIntegrityInsight.category == category)
        if priority:
            stmt = stmt.where(PaymentIntegrityInsight.priority_level == priority)
        if status:
            stmt = stmt.where(PaymentIntegrityInsight.current_status == status)
        if evidence_completeness:
            stmt = stmt.where(
                PaymentIntegrityInsight.evidence_completeness == evidence_completeness
            )
        if search:
            pattern = f"%{search.strip()}%"
            stmt = stmt.where(
                or_(
                    PaymentIntegrityInsight.insight_code.ilike(pattern),
                    PaymentIntegrityInsight.title.ilike(pattern),
                    PaymentIntegrityInsight.variation_description.ilike(pattern),
                    PaymentIntegrityInsight.service_reference.ilike(pattern),
                )
            )
        rows = list(
            self.db.scalars(
                stmt.order_by(
                    PaymentIntegrityInsight.priority_score.desc(),
                    PaymentIntegrityInsight.insight_code.asc(),
                )
            )
        )
        if payer:
            needle = payer.strip().lower()
            rows = [
                row
                for row in rows
                if any(needle in name.lower() for name in (row.payer_names or []))
            ]
        return rows

    def get_by_id(self, insight_id_or_code: str) -> PaymentIntegrityInsight | None:
        stmt = (
            select(PaymentIntegrityInsight)
            .options(joinedload(PaymentIntegrityInsight.review_history))
            .where(
                or_(
                    PaymentIntegrityInsight.id == insight_id_or_code,
                    PaymentIntegrityInsight.insight_code == insight_id_or_code,
                )
            )
        )
        return self.db.scalars(stmt).unique().first()

    def get_by_variation_id(self, variation_id: str) -> PaymentIntegrityInsight | None:
        stmt = select(PaymentIntegrityInsight).where(
            PaymentIntegrityInsight.variation_id == variation_id
        )
        return self.db.scalars(stmt).first()

    def add_review_status(self, entry: ReviewStatus) -> None:
        self.db.add(entry)

    def count_by_priority(self) -> list[tuple[str, int]]:
        rows = self.db.execute(
            select(
                PaymentIntegrityInsight.priority_level,
                func.count(PaymentIntegrityInsight.id),
            ).group_by(PaymentIntegrityInsight.priority_level)
        ).all()
        return [(lvl, int(cnt)) for lvl, cnt in rows]

    def count_by_status(self) -> list[tuple[str, int]]:
        rows = self.db.execute(
            select(
                PaymentIntegrityInsight.current_status,
                func.count(PaymentIntegrityInsight.id),
            ).group_by(PaymentIntegrityInsight.current_status)
        ).all()
        return [(st, int(cnt)) for st, cnt in rows]


class ValidationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_metrics(self, *, area: str | None = None) -> list[ValidationMetric]:
        stmt = select(ValidationMetric)
        if area:
            stmt = stmt.where(ValidationMetric.area == area)
        return list(self.db.scalars(stmt.order_by(ValidationMetric.area, ValidationMetric.metric_key)))
