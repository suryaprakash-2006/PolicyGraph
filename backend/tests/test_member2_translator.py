from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.database import Base, get_db
from app.core.exceptions import IntegrationUnavailableError
from app.integrations.member1_ingestion import FileMember1IngestionAdapter
from app.integrations.member2_ai_engine import FileMember2Adapter, get_member2_adapter
from app.integrations.member2_translator import (
    index_m1_provenance,
    map_verification_status,
    parse_nullable_iso_date,
    translate_comparison_report,
    translate_extraction,
    translate_serialized_graph,
    translate_version_diff,
)
from app.main import create_app
from app.models.enums import (
    ApplicabilityStatus,
    ChangeType,
    ComparisonStatus,
    EvidenceVerificationStatus,
    PayerType,
    SeveritySignal,
    VariationCategory,
    VariationVerificationStatus,
)
from app.schemas.integrations import (
    M1ExtractedPagePassage,
    M1PayerMetadata,
    M1PolicyDocumentBundle,
    M1PolicyVersionPayload,
)
from app.services.insight_engine import PaymentIntegrityInsightEngine
from app.services.seed_service import load_from_adapters

SHA_A = "a" * 64
SHA_B = "b" * 64


def _make_m1_bundles() -> list[M1PolicyDocumentBundle]:
    return [
        M1PolicyDocumentBundle(
            payer=M1PayerMetadata(
                code="SYNTH_A",
                name="Synthetic Payer Alpha",
                payer_type=PayerType.COMMERCIAL,
                jurisdiction="US-National (Synthetic)",
                line_of_business="Commercial PPO",
                website_url="https://example.org/alpha",
            ),
            policy_code="POL-SYNTH-A",
            title="Synthetic Bariatric Coverage Policy A",
            service_category="Bariatric Surgery",
            procedure_codes=["43644"],
            product_line="Commercial PPO",
            jurisdiction="US-National (Synthetic)",
            population="Adults >= 18",
            applicability_context={"setting": "outpatient_or_inpatient"},
            versions=[
                M1PolicyVersionPayload(
                    version_label="2026.1",
                    version_number=1,
                    is_current=True,
                    effective_date=date(2026, 1, 15),
                    publication_date=date(2025, 12, 1),
                    retrieval_date=date(2026, 3, 1),
                    source_url="https://example.org/alpha/bariatric-2026-1.pdf",
                    source_document_id="doc-alpha-2026-1",
                    document_hash=SHA_A,
                    change_type=ChangeType.INITIAL,
                    change_summary="Initial synthetic release.",
                    passages=[
                        M1ExtractedPagePassage(
                            source_document_id="doc-alpha-2026-1",
                            page_number=4,
                            section_heading="Prior Authorization",
                            extracted_text="Prior authorization is required for bariatric surgery.",
                        )
                    ],
                )
            ],
            is_mock=True,
        ),
        M1PolicyDocumentBundle(
            payer=M1PayerMetadata(
                code="CMS_SYNTH",
                name="Medicare Reference Baseline (Synthetic)",
                payer_type=PayerType.MEDICARE,
                jurisdiction="Federal Reference",
                line_of_business="Medicare Fee-for-Service",
                website_url="https://example.org/medicare",
            ),
            policy_code="NCD-SYNTH-B",
            title="Synthetic Medicare Bariatric Reference NCD",
            service_category="Bariatric Surgery",
            procedure_codes=["43644"],
            product_line="Original Medicare",
            jurisdiction="Federal Reference",
            population="Medicare Beneficiaries",
            applicability_context={"reference_only": True},
            versions=[
                M1PolicyVersionPayload(
                    version_label="v2.0",
                    version_number=1,
                    is_current=True,
                    effective_date=date(2025, 7, 1),
                    publication_date=None,
                    retrieval_date=date(2026, 3, 1),
                    source_url="https://example.org/medicare/ncd-100-1.pdf",
                    source_document_id="doc-cms-v2",
                    document_hash=SHA_B,
                    change_type=ChangeType.INITIAL,
                    change_summary="Synthetic Medicare reference version.",
                    passages=[
                        M1ExtractedPagePassage(
                            source_document_id="doc-cms-v2",
                            page_number=2,
                            section_heading="Coverage Criteria",
                            extracted_text="Prior authorization is not required under Medicare baseline.",
                        )
                    ],
                )
            ],
            is_mock=True,
        ),
    ]


def _make_m2_extraction_a(
    *,
    effective_date: str = "2026-01-15",
    ev_page: int | None = 4,
    ev_section: str = "Prior Authorization",
    ev_verified: bool | None = True,
    ver_status: str = "SUPPORTED",
) -> dict:
    return {
        "extracted_policy": {
            "metadata": {
                "policy_id": "POL-SYNTH-A",
                "payer_name": "Synthetic Payer Alpha",
                "payer_type": "commercial",
                "policy_title": "Synthetic Bariatric Coverage Policy A",
                "procedure_name": "Bariatric Surgery",
                "procedure_codes": ["43644"],
                "policy_version": "2026.1",
                "effective_date": effective_date,
                "source_document_name": "doc-alpha-2026-1",
                "medicare_reference_only": False,
                "evidence": [],
            },
            "coverage": {
                "status": "conditional",
                "summary": "Covered when clinical criteria are met.",
                "conditions": [],
                "medical_necessity_requirements": [],
                "evidence": [],
            },
            "clinical_criteria": {
                "required_symptoms": [],
                "required_diagnoses": [],
                "symptom_duration": "6 months",
                "symptom_duration_evidence": [],
                "previous_treatments_required": [],
                "thresholds_and_measurements": [],
                "other_eligibility_requirements": [],
            },
            "authorization": {
                "required": "yes",
                "conditions": [],
                "documentation_requirements": [],
                "exceptions": [],
                "turnaround_or_validity": "not_specified",
                "evidence": [
                    {
                        "evidence_id": "ev-alpha-pa-1",
                        "text": "Prior authorization is required for bariatric surgery.",
                        "page_number": ev_page,
                        "section": ev_section,
                        "source_document_name": "doc-alpha-2026-1",
                        "verified_in_source": ev_verified,
                    }
                ],
            },
            "exclusions": [],
            "payment_conditions": [],
            "manual_review_flags": [],
            "requires_manual_review": False,
        },
        "verification_report": {
            "policy_id": "POL-SYNTH-A",
            "summary": {
                "total_statements": 1,
                "supported_count": 1 if ver_status == "SUPPORTED" else 0,
            },
            "results": [
                {
                    "statement_id": "stmt-pa-1",
                    "field_path": "authorization.evidence",
                    "category": "authorization",
                    "extracted_statement": "Prior authorization is required.",
                    "verification_status": ver_status,
                    "evidence_matches": [
                        {
                            "evidence_id": "ev-alpha-pa-1",
                            "original_quote": "Prior authorization is required for bariatric surgery.",
                            "match_type": "exact" if ev_verified else "unmatched",
                            "verified_in_source": bool(ev_verified),
                            "page_number": ev_page,
                            "section": ev_section,
                        }
                    ],
                }
            ],
        },
        "version_label": "2026.1",
        "is_initial": True,
    }


def _make_m2_extraction_b() -> dict:
    return {
        "extracted_policy": {
            "metadata": {
                "policy_id": "NCD-SYNTH-B",
                "payer_name": "Medicare Reference Baseline (Synthetic)",
                "payer_type": "medicare",
                "policy_title": "Synthetic Medicare Bariatric Reference NCD",
                "procedure_name": "Bariatric Surgery",
                "procedure_codes": ["43644"],
                "policy_version": "v2.0",
                "effective_date": "not_specified",
                "source_document_name": "doc-cms-v2",
                "medicare_reference_only": True,
                "evidence": [],
            },
            "coverage": {"status": "covered", "conditions": [], "medical_necessity_requirements": [], "evidence": []},
            "clinical_criteria": {},
            "authorization": {
                "required": "no",
                "evidence": [
                    {
                        "evidence_id": "ev-cms-pa-1",
                        "text": "Prior authorization is not required under Medicare baseline.",
                        "page_number": 2,
                        "section": "Coverage Criteria",
                        "source_document_name": "doc-cms-v2",
                        "verified_in_source": True,
                    }
                ],
            },
            "exclusions": [],
            "payment_conditions": [],
            "requires_manual_review": False,
        },
        "verification_report": {
            "policy_id": "NCD-SYNTH-B",
            "results": [
                {
                    "statement_id": "stmt-cms-1",
                    "field_path": "authorization.evidence",
                    "verification_status": "SUPPORTED",
                    "evidence_matches": [
                        {
                            "evidence_id": "ev-cms-pa-1",
                            "original_quote": "Prior authorization is not required under Medicare baseline.",
                            "match_type": "exact",
                            "verified_in_source": True,
                            "page_number": 2,
                            "section": "Coverage Criteria",
                        }
                    ],
                }
            ],
        },
        "version_label": "v2.0",
        "is_initial": True,
    }


def _make_m2_diff_report() -> dict:
    return {
        "policy_ids": ["POL-SYNTH-A", "NCD-SYNTH-B"],
        "disclaimer": (
            "Evidence-backed policy comparison leads only; differences do not imply "
            "unsupported conclusions."
        ),
        "findings": [
            {
                "finding_id": "FIND::PA-001",
                "policy_a_id": "POL-SYNTH-A",
                "policy_b_id": "NCD-SYNTH-B",
                "original_statement_a": "Prior authorization is required.",
                "original_statement_b": "Prior authorization is not required under Medicare reference.",
                "normalized_statement_a": "prior_auth = yes",
                "normalized_statement_b": "prior_auth = no",
                "difference_category": "AUTHORIZATION_DIFFERENCE",
                "comparison_outcome": "MATERIAL_DIFFERENCE",
                "severity": "HIGH",
                "explanation": "Commercial policy requires prior authorization while Medicare reference does not.",
                "verification_status_a": "SUPPORTED",
                "verification_status_b": "SUPPORTED",
                "requires_manual_review": False,
                "supporting_evidence": [
                    {"evidence_id": "ev-alpha-pa-1", "verified_in_source": True},
                    {"evidence_id": "ev-cms-pa-1", "verified_in_source": True},
                ],
                "comparison_context": {"population_comparable": True},
            },
            {
                "finding_id": "FIND::UNSUP-002",
                "policy_a_id": "POL-SYNTH-A",
                "policy_b_id": "NCD-SYNTH-B",
                "original_statement_a": "Threshold is 40.",
                "original_statement_b": "Threshold is 35.",
                "difference_category": "THRESHOLD_DIFFERENCE",
                "comparison_outcome": "MATERIAL_DIFFERENCE",
                "severity": "CRITICAL",
                "explanation": "Evidence quote failed source check on policy A.",
                "verification_status_a": "SUPPORTED",
                "verification_status_b": "SUPPORTED",
                "requires_manual_review": False,
                "supporting_evidence": [
                    {"evidence_id": "ev-alpha-pa-1", "verified_in_source": False},
                ],
                "comparison_context": {"population_comparable": True},
            },
            {
                "finding_id": "FIND::MANUAL-003",
                "policy_a_id": "POL-SYNTH-A",
                "policy_b_id": "NCD-SYNTH-B",
                "original_statement_a": "Documented supervised care.",
                "original_statement_b": "Not specified.",
                "difference_category": "DOCUMENTATION_DIFFERENCE",
                "comparison_outcome": "MATERIAL_DIFFERENCE",
                "severity": "MODERATE",
                "explanation": "Ambiguous scope requires manual analyst review.",
                "verification_status_a": "SUPPORTED",
                "verification_status_b": "SUPPORTED",
                "requires_manual_review": True,
                "supporting_evidence": [
                    {"evidence_id": "ev-alpha-pa-1", "verified_in_source": True},
                ],
                "comparison_context": {"population_comparable": True},
            },
            {
                "finding_id": "FIND::PARTIAL-004",
                "policy_a_id": "POL-SYNTH-A",
                "policy_b_id": "NCD-SYNTH-B",
                "original_statement_a": "Exclusion applies.",
                "original_statement_b": "Conditional exception.",
                "difference_category": "EXCLUSION_DIFFERENCE",
                "comparison_outcome": "CONFIRMED_CONTRADICTION",
                "severity": "LOW",
                "explanation": "Side A partially supported only.",
                "verification_status_a": "PARTIALLY_SUPPORTED",
                "verification_status_b": "SUPPORTED",
                "requires_manual_review": False,
                "supporting_evidence": [
                    {"evidence_id": "ev-alpha-pa-1", "verified_in_source": True},
                ],
                "comparison_context": {"population_comparable": False},
            },
            {
                "finding_id": "FIND::NOMAT-005",
                "policy_a_id": "POL-SYNTH-A",
                "policy_b_id": "NCD-SYNTH-B",
                "original_statement_a": "Adults covered.",
                "original_statement_b": "Adult beneficiaries covered.",
                "difference_category": "NO_MATERIAL_DIFFERENCE",
                "comparison_outcome": "NON_MATERIAL_DIFFERENCE",
                "severity": "UNDETERMINED",
                "explanation": "Wording only.",
                "verification_status_a": "SUPPORTED",
                "verification_status_b": "SUPPORTED",
                "requires_manual_review": False,
                "supporting_evidence": [],
                "comparison_context": {"population_comparable": True},
            },
            {
                "finding_id": "FIND::NOMAT-MISMATCH-006",
                "policy_a_id": "POL-SYNTH-A",
                "policy_b_id": "NCD-SYNTH-B",
                "original_statement_a": "Wording ambiguous.",
                "original_statement_b": "Different scope.",
                "difference_category": "NO_MATERIAL_DIFFERENCE",
                "comparison_outcome": "REQUIRES_MANUAL_REVIEW",
                "severity": "UNDETERMINED",
                "explanation": "Do not mark comparable when outcome requires manual review.",
                "verification_status_a": "INSUFFICIENT",
                "verification_status_b": "INSUFFICIENT",
                "requires_manual_review": True,
                "supporting_evidence": [],
                "comparison_context": {"population_comparable": True},
            },
        ],
    }


def _make_m2_graph_with_dangling_edge() -> dict:
    return {
        "policy_ids": ["POL-SYNTH-A"],
        "nodes": [
            {
                "node_id": "n-pol-1",
                "node_type": "POLICY",
                "display_name": "POL-SYNTH-A",
                "normalized_name": "synthetic bariatric policy",
                "source_policy_id": "POL-SYNTH-A",
                "evidence_references": [],
                "attributes": {"version": "2026.1"},
            },
            {
                "node_id": "n-auth-1",
                "node_type": "AUTHORIZATION_REQUIREMENT",
                "display_name": "Prior Authorization Required",
                "normalized_name": "prior_auth_required",
                "source_policy_id": "POL-SYNTH-A",
                "verification_status": "SUPPORTED",
                "evidence_references": [{"evidence_id": "ev-alpha-pa-1", "quote": "Prior authorization is required."}],
                "requires_manual_review": False,
                "review_reasons": [],
            },
            {
                "node_id": "n-ev-1",
                "node_type": "EVIDENCE",
                "display_name": "Page 4 Excerpt",
                "source_policy_id": "POL-SYNTH-A",
                "evidence_references": [{"evidence_id": "ev-alpha-pa-1", "quote": "Prior authorization is required."}],
            },
        ],
        "relationships": [
            {
                "relationship_id": "e-1",
                "source_node_id": "n-pol-1",
                "target_node_id": "n-auth-1",
                "relationship_type": "REQUIRES_AUTHORIZATION",
                "explanation": "Policy requires prior auth.",
            },
            {
                "relationship_id": "e-2",
                "source_node_id": "n-auth-1",
                "target_node_id": "n-ev-1",
                "relationship_type": "SUPPORTED_BY",
            },
            {
                "relationship_id": "e-dangling",
                "source_node_id": "n-auth-1",
                "target_node_id": "n-missing-node",
                "relationship_type": "REQUIRES",
            },
            {
                "relationship_id": "",
                "source_node_id": "n-pol-1",
                "target_node_id": "n-ev-1",
                "relationship_type": "SUPPORTED_BY",
            },
            "not-a-dict-edge",
        ],
    }


def test_parse_nullable_iso_date_never_invents_dates() -> None:
    assert parse_nullable_iso_date("not_specified") is None
    assert parse_nullable_iso_date("  NOT_SPECIFIED  ") is None
    assert parse_nullable_iso_date("") is None
    assert parse_nullable_iso_date(None) is None
    assert parse_nullable_iso_date("invalid-date") is None
    assert parse_nullable_iso_date("2026-01-15") == date(2026, 1, 15)
    assert parse_nullable_iso_date("2026-01-15T10:30:00Z") == date(2026, 1, 15)
    assert parse_nullable_iso_date(date(2025, 7, 1)) == date(2025, 7, 1)


@pytest.mark.parametrize(
    ("m2_status", "verified", "page", "section", "expected"),
    [
        ("SUPPORTED", True, 3, "Coverage", EvidenceVerificationStatus.VERIFIED),
        ("SUPPORTED", True, None, "Coverage", EvidenceVerificationStatus.INCOMPLETE),
        ("SUPPORTED", True, 3, "not_specified", EvidenceVerificationStatus.INCOMPLETE),
        ("SUPPORTED", False, 3, "Coverage", EvidenceVerificationStatus.UNVERIFIED),
        ("PARTIALLY_SUPPORTED", True, 3, "Coverage", EvidenceVerificationStatus.PARTIAL),
        ("CONTRADICTED", True, 3, "Coverage", EvidenceVerificationStatus.CONFLICTING),
        ("INSUFFICIENT", False, None, None, EvidenceVerificationStatus.UNVERIFIED),
        ("INSUFFICIENT", None, None, None, EvidenceVerificationStatus.INCOMPLETE),
        (None, False, 1, "Intro", EvidenceVerificationStatus.UNVERIFIED),
        (None, None, 1, "Intro", EvidenceVerificationStatus.INCOMPLETE),
    ],
)
def test_map_verification_status_conservative_matrix(
    m2_status: str | None,
    verified: bool | None,
    page: int | None,
    section: str | None,
    expected: EvidenceVerificationStatus,
) -> None:
    status, _, _, _, note = map_verification_status(
        m2_verification_status=m2_status,
        verified_in_source=verified,
        page_number=page,
        section_heading=section,
    )
    assert status == expected
    assert note is not None


def test_provenance_join_preserves_all_ten_fields_and_flags_missing_bundle() -> None:
    m1_bundles = _make_m1_bundles()
    m1_idx = index_m1_provenance(m1_bundles)
    matched = translate_extraction(
        extracted_policy=_make_m2_extraction_a()["extracted_policy"],
        verification_report=_make_m2_extraction_a()["verification_report"],
        version_label="2026.1",
        is_initial=True,
        m1_index=m1_idx,
    )
    prov = matched.structured_snapshot["_provenance"]
    assert prov["provenance_join_status"] == "matched_m1_bundle"
    assert prov["source_url"] == "https://example.org/alpha/bariatric-2026-1.pdf"
    assert prov["document_hash"] == SHA_A
    assert prov["effective_date"] == "2026-01-15"
    assert prov["publication_date"] == "2025-12-01"
    assert prov["retrieval_date"] == "2026-03-01"
    assert prov["product_line"] == "Commercial PPO"
    assert prov["population"] == "Adults >= 18"
    assert prov["jurisdiction"] == "US-National (Synthetic)"
    assert matched.evidence_items[0].page_number == 4
    assert matched.evidence_items[0].section_heading == "Prior Authorization"
    assert matched.evidence_items[0].source_url == "https://example.org/alpha/bariatric-2026-1.pdf"
    assert matched.evidence_items[0].verification_status == EvidenceVerificationStatus.VERIFIED
    assert matched.structured_snapshot["confidence_is_calibrated"] is False

    # Missing M1 bundle: all absent fields stay explicitly None (including jurisdiction!).
    missing = translate_extraction(
        extracted_policy=_make_m2_extraction_b()["extracted_policy"],
        verification_report=_make_m2_extraction_b()["verification_report"],
        version_label="v2.0",
        is_initial=True,
        m1_index={},
    )
    m_prov = missing.structured_snapshot["_provenance"]
    assert m_prov["provenance_join_status"] == "missing_m1_bundle"
    assert m_prov["source_url"] is None
    assert m_prov["document_hash"] is None
    assert m_prov["effective_date"] is None
    assert m_prov["publication_date"] is None
    assert m_prov["retrieval_date"] is None
    assert m_prov["product_line"] is None
    assert m_prov["population"] is None
    assert m_prov["jurisdiction"] is None
    assert m_prov["medicare_reference_only"] is True
    assert missing.structured_snapshot["effective_date"] is None

    # Boolean page_number must not be coerced to page 1.
    bool_page = _make_m2_extraction_a(ev_page=True)  # type: ignore[arg-type]
    bool_res = translate_extraction(
        extracted_policy=bool_page["extracted_policy"],
        verification_report=bool_page["verification_report"],
        version_label="2026.1",
        is_initial=True,
        m1_index=m1_idx,
    )
    assert bool_res.evidence_items[0].page_number is None
    assert bool_res.evidence_items[0].verification_status == EvidenceVerificationStatus.INCOMPLETE


def test_translate_version_diff_classifications() -> None:
    ct_init, _ = translate_version_diff(None, is_initial=True)
    assert ct_init == ChangeType.INITIAL

    ct_word, diff_word = translate_version_diff(
        {
            "findings": [
                {
                    "finding_id": "w1",
                    "comparison_outcome": "NON_MATERIAL_DIFFERENCE",
                    "difference_category": "NO_MATERIAL_DIFFERENCE",
                    "explanation": "Reformatted bullet list.",
                }
            ]
        }
    )
    assert ct_word == ChangeType.WORDING_ONLY
    assert diff_word.has_wording_changes is True
    assert diff_word.has_requirement_changes is False

    ct_req, diff_req = translate_version_diff(
        {
            "findings": [
                {
                    "finding_id": "r1",
                    "comparison_outcome": "MATERIAL_DIFFERENCE",
                    "difference_category": "DURATION_DIFFERENCE",
                    "original_statement_a": "3 months",
                    "original_statement_b": "6 months",
                    "explanation": "Extended supervised care duration.",
                    "supporting_evidence": [{"evidence_id": "ev-1"}],
                }
            ]
        }
    )
    assert ct_req == ChangeType.REQUIREMENT_CHANGE
    assert diff_req.has_requirement_changes is True
    assert diff_req.changed_requirements[0].evidence_ids == ["ev-1"]

    # Unresolved findings must never masquerade as wording-only.
    ct_unres, diff_unres = translate_version_diff(
        {
            "findings": [
                {
                    "finding_id": "u1",
                    "comparison_outcome": "REQUIRES_MANUAL_REVIEW",
                    "difference_category": "UNRESOLVED_DIFFERENCE",
                    "explanation": "Ambiguous wording.",
                }
            ]
        }
    )
    assert ct_unres == ChangeType.MIXED
    assert diff_unres.has_requirement_changes is True


def test_translate_comparison_safeguards_and_severity() -> None:
    bundle = translate_comparison_report(
        diff_report=_make_m2_diff_report(),
        comparison_key="comp-synth-pa",
        title="Synthetic PA Benchmark",
        service_category="Bariatric Surgery",
        procedure_codes=["43644"],
        baseline_policy_code="NCD-SYNTH-B",
        baseline_label="Medicare Reference NCD (non-binding baseline)",
        applicability_aligned=False,
        payer_name_by_policy={
            "POL-SYNTH-A": "Synthetic Payer Alpha",
            "NCD-SYNTH-B": "Medicare Reference Baseline (Synthetic)",
        },
        version_by_policy={"POL-SYNTH-A": "2026.1", "NCD-SYNTH-B": "v2.0"},
        is_mock=True,
    )
    # 6 findings in report; only exact NO_MATERIAL_DIFFERENCE+NON_MATERIAL_DIFFERENCE skipped.
    assert len(bundle.criteria_matrix) == 6
    assert len(bundle.variations) == 5

    by_crit = {v.criterion_key: v for v in bundle.variations}
    assert by_crit["FIND::PA-001"].verification_status == VariationVerificationStatus.VERIFIED
    assert by_crit["FIND::PA-001"].category == VariationCategory.PRIOR_AUTHORIZATION
    assert by_crit["FIND::PA-001"].severity_signal == SeveritySignal.HIGH
    assert by_crit["FIND::PA-001"].applicability_status == ApplicabilityStatus.PARTIAL

    # Unsupported evidence quote must NOT be verified.
    assert by_crit["FIND::UNSUP-002"].verification_status == VariationVerificationStatus.UNVERIFIED
    assert by_crit["FIND::UNSUP-002"].severity_signal == SeveritySignal.HIGH

    # Manual-review flag stays NEEDS_REVIEW even when both sides say SUPPORTED.
    assert by_crit["FIND::MANUAL-003"].verification_status == VariationVerificationStatus.NEEDS_REVIEW
    assert by_crit["FIND::MANUAL-003"].severity_signal == SeveritySignal.MODERATE

    # Partially supported side + population mismatch.
    assert by_crit["FIND::PARTIAL-004"].verification_status == VariationVerificationStatus.NEEDS_REVIEW
    assert by_crit["FIND::PARTIAL-004"].severity_signal == SeveritySignal.LOW
    assert by_crit["FIND::PARTIAL-004"].applicability_status == ApplicabilityStatus.MISMATCH

    # Mismatched NO_MATERIAL_DIFFERENCE + REQUIRES_MANUAL_REVIEW must NOT be COMPARABLE.
    rows_by_key = {r.criterion_key: r for r in bundle.criteria_matrix}
    assert rows_by_key["FIND::NOMAT-005"].row_status == ComparisonStatus.COMPARABLE
    assert rows_by_key["FIND::NOMAT-MISMATCH-006"].row_status != ComparisonStatus.COMPARABLE


def test_translate_graph_deterministic_empty_and_dangling_edges() -> None:
    raw = _make_m2_graph_with_dangling_edge()
    g1 = translate_serialized_graph(
        serialized_graph=raw,
        policy_id="pol-pol-synth-a",
        policy_code="POL-SYNTH-A",
        payer_name="Synthetic Payer Alpha",
        version_label="2026.1",
        is_mock=True,
    )
    g2 = translate_serialized_graph(
        serialized_graph=raw,
        policy_id="pol-pol-synth-a",
        policy_code="POL-SYNTH-A",
        payer_name="Synthetic Payer Alpha",
        version_label="2026.1",
        is_mock=True,
    )
    assert g1.graph_source == "networkx_adapter"
    assert g1.model_dump() == g2.model_dump()
    assert len(g1.nodes) == 3
    assert len(g1.edges) == 2
    assert "Dropped 3 malformed/dangling edge(s)" in g1.provenance_note
    assert all(n.metadata["confidence_is_calibrated"] is False for n in g1.nodes)
    node_by_id = {n.id: n for n in g1.nodes}
    assert node_by_id["n-auth-1"].evidence_ids == ["ev-alpha-pa-1"]
    assert node_by_id["n-auth-1"].metadata["m2_node_type"] == "AUTHORIZATION_REQUIREMENT"
    assert node_by_id["n-pol-1"].position.x < node_by_id["n-auth-1"].position.x < node_by_id["n-ev-1"].position.x

    # Empty graph handled cleanly without inventing nodes.
    empty = translate_serialized_graph(
        serialized_graph={"nodes": [], "relationships": []},
        policy_id="pol-empty",
        policy_code="EMPTY-1",
        payer_name="Synthetic",
    )
    assert empty.graph_source == "networkx_adapter"
    assert empty.nodes == []
    assert empty.edges == []
    assert "0 nodes" in empty.provenance_note


def test_file_member2_adapter_error_handling(tmp_path: Path) -> None:
    missing_dir = tmp_path / "does_not_exist"
    adapter_missing = FileMember2Adapter(missing_dir)
    assert adapter_missing.health().status == "unavailable"
    assert adapter_missing.neo4j_health().status == "unavailable"
    assert "NetworkX" in adapter_missing.neo4j_health().detail
    with pytest.raises(IntegrationUnavailableError):
        adapter_missing.fetch_extractions()

    # Invalid JSON & missing required extracted_policy key.
    bad_dir = tmp_path / "bad_m2"
    bad_dir.mkdir()
    (bad_dir / "extractions.json").write_text("{not-json", encoding="utf-8")
    bad_adapter = FileMember2Adapter(bad_dir)
    assert bad_adapter.health().status == "degraded"
    with pytest.raises(IntegrationUnavailableError):
        bad_adapter.fetch_extractions()

    (bad_dir / "extractions.json").write_text(json.dumps([{"wrong_key": {}}]), encoding="utf-8")
    assert bad_adapter.health().status == "degraded"
    with pytest.raises(IntegrationUnavailableError):
        bad_adapter.fetch_extractions()

    (bad_dir / "extractions.json").write_text(json.dumps({}), encoding="utf-8")
    with pytest.raises(IntegrationUnavailableError):
        bad_adapter.fetch_extractions()

    (bad_dir / "graphs.json").write_text(json.dumps({"POL-X": "not-a-dict"}), encoding="utf-8")
    with pytest.raises(IntegrationUnavailableError):
        bad_adapter.fetch_reasoning_graph(
            policy_id="pol-x",
            policy_code="POL-X",
            payer_name="Test",
            version_label="v1",
            neo4j_graph_id=None,
        )

    # Factory routing via Settings.
    configured = get_member2_adapter(
        Settings(member2_adapter_mode="file", member2_outputs_dir=str(bad_dir))
    )
    assert isinstance(configured, FileMember2Adapter)

    # Configured directory without extractions.json -> unavailable ("not yet processed").
    unproc_dir = tmp_path / "unproc_m2"
    unproc_dir.mkdir()
    unproc_adapter = FileMember2Adapter(unproc_dir)
    unproc_health = unproc_adapter.health()
    assert unproc_health.status == "unavailable"
    assert "not yet processed" in (unproc_health.detail or "")

    # Empty extractions.json -> degraded (never reports healthy ok on empty results).
    empty_dir = tmp_path / "empty_m2"
    empty_dir.mkdir()
    (empty_dir / "extractions.json").write_text("[]", encoding="utf-8")
    empty_health = FileMember2Adapter(empty_dir).health()
    assert empty_health.status == "degraded"
    assert "0 extraction(s)" in (empty_health.detail or "")

    # Empty extractions.json + failed processing status log -> degraded with failure count.
    (empty_dir / "pilot_processing_status.json").write_text(
        json.dumps([{"policy_code": "P1", "status": "failed"}]),
        encoding="utf-8",
    )
    failed_health = FileMember2Adapter(empty_dir).health()
    assert failed_health.status == "degraded"
    assert "1 document(s) failed" in (failed_health.detail or "")


def test_end_to_end_m1_to_m2_to_m3_synthetic_pipeline_and_api(tmp_path: Path) -> None:
    m1_file = tmp_path / "m1_policy_bundles.json"
    m1_bundles = _make_m1_bundles()
    m1_file.write_text(
        json.dumps([b.model_dump(mode="json") for b in m1_bundles]),
        encoding="utf-8",
    )

    m2_dir = tmp_path / "member2"
    m2_dir.mkdir()
    (m2_dir / "extractions.json").write_text(
        json.dumps([_make_m2_extraction_a(), _make_m2_extraction_b()]),
        encoding="utf-8",
    )
    (m2_dir / "comparisons.json").write_text(
        json.dumps(
            [
                {
                    "comparison_key": "comp-synth-e2e",
                    "title": "Synthetic Bariatric Prior Auth Comparison",
                    "service_category": "Bariatric Surgery",
                    "procedure_codes": ["43644"],
                    "baseline_policy_code": "NCD-SYNTH-B",
                    "baseline_label": "Medicare Reference Baseline (non-binding)",
                    "applicability_aligned": True,
                    "payer_name_by_policy": {
                        "POL-SYNTH-A": "Synthetic Payer Alpha",
                        "NCD-SYNTH-B": "Medicare Reference Baseline (Synthetic)",
                    },
                    "version_by_policy": {"POL-SYNTH-A": "2026.1", "NCD-SYNTH-B": "v2.0"},
                    "report": _make_m2_diff_report(),
                    "is_mock": True,
                }
            ]
        ),
        encoding="utf-8",
    )
    (m2_dir / "graphs.json").write_text(
        json.dumps({"POL-SYNTH-A": _make_m2_graph_with_dangling_edge()}),
        encoding="utf-8",
    )

    m1_adapter = FileMember1IngestionAdapter(m1_file)
    m2_adapter = FileMember2Adapter(m2_dir, m1_bundles_path=m1_file, is_mock=True)
    assert m1_adapter.health().status == "mock"
    assert m2_adapter.health().status == "mock"

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session: Session = TestingSession()

    try:
        summary = load_from_adapters(
            session,
            m1_adapter,
            m2_adapter,
            include_placeholder_validation_metrics=False,
        )
        assert summary["payers"] == 2
        assert summary["policies"] == 2
        assert summary["variations"] == 5
        # Only FIND::PA-001 passed strict evidence verification checks.
        assert summary["insights_generated"] == 1
        assert summary["insights_skipped_unverified"] == 4

        insights = PaymentIntegrityInsightEngine(session).list_insights()
        assert insights.total == 1
        assert "fraud" not in insights.items[0].title.lower()
        assert "overpayment" not in insights.items[0].variation_description.lower()

        app = create_app()

        def _override_db():
            yield session

        app.dependency_overrides[get_db] = _override_db

        # Patch settings adapter factory via FastAPI endpoint calls using monkeypatch-like env
        with TestClient(app) as api:
            pol_resp = api.get("/api/policies")
            assert pol_resp.status_code == 200
            assert pol_resp.json()["total"] == 2

            ver_resp = api.get("/api/policies/pol-pol-synth-a/versions")
            assert ver_resp.status_code == 200
            ver_data = ver_resp.json()["versions"][0]
            assert ver_data["document_hash"] == SHA_A
            assert ver_data["source_url"] == "https://example.org/alpha/bariatric-2026-1.pdf"

            ev_resp = api.get("/api/evidence/ev-alpha-pa-1")
            assert ev_resp.status_code == 200
            ev_json = ev_resp.json()
            assert ev_json["page_number"] == 4
            assert ev_json["section_heading"] == "Prior Authorization"
            assert ev_json["verification_status"] == "verified"

            comp_resp = api.get("/api/benchmark/compare?comparison_id=comp-synth-e2e")
            assert comp_resp.status_code == 200
            assert len(comp_resp.json()["rows"]) == 6

            var_resp = api.get("/api/benchmark/variations")
            assert var_resp.status_code == 200
            assert var_resp.json()["total"] == 5
            assert var_resp.json()["verified_count"] == 1
            assert var_resp.json()["unverified_or_review_count"] == 4

            ins_resp = api.get("/api/payment-integrity/insights")
            assert ins_resp.status_code == 200
            assert ins_resp.json()["total"] == 1
            ins_id = ins_resp.json()["items"][0]["id"]

            ins_det = api.get(f"/api/payment-integrity/insights/{ins_id}")
            assert ins_det.status_code == 200
            assert ins_det.json()["evidence_completeness"] == "complete"
            assert len(ins_det.json()["supporting_evidence"]) == 2
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()

    # Also test GET /api/reasoning-graph/{policy_id} directly against FileMember2Adapter
    # via the dependency override used by FastAPI routes.
    from app.api.deps import get_m2_adapter

    engine2 = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine2)
    session2: Session = sessionmaker(bind=engine2, autoflush=False, autocommit=False, expire_on_commit=False)()
    try:
        load_from_adapters(session2, m1_adapter, m2_adapter, include_placeholder_validation_metrics=False)
        app2 = create_app()
        app2.dependency_overrides[get_db] = lambda: session2
        app2.dependency_overrides[get_m2_adapter] = lambda: m2_adapter
        with TestClient(app2) as api2:
            rg_resp = api2.get("/api/reasoning-graph/pol-pol-synth-a")
            assert rg_resp.status_code == 200
            rg = rg_resp.json()
            assert rg["graph_source"] == "networkx_adapter"
            assert len(rg["nodes"]) == 3
            assert len(rg["edges"]) == 2
            assert "networkx_adapter" in rg["provenance_note"]
    finally:
        session2.close()
        Base.metadata.drop_all(bind=engine2)
        engine2.dispose()
