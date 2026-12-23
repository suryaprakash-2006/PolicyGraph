from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

# Use native PostgreSQL JSONB in production, falling back to generic JSON only for SQLite tests.
JSONPayload = JSON().with_variant(JSONB(), "postgresql")


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _new_id() -> str:
    return str(uuid4())


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, onupdate=_utc_now, nullable=False
    )


class Payer(TimestampMixin, Base):
    """Healthcare payer or Medicare baseline authority."""

    __tablename__ = "payers"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    payer_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    jurisdiction: Mapped[str] = mapped_column(String(120), nullable=False)
    line_of_business: Mapped[str] = mapped_column(String(120), nullable=False)
    website_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    policies: Mapped[list[Policy]] = relationship(back_populates="payer")


class Policy(TimestampMixin, Base):
    """Canonical policy record. Reasoning graph structure remains in Neo4j via neo4j_graph_id."""

    __tablename__ = "policies"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    policy_code: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    payer_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("payers.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    service_category: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    procedure_codes: Mapped[list[str]] = mapped_column(JSONPayload, nullable=False, default=list)
    product_line: Mapped[str] = mapped_column(String(120), nullable=False)
    jurisdiction: Mapped[str] = mapped_column(String(120), nullable=False)
    population: Mapped[str] = mapped_column(String(150), nullable=False)
    # Reference pointer ONLY — Neo4j nodes/edges are not duplicated in PostgreSQL.
    neo4j_graph_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    applicability_context: Mapped[dict[str, Any]] = mapped_column(
        JSONPayload, nullable=False, default=dict
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)

    payer: Mapped[Payer] = relationship(back_populates="policies")
    versions: Mapped[list[PolicyVersion]] = relationship(
        back_populates="policy",
        order_by="PolicyVersion.version_number.desc()",
        cascade="all, delete-orphan",
    )
    evidence_references: Mapped[list[EvidenceReference]] = relationship(back_populates="policy")

    __table_args__ = (Index("ix_policies_service_payer", "service_category", "payer_id"),)


class PolicyVersion(TimestampMixin, Base):
    """Immutable version-aware policy snapshot distinguishing wording vs requirement changes."""

    __tablename__ = "policy_versions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    policy_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("policies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_label: Mapped[str] = mapped_column(String(64), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    retrieval_date: Mapped[date] = mapped_column(Date, nullable=False)
    source_url: Mapped[str] = mapped_column(String(500), nullable=False)
    source_document_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    document_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    change_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    change_summary: Mapped[str] = mapped_column(Text, nullable=False)
    structured_snapshot: Mapped[dict[str, Any]] = mapped_column(
        JSONPayload, nullable=False, default=dict
    )
    structured_diff: Mapped[dict[str, Any]] = mapped_column(
        JSONPayload, nullable=False, default=dict
    )
    text_diff_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    policy: Mapped[Policy] = relationship(back_populates="versions")
    evidence_references: Mapped[list[EvidenceReference]] = relationship(
        back_populates="policy_version"
    )

    __table_args__ = (
        UniqueConstraint("policy_id", "version_label", name="uq_policy_versions_policy_label"),
        UniqueConstraint("policy_id", "version_number", name="uq_policy_versions_policy_number"),
    )


class EvidenceReference(TimestampMixin, Base):
    """Exact source passage pointer with independent existence, association and support checks."""

    __tablename__ = "evidence_references"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    policy_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("policies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    policy_version_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("policy_versions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_document_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    source_url: Mapped[str] = mapped_column(String(500), nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    section_heading: Mapped[str | None] = mapped_column(String(255), nullable=True)
    excerpt_text: Mapped[str] = mapped_column(Text, nullable=False)
    field_path: Mapped[str | None] = mapped_column(String(150), nullable=True)
    quote_exists: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    quote_to_field_match: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    semantic_support: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    policy: Mapped[Policy] = relationship(back_populates="evidence_references")
    policy_version: Mapped[PolicyVersion] = relationship(back_populates="evidence_references")


class PolicyComparison(TimestampMixin, Base):
    """Applicability-aware cross-payer comparison snapshot (with optional Medicare baseline)."""

    __tablename__ = "policy_comparisons"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    comparison_key: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    service_category: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    procedure_codes: Mapped[list[str]] = mapped_column(JSONPayload, nullable=False, default=list)
    baseline_policy_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("policies.id", ondelete="SET NULL"), nullable=True
    )
    baseline_label: Mapped[str] = mapped_column(String(255), nullable=False)
    compared_policy_ids: Mapped[list[str]] = mapped_column(
        JSONPayload, nullable=False, default=list
    )
    applicability_aligned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    applicability_notes: Mapped[str] = mapped_column(Text, nullable=False)
    criteria_matrix: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONPayload, nullable=False, default=list
    )
    summary_counts: Mapped[dict[str, int]] = mapped_column(
        JSONPayload, nullable=False, default=dict
    )
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    variations: Mapped[list[PolicyVariation]] = relationship(
        back_populates="comparison", cascade="all, delete-orphan"
    )


class PolicyVariation(TimestampMixin, Base):
    """Structured cross-payer variation emitted by Member 2 rule engine & benchmarking."""

    __tablename__ = "policy_variations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    comparison_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("policy_comparisons.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    variation_key: Mapped[str] = mapped_column(
        String(128), unique=True, nullable=False, index=True
    )
    service_reference: Mapped[str] = mapped_column(String(200), nullable=False)
    criterion_key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    severity_signal: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    applicability_status: Mapped[str] = mapped_column(String(32), nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    policy_details: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONPayload, nullable=False, default=list
    )
    evidence_ids: Mapped[list[str]] = mapped_column(JSONPayload, nullable=False, default=list)
    rule_engine_flag: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    comparison: Mapped[PolicyComparison] = relationship(back_populates="variations")
    insight: Mapped[PaymentIntegrityInsight | None] = relationship(
        back_populates="variation", uselist=False
    )


class PaymentIntegrityInsight(TimestampMixin, Base):
    """Explainable potential auditor review lead generated deterministically from a variation."""

    __tablename__ = "payment_integrity_insights"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    insight_code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    variation_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("policy_variations.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    payer_names: Mapped[list[str]] = mapped_column(JSONPayload, nullable=False, default=list)
    policy_refs: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONPayload, nullable=False, default=list
    )
    service_reference: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    variation_description: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_evidence_ids: Mapped[list[str]] = mapped_column(
        JSONPayload, nullable=False, default=list
    )
    why_it_may_matter: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_questions: Mapped[list[str]] = mapped_column(
        JSONPayload, nullable=False, default=list
    )
    unknowns_and_limitations: Mapped[list[str]] = mapped_column(
        JSONPayload, nullable=False, default=list
    )
    evidence_completeness: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    completeness_ratio: Mapped[float] = mapped_column(Float, nullable=False)
    priority_score: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    priority_level: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    priority_breakdown: Mapped[dict[str, Any]] = mapped_column(
        JSONPayload, nullable=False, default=dict
    )
    current_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    generated_by: Mapped[str] = mapped_column(String(100), nullable=False)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    variation: Mapped[PolicyVariation] = relationship(back_populates="insight")
    review_history: Mapped[list[ReviewStatus]] = relationship(
        back_populates="insight",
        order_by="ReviewStatus.created_at.desc()",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("ix_insights_priority_status", "priority_level", "current_status"),
    )


class ReviewStatus(Base):
    """Immutable audit trail of human review status changes for Payment Integrity insights."""

    __tablename__ = "review_statuses"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    insight_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("payment_integrity_insights.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    previous_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    reviewer_name: Mapped[str] = mapped_column(String(150), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    action_source: Mapped[str] = mapped_column(String(32), nullable=False, default="analyst_ui")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False, index=True
    )

    insight: Mapped[PaymentIntegrityInsight] = relationship(back_populates="review_history")


class ValidationMetric(TimestampMixin, Base):
    """Evaluation and validation metrics. Unmeasured items retain metric_value=NULL."""

    __tablename__ = "validation_metrics"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=_new_id)
    metric_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    area: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    metric_name: Mapped[str] = mapped_column(String(200), nullable=False)
    metric_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    unit: Mapped[str] = mapped_column(String(40), nullable=False, default="ratio")
    sample_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    measurement_status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    measured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_mock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
