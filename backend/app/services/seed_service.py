"""Idempotent database loader fed through Member 1 & Member 2 integration adapters."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.integrations.member1_ingestion import Member1IngestionAdapter
from app.integrations.member2_ai_engine import Member2AIEngineAdapter
from app.integrations.mock_data.seed_dataset import build_mock_validation_metrics
from app.models.entities import (
    EvidenceReference,
    Payer,
    Policy,
    PolicyComparison,
    PolicyVariation,
    PolicyVersion,
    ValidationMetric,
)
from app.services.insight_engine import PaymentIntegrityInsightEngine

logger = logging.getLogger(__name__)


def load_from_adapters(
    db: Session,
    member1: Member1IngestionAdapter,
    member2: Member2AIEngineAdapter,
    *,
    include_placeholder_validation_metrics: bool = True,
) -> dict[str, int]:
    """Synchronize canonical PostgreSQL tables from Member 1 & Member 2 adapters."""
    m1_policies = member1.fetch_policies()
    m2_extractions = member2.fetch_extractions()
    m2_comparisons = member2.fetch_comparisons()

    ext_by_key = {(ext.policy_code, ext.version_label): ext for ext in m2_extractions}

    payer_by_code: dict[str, Payer] = {}
    policy_by_code: dict[str, Policy] = {}
    version_by_key: dict[tuple[str, str], PolicyVersion] = {}

    for bundle in m1_policies:
        payer = payer_by_code.get(bundle.payer.code) or db.scalar(
            select(Payer).where(Payer.code == bundle.payer.code)
        )
        if not payer:
            payer = Payer(
                id=f"pay-{bundle.payer.code.lower()}",
                code=bundle.payer.code,
                name=bundle.payer.name,
                payer_type=bundle.payer.payer_type.value,
                jurisdiction=bundle.payer.jurisdiction,
                line_of_business=bundle.payer.line_of_business,
                website_url=bundle.payer.website_url,
                is_mock=bundle.is_mock,
            )
            db.add(payer)
            db.flush()
        payer_by_code[payer.code] = payer

        policy = db.scalar(select(Policy).where(Policy.policy_code == bundle.policy_code))
        if not policy:
            current_ver_label = next(
                (v.version_label for v in bundle.versions if v.is_current),
                bundle.versions[-1].version_label if bundle.versions else None,
            )
            current_ext = (
                ext_by_key.get((bundle.policy_code, current_ver_label))
                if current_ver_label
                else None
            )
            policy = Policy(
                id=f"pol-{bundle.policy_code.lower()}",
                policy_code=bundle.policy_code,
                payer_id=payer.id,
                title=bundle.title,
                service_category=bundle.service_category,
                procedure_codes=list(bundle.procedure_codes),
                product_line=bundle.product_line,
                jurisdiction=bundle.jurisdiction,
                population=bundle.population,
                # Pointer reference ONLY — Neo4j graph topology is not copied to PostgreSQL.
                neo4j_graph_id=current_ext.neo4j_graph_id if current_ext else None,
                applicability_context=dict(bundle.applicability_context),
                is_active=True,
                is_mock=bundle.is_mock,
            )
            db.add(policy)
            db.flush()
        policy_by_code[policy.policy_code] = policy

        for v_payload in bundle.versions:
            v_key = (policy.policy_code, v_payload.version_label)
            existing_v = db.scalar(
                select(PolicyVersion).where(
                    PolicyVersion.policy_id == policy.id,
                    PolicyVersion.version_label == v_payload.version_label,
                )
            )
            ext = ext_by_key.get(v_key)
            if not existing_v:
                existing_v = PolicyVersion(
                    id=f"ver-{policy.policy_code.lower()}-{v_payload.version_label.replace('.', '-')}",
                    policy_id=policy.id,
                    version_label=v_payload.version_label,
                    version_number=v_payload.version_number,
                    is_current=v_payload.is_current,
                    effective_date=v_payload.effective_date,
                    publication_date=v_payload.publication_date,
                    retrieval_date=v_payload.retrieval_date,
                    source_url=v_payload.source_url,
                    source_document_id=v_payload.source_document_id,
                    document_hash=v_payload.document_hash,
                    change_type=v_payload.change_type.value,
                    change_summary=v_payload.change_summary,
                    structured_snapshot=dict(ext.structured_snapshot) if ext else {},
                    structured_diff=ext.structured_diff.model_dump(mode="json") if ext else {},
                    text_diff_summary=v_payload.text_diff_summary,
                    is_mock=bundle.is_mock,
                )
                db.add(existing_v)
                db.flush()
            version_by_key[v_key] = existing_v

            if ext:
                for ev in ext.evidence_items:
                    if not db.get(EvidenceReference, ev.evidence_id):
                        db.add(
                            EvidenceReference(
                                id=ev.evidence_id,
                                policy_id=policy.id,
                                policy_version_id=existing_v.id,
                                source_document_id=ev.source_document_id,
                                source_url=ev.source_url,
                                page_number=ev.page_number,
                                section_heading=ev.section_heading,
                                excerpt_text=ev.excerpt_text,
                                field_path=ev.field_path,
                                quote_exists=ev.quote_exists,
                                quote_to_field_match=ev.quote_to_field_match,
                                semantic_support=ev.semantic_support,
                                verification_status=ev.verification_status.value,
                                verification_notes=ev.verification_notes,
                                is_mock=bundle.is_mock,
                            )
                        )
        db.flush()

    loaded_variations: list[PolicyVariation] = []
    for comp_bundle in m2_comparisons:
        comp = db.scalar(
            select(PolicyComparison).where(
                PolicyComparison.comparison_key == comp_bundle.comparison_key
            )
        )
        baseline_id = (
            policy_by_code[comp_bundle.baseline_policy_code].id
            if comp_bundle.baseline_policy_code
            and comp_bundle.baseline_policy_code in policy_by_code
            else None
        )
        compared_ids = [
            policy_by_code[c].id
            for c in comp_bundle.compared_policy_codes
            if c in policy_by_code
        ]

        matrix_json = []
        counts = {"comparable": 0, "different": 0, "unknown": 0}
        for row in comp_bundle.criteria_matrix:
            counts[row.row_status.value] = counts.get(row.row_status.value, 0) + 1
            matrix_json.append(
                {
                    "criterion_key": row.criterion_key,
                    "criterion_label": row.criterion_label,
                    "category": row.category.value,
                    "row_status": row.row_status.value,
                    "cells": [
                        {
                            "policy_id": policy_by_code[c.policy_code].id,
                            "payer_name": c.payer_name,
                            "status": c.status.value,
                            "normalized_value": c.normalized_value,
                            "display_summary": c.display_summary,
                            "evidence_ids": list(c.evidence_ids),
                            "notes": c.notes,
                        }
                        for c in row.cells
                        if c.policy_code in policy_by_code
                    ],
                }
            )

        if not comp:
            comp = PolicyComparison(
                id=comp_bundle.comparison_key,
                comparison_key=comp_bundle.comparison_key,
                title=comp_bundle.title,
                service_category=comp_bundle.service_category,
                procedure_codes=list(comp_bundle.procedure_codes),
                baseline_policy_id=baseline_id,
                baseline_label=comp_bundle.baseline_label,
                compared_policy_ids=compared_ids,
                applicability_aligned=comp_bundle.applicability_aligned,
                applicability_notes=comp_bundle.applicability_notes,
                criteria_matrix=matrix_json,
                summary_counts=counts,
                is_mock=comp_bundle.is_mock,
            )
            db.add(comp)
            db.flush()

        for v_item in comp_bundle.variations:
            existing_var = db.scalar(
                select(PolicyVariation).where(
                    PolicyVariation.variation_key == v_item.variation_key
                )
            )
            if not existing_var:
                details_json = [
                    {
                        "payer_name": d.payer_name,
                        "policy_id": policy_by_code[d.policy_code].id,
                        "policy_code": d.policy_code,
                        "version_label": d.version_label,
                        "value": d.value,
                        "status": d.status.value,
                        "evidence_ids": list(d.evidence_ids),
                    }
                    for d in v_item.policy_details
                    if d.policy_code in policy_by_code
                ]
                existing_var = PolicyVariation(
                    id=v_item.variation_key,
                    comparison_id=comp.id,
                    variation_key=v_item.variation_key,
                    service_reference=v_item.service_reference,
                    criterion_key=v_item.criterion_key,
                    category=v_item.category.value,
                    title=v_item.title,
                    description=v_item.description,
                    severity_signal=v_item.severity_signal.value,
                    applicability_status=v_item.applicability_status.value,
                    verification_status=v_item.verification_status.value,
                    policy_details=details_json,
                    evidence_ids=list(v_item.evidence_ids),
                    rule_engine_flag=v_item.rule_engine_flag,
                    is_mock=comp_bundle.is_mock,
                )
                db.add(existing_var)
                db.flush()
            loaded_variations.append(existing_var)

    engine = PaymentIntegrityInsightEngine(db)
    report = engine.generate_for_verified_variations(loaded_variations)

    if include_placeholder_validation_metrics:
        for metric in build_mock_validation_metrics():
            if not db.scalar(
                select(ValidationMetric).where(
                    ValidationMetric.metric_key == metric["metric_key"]
                )
            ):
                db.add(ValidationMetric(id=metric["metric_key"], **metric))

    db.commit()
    logger.info(
        "Adapter sync finished: payers=%d policies=%d variations=%d insights_generated=%d insights_skipped_unverified=%d",
        len(payer_by_code),
        len(policy_by_code),
        len(loaded_variations),
        report.generated_count,
        report.skipped_unverified_count,
    )
    return {
        "payers": len(payer_by_code),
        "policies": len(policy_by_code),
        "variations": len(loaded_variations),
        "insights_generated": report.generated_count,
        "insights_skipped_unverified": report.skipped_unverified_count,
    }
