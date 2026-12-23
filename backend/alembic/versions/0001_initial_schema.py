"""Initial PostgreSQL schema for PolicyGraph Sentinel.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-23
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "payers",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("payer_type", sa.String(length=32), nullable=False),
        sa.Column("jurisdiction", sa.String(length=120), nullable=False),
        sa.Column("line_of_business", sa.String(length=120), nullable=False),
        sa.Column("website_url", sa.String(length=500), nullable=True),
        sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_payers_code", "payers", ["code"], unique=True)
    op.create_index("ix_payers_payer_type", "payers", ["payer_type"])
    op.create_index("ix_payers_is_mock", "payers", ["is_mock"])

    op.create_table(
        "policies",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("policy_code", sa.String(length=100), nullable=False),
        sa.Column("payer_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("service_category", sa.String(length=150), nullable=False),
        sa.Column("procedure_codes", JSON_TYPE, nullable=False),
        sa.Column("product_line", sa.String(length=120), nullable=False),
        sa.Column("jurisdiction", sa.String(length=120), nullable=False),
        sa.Column("population", sa.String(length=150), nullable=False),
        sa.Column("neo4j_graph_id", sa.String(length=128), nullable=True),
        sa.Column("applicability_context", JSON_TYPE, nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["payer_id"], ["payers.id"], ondelete="RESTRICT"),
    )
    op.create_index("ix_policies_policy_code", "policies", ["policy_code"], unique=True)
    op.create_index("ix_policies_payer_id", "policies", ["payer_id"])
    op.create_index("ix_policies_service_category", "policies", ["service_category"])
    op.create_index("ix_policies_neo4j_graph_id", "policies", ["neo4j_graph_id"])
    op.create_index("ix_policies_is_active", "policies", ["is_active"])
    op.create_index("ix_policies_is_mock", "policies", ["is_mock"])
    op.create_index("ix_policies_service_payer", "policies", ["service_category", "payer_id"])

    op.create_table(
        "policy_versions",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("policy_id", sa.String(length=64), nullable=False),
        sa.Column("version_label", sa.String(length=64), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("publication_date", sa.Date(), nullable=True),
        sa.Column("retrieval_date", sa.Date(), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=False),
        sa.Column("source_document_id", sa.String(length=128), nullable=False),
        sa.Column("document_hash", sa.String(length=64), nullable=False),
        sa.Column("change_type", sa.String(length=32), nullable=False),
        sa.Column("change_summary", sa.Text(), nullable=False),
        sa.Column("structured_snapshot", JSON_TYPE, nullable=False),
        sa.Column("structured_diff", JSON_TYPE, nullable=False),
        sa.Column("text_diff_summary", sa.Text(), nullable=True),
        sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["policy_id"], ["policies.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("policy_id", "version_label", name="uq_policy_versions_policy_label"),
        sa.UniqueConstraint(
            "policy_id", "version_number", name="uq_policy_versions_policy_number"
        ),
    )
    op.create_index("ix_policy_versions_policy_id", "policy_versions", ["policy_id"])
    op.create_index("ix_policy_versions_is_current", "policy_versions", ["is_current"])
    op.create_index("ix_policy_versions_effective_date", "policy_versions", ["effective_date"])
    op.create_index(
        "ix_policy_versions_source_document_id", "policy_versions", ["source_document_id"]
    )
    op.create_index("ix_policy_versions_change_type", "policy_versions", ["change_type"])

    op.create_table(
        "evidence_references",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("policy_id", sa.String(length=64), nullable=False),
        sa.Column("policy_version_id", sa.String(length=64), nullable=False),
        sa.Column("source_document_id", sa.String(length=128), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("section_heading", sa.String(length=255), nullable=True),
        sa.Column("excerpt_text", sa.Text(), nullable=False),
        sa.Column("field_path", sa.String(length=150), nullable=True),
        sa.Column("quote_exists", sa.Boolean(), nullable=True),
        sa.Column("quote_to_field_match", sa.Boolean(), nullable=True),
        sa.Column("semantic_support", sa.Boolean(), nullable=True),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("verification_notes", sa.Text(), nullable=True),
        sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["policy_id"], ["policies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["policy_version_id"], ["policy_versions.id"], ondelete="CASCADE"
        ),
    )
    op.create_index("ix_evidence_references_policy_id", "evidence_references", ["policy_id"])
    op.create_index(
        "ix_evidence_references_policy_version_id", "evidence_references", ["policy_version_id"]
    )
    op.create_index(
        "ix_evidence_references_source_document_id", "evidence_references", ["source_document_id"]
    )
    op.create_index(
        "ix_evidence_references_verification_status",
        "evidence_references",
        ["verification_status"],
    )

    op.create_table(
        "policy_comparisons",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("comparison_key", sa.String(length=128), nullable=False),
        sa.Column("title", sa.String(length=250), nullable=False),
        sa.Column("service_category", sa.String(length=150), nullable=False),
        sa.Column("procedure_codes", JSON_TYPE, nullable=False),
        sa.Column("baseline_policy_id", sa.String(length=64), nullable=True),
        sa.Column("baseline_label", sa.String(length=255), nullable=False),
        sa.Column("compared_policy_ids", JSON_TYPE, nullable=False),
        sa.Column(
            "applicability_aligned", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        sa.Column("applicability_notes", sa.Text(), nullable=False),
        sa.Column("criteria_matrix", JSON_TYPE, nullable=False),
        sa.Column("summary_counts", JSON_TYPE, nullable=False),
        sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["baseline_policy_id"], ["policies.id"], ondelete="SET NULL"),
    )
    op.create_index(
        "ix_policy_comparisons_comparison_key",
        "policy_comparisons",
        ["comparison_key"],
        unique=True,
    )
    op.create_index(
        "ix_policy_comparisons_service_category", "policy_comparisons", ["service_category"]
    )

    op.create_table(
        "policy_variations",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("comparison_id", sa.String(length=64), nullable=False),
        sa.Column("variation_key", sa.String(length=128), nullable=False),
        sa.Column("service_reference", sa.String(length=200), nullable=False),
        sa.Column("criterion_key", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("severity_signal", sa.String(length=32), nullable=False),
        sa.Column("applicability_status", sa.String(length=32), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("policy_details", JSON_TYPE, nullable=False),
        sa.Column("evidence_ids", JSON_TYPE, nullable=False),
        sa.Column("rule_engine_flag", sa.String(length=128), nullable=True),
        sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["comparison_id"], ["policy_comparisons.id"], ondelete="CASCADE"
        ),
    )
    op.create_index(
        "ix_policy_variations_comparison_id", "policy_variations", ["comparison_id"]
    )
    op.create_index(
        "ix_policy_variations_variation_key", "policy_variations", ["variation_key"], unique=True
    )
    op.create_index(
        "ix_policy_variations_criterion_key", "policy_variations", ["criterion_key"]
    )
    op.create_index("ix_policy_variations_category", "policy_variations", ["category"])
    op.create_index(
        "ix_policy_variations_severity_signal", "policy_variations", ["severity_signal"]
    )
    op.create_index(
        "ix_policy_variations_verification_status", "policy_variations", ["verification_status"]
    )

    op.create_table(
        "payment_integrity_insights",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("insight_code", sa.String(length=64), nullable=False),
        sa.Column("variation_id", sa.String(length=64), nullable=False),
        sa.Column("payer_names", JSON_TYPE, nullable=False),
        sa.Column("policy_refs", JSON_TYPE, nullable=False),
        sa.Column("service_reference", sa.String(length=200), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("variation_description", sa.Text(), nullable=False),
        sa.Column("supporting_evidence_ids", JSON_TYPE, nullable=False),
        sa.Column("why_it_may_matter", sa.Text(), nullable=False),
        sa.Column("suggested_questions", JSON_TYPE, nullable=False),
        sa.Column("unknowns_and_limitations", JSON_TYPE, nullable=False),
        sa.Column("evidence_completeness", sa.String(length=32), nullable=False),
        sa.Column("completeness_ratio", sa.Float(), nullable=False),
        sa.Column("priority_score", sa.Integer(), nullable=False),
        sa.Column("priority_level", sa.String(length=16), nullable=False),
        sa.Column("priority_breakdown", JSON_TYPE, nullable=False),
        sa.Column("current_status", sa.String(length=32), nullable=False),
        sa.Column("generated_by", sa.String(length=100), nullable=False),
        sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["variation_id"], ["policy_variations.id"], ondelete="CASCADE"),
    )
    op.create_index(
        "ix_payment_integrity_insights_insight_code",
        "payment_integrity_insights",
        ["insight_code"],
        unique=True,
    )
    op.create_index(
        "ix_payment_integrity_insights_variation_id",
        "payment_integrity_insights",
        ["variation_id"],
        unique=True,
    )
    op.create_index(
        "ix_payment_integrity_insights_category", "payment_integrity_insights", ["category"]
    )
    op.create_index(
        "ix_payment_integrity_insights_evidence_completeness",
        "payment_integrity_insights",
        ["evidence_completeness"],
    )
    op.create_index(
        "ix_payment_integrity_insights_priority_score",
        "payment_integrity_insights",
        ["priority_score"],
    )
    op.create_index(
        "ix_payment_integrity_insights_priority_level",
        "payment_integrity_insights",
        ["priority_level"],
    )
    op.create_index(
        "ix_payment_integrity_insights_current_status",
        "payment_integrity_insights",
        ["current_status"],
    )
    op.create_index(
        "ix_insights_priority_status",
        "payment_integrity_insights",
        ["priority_level", "current_status"],
    )

    op.create_table(
        "review_statuses",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("insight_id", sa.String(length=64), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=True),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("reviewer_name", sa.String(length=150), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("action_source", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["insight_id"], ["payment_integrity_insights.id"], ondelete="CASCADE"
        ),
    )
    op.create_index("ix_review_statuses_insight_id", "review_statuses", ["insight_id"])
    op.create_index("ix_review_statuses_new_status", "review_statuses", ["new_status"])
    op.create_index("ix_review_statuses_created_at", "review_statuses", ["created_at"])

    op.create_table(
        "validation_metrics",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("metric_key", sa.String(length=128), nullable=False),
        sa.Column("area", sa.String(length=64), nullable=False),
        sa.Column("metric_name", sa.String(length=200), nullable=False),
        sa.Column("metric_value", sa.Float(), nullable=True),
        sa.Column("unit", sa.String(length=40), nullable=False),
        sa.Column("sample_size", sa.Integer(), nullable=True),
        sa.Column("measurement_status", sa.String(length=32), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("measured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_mock", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_validation_metrics_metric_key", "validation_metrics", ["metric_key"], unique=True
    )
    op.create_index("ix_validation_metrics_area", "validation_metrics", ["area"])
    op.create_index(
        "ix_validation_metrics_measurement_status",
        "validation_metrics",
        ["measurement_status"],
    )


def downgrade() -> None:
    op.drop_table("validation_metrics")
    op.drop_table("review_statuses")
    op.drop_table("payment_integrity_insights")
    op.drop_table("policy_variations")
    op.drop_table("policy_comparisons")
    op.drop_table("evidence_references")
    op.drop_table("policy_versions")
    op.drop_table("policies")
    op.drop_table("payers")
