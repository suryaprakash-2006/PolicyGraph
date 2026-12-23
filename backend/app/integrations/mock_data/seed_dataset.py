"""Clearly labeled MOCK seed dataset for Member 1 & Member 2 temporary adapters.

IMPORTANT:
- All payer names, policy identifiers, excerpts, and URLs are synthetic placeholders
  created exclusively for local development and UI demonstration.
- Procedure codes (e.g., CPT-72148) are referenced as identifiers only — no licensed
  CPT descriptions or proprietary InterQual/MCG clinical criteria are reproduced.
- Every record sets ``is_mock=True`` so production ingestion remains strictly separated.
"""

from __future__ import annotations

from datetime import date

from app.models.enums import (
    ApplicabilityStatus,
    ChangeType,
    ComparisonStatus,
    EvidenceVerificationStatus,
    MeasurementStatus,
    PayerType,
    SeveritySignal,
    ValidationArea,
    VariationCategory,
    VariationVerificationStatus,
)
from app.schemas.integrations import (
    M1ExtractedPagePassage,
    M1PayerMetadata,
    M1PolicyDocumentBundle,
    M1PolicyVersionPayload,
    M2ComparisonBundle,
    M2ComparisonCell,
    M2ComparisonRow,
    M2DetectedVariation,
    M2EvidenceVerification,
    M2NormalizedEntity,
    M2PolicyVersionExtraction,
    M2RuleEvaluationOutput,
    M2VariationPolicyDetail,
)
from app.schemas.policy import RequirementChangeItem, StructuredDiffOut
from app.schemas.reasoning_graph import (
    GraphEdgeOut,
    GraphNodeOut,
    GraphNodePosition,
    ReasoningGraphOut,
)
from app.utils.hashing import sha256_text

_APEX = M1PayerMetadata(
    code="PAYER_APEX",
    name="Apex Commercial Health [MOCK]",
    payer_type=PayerType.COMMERCIAL,
    jurisdiction="US National Commercial",
    line_of_business="Commercial PPO/HMO",
    website_url="https://mock-policies.example.invalid/apex",
)

_MERIDIAN = M1PayerMetadata(
    code="PAYER_MERIDIAN",
    name="Meridian Health Plan [MOCK]",
    payer_type=PayerType.COMMERCIAL,
    jurisdiction="US National Commercial",
    line_of_business="Commercial PPO",
    website_url="https://mock-policies.example.invalid/meridian",
)

_SUMMIT = M1PayerMetadata(
    code="PAYER_SUMMIT",
    name="SummitCare Commercial [MOCK]",
    payer_type=PayerType.COMMERCIAL,
    jurisdiction="US National Commercial",
    line_of_business="Commercial Managed Care",
    website_url="https://mock-policies.example.invalid/summit",
)

_CMS_MOCK = M1PayerMetadata(
    code="CMS_MOCK_LCD",
    name="CMS Medicare Baseline — LCD Ref [MOCK]",
    payer_type=PayerType.MEDICARE,
    jurisdiction="US Medicare (Illustrative MAC Scope)",
    line_of_business="Medicare Part B",
    website_url="https://mock-policies.example.invalid/cms-lcd",
)


def build_mock_member1_policies() -> list[M1PolicyDocumentBundle]:
    """Synthetic Member 1 ingestion payloads with version history and SHA-256 hashes."""
    return [
        M1PolicyDocumentBundle(
            payer=_APEX,
            policy_code="APX-RAD-104",
            title="Outpatient Lumbar Spine MRI",
            service_category="Lumbar Spine Imaging",
            procedure_codes=["CPT-72148", "CPT-72149", "CPT-72158"],
            product_line="Commercial PPO/HMO",
            jurisdiction="US National Commercial",
            population="Adults (18+)",
            applicability_context={
                "setting": "Outpatient",
                "age_group": "Adult (18+)",
                "emergency_trauma_scope": "Excluded — handled under acute care protocol",
                "source_type": "MOCK synthetic fixture",
            },
            versions=[
                M1PolicyVersionPayload(
                    version_label="v1.0",
                    version_number=1,
                    is_current=False,
                    effective_date=date(2025, 1, 1),
                    publication_date=date(2024, 11, 18),
                    retrieval_date=date(2025, 2, 10),
                    source_url="https://mock-policies.example.invalid/apex/APX-RAD-104/v1.0",
                    source_document_id="doc-apx-rad-104-v1-0",
                    document_hash=sha256_text("APX-RAD-104-v1.0-lumbar-mri-4-weeks"),
                    change_type=ChangeType.INITIAL,
                    change_summary="Initial baseline snapshot requiring 4 weeks of conservative therapy prior to routine imaging.",
                    text_diff_summary=None,
                    passages=[
                        M1ExtractedPagePassage(
                            source_document_id="doc-apx-rad-104-v1-0",
                            page_number=3,
                            section_heading="3.1 Clinical Prerequisite",
                            extracted_text=(
                                "[MOCK EXCERPT] Routine outpatient lumbar spine MRI requires at least "
                                "four (4) consecutive weeks of documented conservative management unless "
                                "red-flag neurological findings are present."
                            ),
                        )
                    ],
                ),
                M1PolicyVersionPayload(
                    version_label="v1.1",
                    version_number=2,
                    is_current=False,
                    effective_date=date(2025, 9, 1),
                    publication_date=date(2025, 8, 12),
                    retrieval_date=date(2025, 9, 15),
                    source_url="https://mock-policies.example.invalid/apex/APX-RAD-104/v1.1",
                    source_document_id="doc-apx-rad-104-v1-1",
                    document_hash=sha256_text("APX-RAD-104-v1.1-editorial-wording-update"),
                    change_type=ChangeType.WORDING_ONLY,
                    change_summary="Editorial wording clarification only; no changes to structured coverage, authorization, or clinical threshold rules.",
                    text_diff_summary=(
                        "Renamed heading 'Clinical Prerequisite' to 'Conservative Care Prerequisite' "
                        "and converted paragraph into a bulleted list without changing the 4-week threshold."
                    ),
                    passages=[
                        M1ExtractedPagePassage(
                            source_document_id="doc-apx-rad-104-v1-1",
                            page_number=3,
                            section_heading="3.1 Conservative Care Prerequisite",
                            extracted_text=(
                                "[MOCK EXCERPT] Routine outpatient lumbar spine MRI continues to require "
                                "a minimum of four (4) consecutive weeks of documented conservative care "
                                "prior to authorization unless red-flag symptoms are documented."
                            ),
                        )
                    ],
                ),
                M1PolicyVersionPayload(
                    version_label="v2.0",
                    version_number=3,
                    is_current=True,
                    effective_date=date(2026, 7, 1),
                    publication_date=date(2026, 5, 20),
                    retrieval_date=date(2026, 12, 20),
                    source_url="https://mock-policies.example.invalid/apex/APX-RAD-104/v2.0",
                    source_document_id="doc-apx-rad-104-v2-0",
                    document_hash=sha256_text("APX-RAD-104-v2.0-lumbar-mri-6-weeks-pa"),
                    change_type=ChangeType.REQUIREMENT_CHANGE,
                    change_summary="Conservative therapy threshold increased from 4 to 6 weeks; prior authorization now explicitly enforced for CPT-72149 and CPT-72158.",
                    text_diff_summary=(
                        "Section 3.1 replaced 'four (4) consecutive weeks' with 'six (6) consecutive weeks'. "
                        "Section 2.2 added explicit pre-service review text for contrast studies."
                    ),
                    passages=[
                        M1ExtractedPagePassage(
                            source_document_id="doc-apx-rad-104-v2-0",
                            page_number=4,
                            section_heading="3.1 Conservative Care Prerequisite",
                            extracted_text=(
                                "[MOCK EXCERPT] Effective July 1, 2026, routine outpatient lumbar spine MRI "
                                "requires six (6) consecutive weeks of documented conservative therapy within "
                                "the prior 12 months before authorization review."
                            ),
                        )
                    ],
                ),
            ],
            is_mock=True,
        ),
        M1PolicyDocumentBundle(
            payer=_MERIDIAN,
            policy_code="MER-IMG-221",
            title="Lumbar Spine Advanced Imaging Policy",
            service_category="Lumbar Spine Imaging",
            procedure_codes=["CPT-72148", "CPT-72149", "CPT-72158"],
            product_line="Commercial PPO",
            jurisdiction="US National Commercial",
            population="Adults (18+)",
            applicability_context={
                "setting": "Outpatient",
                "age_group": "Adult (18+)",
                "emergency_trauma_scope": "Excluded — ER imaging outside policy",
                "source_type": "MOCK synthetic fixture",
            },
            versions=[
                M1PolicyVersionPayload(
                    version_label="v1.0",
                    version_number=1,
                    is_current=False,
                    effective_date=date(2025, 3, 1),
                    publication_date=date(2025, 1, 22),
                    retrieval_date=date(2025, 4, 2),
                    source_url="https://mock-policies.example.invalid/meridian/MER-IMG-221/v1.0",
                    source_document_id="doc-mer-img-221-v1-0",
                    document_hash=sha256_text("MER-IMG-221-v1.0-lumbar-mri-2-per-year"),
                    change_type=ChangeType.INITIAL,
                    change_summary="Initial snapshot: 4 weeks conservative therapy, up to 2 studies per 12-month rolling window, prior authorization required for routine scans.",
                    text_diff_summary=None,
                    passages=[],
                ),
                M1PolicyVersionPayload(
                    version_label="v2.0",
                    version_number=2,
                    is_current=True,
                    effective_date=date(2026, 4, 1),
                    publication_date=date(2026, 2, 18),
                    retrieval_date=date(2026, 12, 20),
                    source_url="https://mock-policies.example.invalid/meridian/MER-IMG-221/v2.0",
                    source_document_id="doc-mer-img-221-v2-0",
                    document_hash=sha256_text("MER-IMG-221-v2.0-lumbar-mri-1-per-year-mixed"),
                    change_type=ChangeType.MIXED,
                    change_summary="Updated wording in introduction AND tightened repeat imaging limit from 2 studies to 1 study per 12 months without documented symptom change.",
                    text_diff_summary=(
                        "Refreshed policy overview prose; modified Section 5.2 repeat-imaging "
                        "threshold from 'two (2) examinations' to 'one (1) examination' per rolling 12 months."
                    ),
                    passages=[],
                ),
            ],
            is_mock=True,
        ),
        M1PolicyDocumentBundle(
            payer=_SUMMIT,
            policy_code="SUM-RAD-088",
            title="Diagnostic Imaging — Lumbar Spine MRI",
            service_category="Lumbar Spine Imaging",
            procedure_codes=["CPT-72148", "CPT-72149", "CPT-72158"],
            product_line="Commercial Managed Care",
            jurisdiction="US National Commercial",
            population="Adults (18+)",
            applicability_context={
                "setting": "Outpatient",
                "age_group": "Adult (18+)",
                "emergency_trauma_scope": "Excluded — inpatient/ED excluded",
                "source_type": "MOCK synthetic fixture",
            },
            versions=[
                M1PolicyVersionPayload(
                    version_label="v1.0",
                    version_number=1,
                    is_current=False,
                    effective_date=date(2025, 6, 1),
                    publication_date=date(2025, 4, 29),
                    retrieval_date=date(2025, 6, 12),
                    source_url="https://mock-policies.example.invalid/summit/SUM-RAD-088/v1.0",
                    source_document_id="doc-sum-rad-088-v1-0",
                    document_hash=sha256_text("SUM-RAD-088-v1.0-lumbar-no-pa-noncontrast"),
                    change_type=ChangeType.INITIAL,
                    change_summary="Initial snapshot waiving prior authorization for non-contrast CPT-72148 when ordered by participating spine specialists.",
                    text_diff_summary=None,
                    passages=[],
                ),
                M1PolicyVersionPayload(
                    version_label="v1.1",
                    version_number=2,
                    is_current=True,
                    effective_date=date(2026, 2, 1),
                    publication_date=date(2026, 1, 10),
                    retrieval_date=date(2026, 12, 20),
                    source_url="https://mock-policies.example.invalid/summit/SUM-RAD-088/v1.1",
                    source_document_id="doc-sum-rad-088-v1-1",
                    document_hash=sha256_text("SUM-RAD-088-v1.1-wording-only"),
                    change_type=ChangeType.WORDING_ONLY,
                    change_summary="Clarified footnote terminology and updated contact URL; no structured authorization, clinical, or limit rules changed.",
                    text_diff_summary=(
                        "Replaced 'network specialist' with 'participating spine specialist' in Table 1 "
                        "footnote to align with glossary wording; rule logic unchanged."
                    ),
                    passages=[],
                ),
            ],
            is_mock=True,
        ),
        M1PolicyDocumentBundle(
            payer=_CMS_MOCK,
            policy_code="CMS-LCD-L9001",
            title="Illustrative Medicare LCD — Outpatient Lumbar MRI",
            service_category="Lumbar Spine Imaging",
            procedure_codes=["CPT-72148", "CPT-72149", "CPT-72158"],
            product_line="Medicare Part B",
            jurisdiction="US Medicare (Illustrative MAC Scope)",
            population="Medicare Beneficiaries (Adults)",
            applicability_context={
                "setting": "Outpatient",
                "age_group": "Medicare Adult",
                "note": "Illustrative synthetic baseline only — NOT an official CMS LCD.",
                "source_type": "MOCK synthetic fixture",
            },
            versions=[
                M1PolicyVersionPayload(
                    version_label="v1.0",
                    version_number=1,
                    is_current=True,
                    effective_date=date(2026, 1, 1),
                    publication_date=date(2025, 11, 14),
                    retrieval_date=date(2026, 12, 20),
                    source_url="https://mock-policies.example.invalid/cms-lcd/L9001/v1.0",
                    source_document_id="doc-cms-lcd-l9001-v1-0",
                    document_hash=sha256_text("CMS-LCD-L9001-v1.0-illustrative-baseline"),
                    change_type=ChangeType.INITIAL,
                    change_summary="Illustrative Medicare Part B LCD baseline reference (no routine prior authorization; medical necessity documentation required).",
                    text_diff_summary=None,
                    passages=[],
                )
            ],
            is_mock=True,
        ),
        M1PolicyDocumentBundle(
            payer=_APEX,
            policy_code="APX-ORT-302",
            title="Total Knee Arthroplasty — Outpatient Eligibility",
            service_category="Total Knee Arthroplasty",
            procedure_codes=["CPT-27447", "CPT-27486"],
            product_line="Commercial PPO/HMO",
            jurisdiction="US National Commercial",
            population="Adults (18+)",
            applicability_context={
                "setting": "Outpatient / Ambulatory Surgery Center",
                "age_group": "Adult (18+)",
                "medicare_baseline": "No directly applicable Medicare LCD identified for this commercial ASC scope",
                "source_type": "MOCK synthetic fixture",
            },
            versions=[
                M1PolicyVersionPayload(
                    version_label="v1.0",
                    version_number=1,
                    is_current=True,
                    effective_date=date(2026, 3, 1),
                    publication_date=date(2026, 1, 15),
                    retrieval_date=date(2026, 12, 20),
                    source_url="https://mock-policies.example.invalid/apex/APX-ORT-302/v1.0",
                    source_document_id="doc-apx-ort-302-v1-0",
                    document_hash=sha256_text("APX-ORT-302-v1.0-tka-bmi-threshold"),
                    change_type=ChangeType.INITIAL,
                    change_summary="Initial commercial ASC eligibility policy for total knee arthroplasty.",
                    text_diff_summary=None,
                    passages=[],
                )
            ],
            is_mock=True,
        ),
        M1PolicyDocumentBundle(
            payer=_MERIDIAN,
            policy_code="MER-ORT-415",
            title="Total Knee Arthroplasty — Regional Coverage Policy",
            service_category="Total Knee Arthroplasty",
            procedure_codes=["CPT-27447", "CPT-27486"],
            product_line="Commercial PPO",
            jurisdiction="US Northeast Regional",
            population="Adults (18+)",
            applicability_context={
                "setting": "Inpatient / Outpatient Hospital",
                "age_group": "Adult (18+)",
                "jurisdiction_note": "Regional commercial scope differs from national Apex policy; interpret comparison cautiously.",
                "source_type": "MOCK synthetic fixture",
            },
            versions=[
                M1PolicyVersionPayload(
                    version_label="v1.0",
                    version_number=1,
                    is_current=True,
                    effective_date=date(2026, 5, 1),
                    publication_date=date(2026, 3, 20),
                    retrieval_date=date(2026, 12, 20),
                    source_url="https://mock-policies.example.invalid/meridian/MER-ORT-415/v1.0",
                    source_document_id="doc-mer-ort-415-v1-0",
                    document_hash=sha256_text("MER-ORT-415-v1.0-tka-regional"),
                    change_type=ChangeType.INITIAL,
                    change_summary="Initial regional commercial policy with conservative care and joint-radiograph requirements.",
                    text_diff_summary=None,
                    passages=[],
                )
            ],
            is_mock=True,
        ),
    ]


def build_mock_member2_extractions() -> list[M2PolicyVersionExtraction]:
    """Synthetic Member 2 Groq-extracted & rule-validated version snapshots with evidence."""
    return [
        # ---- Apex APX-RAD-104 ----
        M2PolicyVersionExtraction(
            policy_code="APX-RAD-104",
            version_label="v1.0",
            neo4j_graph_id="neo4j-graph-apx-rad-104-v1",
            structured_snapshot={
                "coverage_status": "Covered with clinical criteria",
                "prior_authorization": "Required (all outpatient CPT-72148/72149/72158)",
                "conservative_therapy_weeks": "4 weeks",
                "frequency_limit": "1 study per 12 months",
                "red_flag_exception": "Immediate imaging allowed",
                "contrast_restriction": "Contrast requires suspected infection, tumor, or prior surgery",
                "coding_modifier_rule": "Modifier -26/-TC split allowed; bundling enforced for duplicate sequences",
            },
            structured_diff=StructuredDiffOut(),
            evidence_items=[
                M2EvidenceVerification(
                    evidence_id="ev-apx-v1-001",
                    policy_code="APX-RAD-104",
                    version_label="v1.0",
                    source_document_id="doc-apx-rad-104-v1-0",
                    source_url="https://mock-policies.example.invalid/apex/APX-RAD-104/v1.0",
                    page_number=3,
                    section_heading="3.1 Clinical Prerequisite",
                    excerpt_text=(
                        "[MOCK] Routine outpatient lumbar spine MRI requires at least four (4) "
                        "consecutive weeks of documented conservative management unless red-flag "
                        "neurological findings are documented in the clinical record."
                    ),
                    field_path="structured_snapshot.conservative_therapy_weeks",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="Synthetic reference quote verified against v1.0 mock passage.",
                )
            ],
        ),
        M2PolicyVersionExtraction(
            policy_code="APX-RAD-104",
            version_label="v1.1",
            neo4j_graph_id="neo4j-graph-apx-rad-104-v1-1",
            structured_snapshot={
                "coverage_status": "Covered with clinical criteria",
                "prior_authorization": "Required (all outpatient CPT-72148/72149/72158)",
                "conservative_therapy_weeks": "4 weeks",
                "frequency_limit": "1 study per 12 months",
                "red_flag_exception": "Immediate imaging allowed",
                "contrast_restriction": "Contrast requires suspected infection, tumor, or prior surgery",
                "coding_modifier_rule": "Modifier -26/-TC split allowed; bundling enforced for duplicate sequences",
            },
            structured_diff=StructuredDiffOut(
                has_requirement_changes=False,
                has_wording_changes=True,
                changed_requirements=[],
                wording_changes=[
                    "Section 3.1 heading renamed from 'Clinical Prerequisite' to 'Conservative Care Prerequisite'.",
                    "Paragraph prose reformatted into bullet items without modifying thresholds or logic.",
                ],
            ),
            evidence_items=[
                M2EvidenceVerification(
                    evidence_id="ev-apx-v11-001",
                    policy_code="APX-RAD-104",
                    version_label="v1.1",
                    source_document_id="doc-apx-rad-104-v1-1",
                    source_url="https://mock-policies.example.invalid/apex/APX-RAD-104/v1.1",
                    page_number=3,
                    section_heading="3.1 Conservative Care Prerequisite",
                    excerpt_text=(
                        "[MOCK] Routine outpatient lumbar spine MRI continues to require a minimum of "
                        "four (4) consecutive weeks of documented conservative care prior to authorization."
                    ),
                    field_path="structured_snapshot.conservative_therapy_weeks",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="Confirmed wording-only revision; rule outcome unchanged.",
                )
            ],
        ),
        M2PolicyVersionExtraction(
            policy_code="APX-RAD-104",
            version_label="v2.0",
            neo4j_graph_id="neo4j-graph-apx-rad-104-v2",
            structured_snapshot={
                "coverage_status": "Covered with clinical criteria",
                "prior_authorization": "Required (all outpatient CPT-72148/72149/72158)",
                "conservative_therapy_weeks": "6 weeks",
                "frequency_limit": "1 study per 12 months",
                "red_flag_exception": "Immediate imaging allowed",
                "contrast_restriction": "Contrast requires suspected infection, tumor, or prior surgery",
                "coding_modifier_rule": "Modifier -26/-TC split allowed; separate billing of CPT-72148 with CPT-72149 flagged for review",
            },
            structured_diff=StructuredDiffOut(
                has_requirement_changes=True,
                has_wording_changes=True,
                changed_requirements=[
                    RequirementChangeItem(
                        field="conservative_therapy_weeks",
                        label="Conservative Therapy Duration",
                        previous_value="4 weeks",
                        new_value="6 weeks",
                        change_kind="modified",
                        impact_note="Adds 2 additional weeks of required conservative management before routine imaging.",
                        evidence_ids=["ev-apx-v2-001"],
                    ),
                    RequirementChangeItem(
                        field="coding_modifier_rule",
                        label="Same-Day Contrast Coding Rule",
                        previous_value="Bundling enforced for duplicate sequences",
                        new_value="Separate billing of CPT-72148 with CPT-72149 flagged for review",
                        change_kind="modified",
                        impact_note="Explicitly instructs use of combined code CPT-72158 when both phases are performed.",
                        evidence_ids=["ev-apx-v2-003"],
                    ),
                ],
                wording_changes=[
                    "Updated effective-date notice in Section 1 header to July 1, 2026.",
                ],
            ),
            normalized_entities=[
                M2NormalizedEntity(
                    entity_type="procedure",
                    code="CPT-72148",
                    code_system="CPT",
                    normalized_label="Lumbar MRI Non-Contrast (Code Ref)",
                    source_text="CPT 72148",
                ),
                M2NormalizedEntity(
                    entity_type="procedure",
                    code="CPT-72158",
                    code_system="CPT",
                    normalized_label="Lumbar MRI With & Without Contrast (Code Ref)",
                    source_text="CPT 72158",
                ),
            ],
            rule_outputs=[
                M2RuleEvaluationOutput(
                    rule_id="rule-apx-ct-6w",
                    criterion_key="conservative_therapy_duration",
                    logic_summary="IF NOT red_flag_present THEN conservative_therapy_weeks >= 6",
                    outcome="satisfied",
                    unsupported_or_ambiguous=False,
                    evidence_ids=["ev-apx-v2-001"],
                )
            ],
            evidence_items=[
                M2EvidenceVerification(
                    evidence_id="ev-apx-v2-001",
                    policy_code="APX-RAD-104",
                    version_label="v2.0",
                    source_document_id="doc-apx-rad-104-v2-0",
                    source_url="https://mock-policies.example.invalid/apex/APX-RAD-104/v2.0",
                    page_number=4,
                    section_heading="3.1 Conservative Care Prerequisite",
                    excerpt_text=(
                        "[MOCK] Effective July 1, 2026, routine outpatient lumbar spine MRI requires "
                        "six (6) consecutive weeks of documented conservative therapy within the prior "
                        "12 months before authorization review, unless red-flag signs are documented."
                    ),
                    field_path="structured_snapshot.conservative_therapy_weeks",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="Quote existence, field association, and semantic support confirmed.",
                ),
                M2EvidenceVerification(
                    evidence_id="ev-apx-v2-002",
                    policy_code="APX-RAD-104",
                    version_label="v2.0",
                    source_document_id="doc-apx-rad-104-v2-0",
                    source_url="https://mock-policies.example.invalid/apex/APX-RAD-104/v2.0",
                    page_number=2,
                    section_heading="2.2 Prior Authorization Scope",
                    excerpt_text=(
                        "[MOCK] All non-emergent outpatient lumbar spine MRI requests (CPT-72148, "
                        "CPT-72149, CPT-72158) require prior authorization regardless of ordering "
                        "provider specialty."
                    ),
                    field_path="structured_snapshot.prior_authorization",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="All three verification checks passed.",
                ),
                M2EvidenceVerification(
                    evidence_id="ev-apx-v2-003",
                    policy_code="APX-RAD-104",
                    version_label="v2.0",
                    source_document_id="doc-apx-rad-104-v2-0",
                    source_url="https://mock-policies.example.invalid/apex/APX-RAD-104/v2.0",
                    page_number=7,
                    section_heading="6.1 Coding & Payment Alignment",
                    excerpt_text=(
                        "[MOCK] When non-contrast and contrast lumbar imaging are performed during "
                        "the same session, submit CPT-72158 rather than separately billing CPT-72148 "
                        "and CPT-72149. Professional (-26) and technical (-TC) modifiers apply."
                    ),
                    field_path="structured_snapshot.coding_modifier_rule",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="Verified against mock coding section.",
                ),
                M2EvidenceVerification(
                    evidence_id="ev-apx-v2-004",
                    policy_code="APX-RAD-104",
                    version_label="v2.0",
                    source_document_id="doc-apx-rad-104-v2-0",
                    source_url="https://mock-policies.example.invalid/apex/APX-RAD-104/v2.0",
                    page_number=5,
                    section_heading="4.2 Repeat Imaging Interval",
                    excerpt_text=(
                        "[MOCK] Outpatient lumbar MRI is limited to one (1) examination per rolling "
                        "12-month period for chronic unchanged symptoms."
                    ),
                    field_path="structured_snapshot.frequency_limit",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="Verified limit threshold.",
                ),
                M2EvidenceVerification(
                    evidence_id="ev-apx-v2-005",
                    policy_code="APX-RAD-104",
                    version_label="v2.0",
                    source_document_id="doc-apx-rad-104-v2-0",
                    source_url="https://mock-policies.example.invalid/apex/APX-RAD-104/v2.0",
                    page_number=6,
                    section_heading="5.3 Non-Covered Indications",
                    excerpt_text=(
                        "[MOCK] Standing or positional weight-bearing MRI units are excluded as "
                        "not meeting policy coverage standards for routine lumbar evaluation."
                    ),
                    field_path="structured_snapshot.exclusions",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="Verified exclusion clause.",
                ),
            ],
        ),
        # ---- Meridian MER-IMG-221 ----
        M2PolicyVersionExtraction(
            policy_code="MER-IMG-221",
            version_label="v1.0",
            neo4j_graph_id="neo4j-graph-mer-img-221-v1",
            structured_snapshot={
                "coverage_status": "Covered with clinical criteria",
                "prior_authorization": "Required for routine studies",
                "conservative_therapy_weeks": "4 weeks",
                "frequency_limit": "2 studies per 12 months",
                "red_flag_exception": "Immediate imaging allowed",
            },
            structured_diff=StructuredDiffOut(),
            evidence_items=[],
        ),
        M2PolicyVersionExtraction(
            policy_code="MER-IMG-221",
            version_label="v2.0",
            neo4j_graph_id="neo4j-graph-mer-img-221-v2",
            structured_snapshot={
                "coverage_status": "Covered with clinical criteria",
                "prior_authorization": "Required (specialty exception for oncology follow-up)",
                "conservative_therapy_weeks": "4 weeks",
                "frequency_limit": "1 study per 12 months (reduced from 2)",
                "red_flag_exception": "Immediate imaging allowed",
                "contrast_restriction": "Contrast permitted only with documented surgical history or lesion workup",
                "coding_modifier_rule": "Standard -26/-TC split; same-day duplicate review threshold not specified",
            },
            structured_diff=StructuredDiffOut(
                has_requirement_changes=True,
                has_wording_changes=True,
                changed_requirements=[
                    RequirementChangeItem(
                        field="frequency_limit",
                        label="Annual Repeat Imaging Limit",
                        previous_value="2 studies per 12 months",
                        new_value="1 study per 12 months",
                        change_kind="modified",
                        impact_note="Stricter utilization limit for repeat imaging without new clinical findings.",
                        evidence_ids=["ev-mer-v2-002"],
                    )
                ],
                wording_changes=[
                    "Refreshed introduction overview paragraph to cross-reference portal submission guide.",
                ],
            ),
            evidence_items=[
                M2EvidenceVerification(
                    evidence_id="ev-mer-v2-001",
                    policy_code="MER-IMG-221",
                    version_label="v2.0",
                    source_document_id="doc-mer-img-221-v2-0",
                    source_url="https://mock-policies.example.invalid/meridian/MER-IMG-221/v2.0",
                    page_number=3,
                    section_heading="3.2 Conservative Management",
                    excerpt_text=(
                        "[MOCK] Members must complete four (4) weeks of documented conservative "
                        "care prior to non-urgent lumbar spine MRI unless exclusionary red-flag "
                        "conditions apply."
                    ),
                    field_path="structured_snapshot.conservative_therapy_weeks",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="Verified against mock source page 3.",
                ),
                M2EvidenceVerification(
                    evidence_id="ev-mer-v2-002",
                    policy_code="MER-IMG-221",
                    version_label="v2.0",
                    source_document_id="doc-mer-img-221-v2-0",
                    source_url="https://mock-policies.example.invalid/meridian/MER-IMG-221/v2.0",
                    page_number=5,
                    section_heading="5.2 Repeat Imaging Limits",
                    excerpt_text=(
                        "[MOCK] Repeat lumbar spine MRI is limited to one (1) examination per "
                        "rolling 12 months unless documented clinical deterioration or new "
                        "neurological deficit occurs."
                    ),
                    field_path="structured_snapshot.frequency_limit",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="Verified limit update in v2.0.",
                ),
                M2EvidenceVerification(
                    evidence_id="ev-mer-v2-003",
                    policy_code="MER-IMG-221",
                    version_label="v2.0",
                    source_document_id="doc-mer-img-221-v2-0",
                    source_url="https://mock-policies.example.invalid/meridian/MER-IMG-221/v2.0",
                    page_number=None,
                    section_heading="Appendix B — Incomplete Scan",
                    excerpt_text=(
                        "[MOCK] OCR snippet truncated: 'Positional/upright MRI coverage subject "
                        "to medical director... [text unreadable in scanned appendix]'"
                    ),
                    field_path="structured_snapshot.exclusions",
                    quote_exists=True,
                    quote_to_field_match=False,
                    semantic_support=None,
                    verification_status=EvidenceVerificationStatus.INCOMPLETE,
                    verification_notes=(
                        "Page number missing and excerpt truncated due to OCR uncertainty. "
                        "Semantic support cannot be determined without inspecting original PDF."
                    ),
                ),
                M2EvidenceVerification(
                    evidence_id="ev-mer-v2-004",
                    policy_code="MER-IMG-221",
                    version_label="v2.0",
                    source_document_id="doc-mer-img-221-v2-0",
                    source_url="https://mock-policies.example.invalid/meridian/MER-IMG-221/v2.0",
                    page_number=2,
                    section_heading="2.1 Authorization Matrix",
                    excerpt_text=(
                        "[MOCK] Prior authorization is required for outpatient lumbar MRI; "
                        "verified active oncology surveillance orders are exempt from clinical "
                        "conservative-care hold."
                    ),
                    field_path="structured_snapshot.prior_authorization",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=False,
                    verification_status=EvidenceVerificationStatus.PARTIAL,
                    verification_notes=(
                        "Quote exists and links to authorization section, but exemption wording "
                        "only waives conservative-care hold — ambiguous whether PA submission "
                        "itself is waived. Human review required."
                    ),
                ),
            ],
        ),
        # ---- SummitCare SUM-RAD-088 ----
        M2PolicyVersionExtraction(
            policy_code="SUM-RAD-088",
            version_label="v1.0",
            neo4j_graph_id="neo4j-graph-sum-rad-088-v1",
            structured_snapshot={
                "coverage_status": "Covered with specialist ordering criteria",
                "prior_authorization": "Waived for CPT-72148 by participating spine specialist",
                "conservative_therapy_weeks": "6 weeks",
                "frequency_limit": "2 studies per 12 months",
                "red_flag_exception": "Immediate imaging allowed",
            },
            structured_diff=StructuredDiffOut(),
            evidence_items=[],
        ),
        M2PolicyVersionExtraction(
            policy_code="SUM-RAD-088",
            version_label="v1.1",
            neo4j_graph_id="neo4j-graph-sum-rad-088-v1-1",
            structured_snapshot={
                "coverage_status": "Covered with specialist ordering criteria",
                "prior_authorization": "Waived for CPT-72148 by participating spine specialist",
                "conservative_therapy_weeks": "6 weeks",
                "frequency_limit": "2 studies per 12 months",
                "red_flag_exception": "Immediate imaging allowed",
                "contrast_restriction": "Contrast studies require PA and clinical rationale",
                "coding_modifier_rule": "Unbundling review triggered when CPT-72148 & CPT-72149 billed same date",
            },
            structured_diff=StructuredDiffOut(
                has_requirement_changes=False,
                has_wording_changes=True,
                changed_requirements=[],
                wording_changes=[
                    "Replaced 'network specialist' with 'participating spine specialist' in Table 1 footnote.",
                    "Updated administrative appeals fax reference to electronic portal URL.",
                ],
            ),
            evidence_items=[
                M2EvidenceVerification(
                    evidence_id="ev-sum-v11-001",
                    policy_code="SUM-RAD-088",
                    version_label="v1.1",
                    source_document_id="doc-sum-rad-088-v1-1",
                    source_url="https://mock-policies.example.invalid/summit/SUM-RAD-088/v1.1",
                    page_number=2,
                    section_heading="Table 1 — Authorization Waiver",
                    excerpt_text=(
                        "[MOCK] Prior authorization is waived solely for non-contrast CPT-72148 "
                        "when ordered by a participating spine specialist; all contrast codes "
                        "(CPT-72149, CPT-72158) remain subject to pre-service authorization."
                    ),
                    field_path="structured_snapshot.prior_authorization",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="Verified waiver boundary in Table 1.",
                ),
                M2EvidenceVerification(
                    evidence_id="ev-sum-v11-002",
                    policy_code="SUM-RAD-088",
                    version_label="v1.1",
                    source_document_id="doc-sum-rad-088-v1-1",
                    source_url="https://mock-policies.example.invalid/summit/SUM-RAD-088/v1.1",
                    page_number=4,
                    section_heading="4.1 Utilization Threshold",
                    excerpt_text=(
                        "[MOCK] Up to two (2) lumbar spine MRI studies are permitted within a "
                        "12-month benefit year when separate documented clinical episodes occur."
                    ),
                    field_path="structured_snapshot.frequency_limit",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="Verified 2/12mo allowance.",
                ),
                M2EvidenceVerification(
                    evidence_id="ev-sum-v11-003",
                    policy_code="SUM-RAD-088",
                    version_label="v1.1",
                    source_document_id="doc-sum-rad-088-v1-1",
                    source_url="https://mock-policies.example.invalid/summit/SUM-RAD-088/v1.1",
                    page_number=6,
                    section_heading="7.0 Benefit Exclusion Footnote",
                    excerpt_text=(
                        "[MOCK] Candidate LLM citation could not be located verbatim in v1.1 "
                        "parsed text (possible reference to archived v0.9 addendum)."
                    ),
                    field_path="structured_snapshot.exclusions",
                    quote_exists=False,
                    quote_to_field_match=False,
                    semantic_support=False,
                    verification_status=EvidenceVerificationStatus.UNVERIFIED,
                    verification_notes=(
                        "Quote existence check FAILED. Do not rely on this excerpt for "
                        "automated comparison or payment-integrity lead generation."
                    ),
                ),
            ],
        ),
        # ---- CMS Mock LCD Baseline ----
        M2PolicyVersionExtraction(
            policy_code="CMS-LCD-L9001",
            version_label="v1.0",
            neo4j_graph_id="neo4j-graph-cms-lcd-l9001-v1",
            structured_snapshot={
                "coverage_status": "Covered when reasonable and necessary",
                "prior_authorization": "Not required (Part B post-payment documentation review)",
                "conservative_therapy_weeks": "4 weeks (typical clinical documentation expectation)",
                "frequency_limit": "Not numerically capped; medical necessity per episode",
                "red_flag_exception": "Immediate imaging supported",
                "contrast_restriction": "Contrast requires specific clinical indication",
                "coding_modifier_rule": "NCCI-style edit principle: combined study billed as CPT-72158",
            },
            structured_diff=StructuredDiffOut(),
            evidence_items=[
                M2EvidenceVerification(
                    evidence_id="ev-cms-v1-001",
                    policy_code="CMS-LCD-L9001",
                    version_label="v1.0",
                    source_document_id="doc-cms-lcd-l9001-v1-0",
                    source_url="https://mock-policies.example.invalid/cms-lcd/L9001/v1.0",
                    page_number=2,
                    section_heading="Coverage Guidance",
                    excerpt_text=(
                        "[MOCK] Illustrative Medicare Part B baseline: outpatient lumbar MRI is "
                        "not subject to routine prior authorization but must satisfy documented "
                        "reasonable-and-necessary criteria upon post-payment audit."
                    ),
                    field_path="structured_snapshot.prior_authorization",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="Illustrative synthetic Medicare baseline passage.",
                ),
                M2EvidenceVerification(
                    evidence_id="ev-cms-v1-002",
                    policy_code="CMS-LCD-L9001",
                    version_label="v1.0",
                    source_document_id="doc-cms-lcd-l9001-v1-0",
                    source_url="https://mock-policies.example.invalid/cms-lcd/L9001/v1.0",
                    page_number=4,
                    section_heading="Billing & Coding Guidance",
                    excerpt_text=(
                        "[MOCK] Combined non-contrast and contrast imaging performed in one "
                        "encounter should be reported under single combined code CPT-72158."
                    ),
                    field_path="structured_snapshot.coding_modifier_rule",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="Illustrative Medicare coding guidance.",
                ),
            ],
        ),
        # ---- Total Knee Arthroplasty Policies ----
        M2PolicyVersionExtraction(
            policy_code="APX-ORT-302",
            version_label="v1.0",
            neo4j_graph_id="neo4j-graph-apx-ort-302-v1",
            structured_snapshot={
                "coverage_status": "Covered in ASC with criteria",
                "prior_authorization": "Required",
                "conservative_therapy_weeks": "12 weeks",
                "bmi_threshold": "BMI < 40 required for ASC setting",
            },
            structured_diff=StructuredDiffOut(),
            evidence_items=[
                M2EvidenceVerification(
                    evidence_id="ev-apx-ort-001",
                    policy_code="APX-ORT-302",
                    version_label="v1.0",
                    source_document_id="doc-apx-ort-302-v1-0",
                    source_url="https://mock-policies.example.invalid/apex/APX-ORT-302/v1.0",
                    page_number=3,
                    section_heading="2.3 ASC Eligibility",
                    excerpt_text=(
                        "[MOCK] Outpatient ASC total knee arthroplasty (CPT-27447) requires "
                        "documented BMI < 40 and at least twelve (12) weeks of non-operative care."
                    ),
                    field_path="structured_snapshot.bmi_threshold",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="Verified mock ASC eligibility clause.",
                )
            ],
        ),
        M2PolicyVersionExtraction(
            policy_code="MER-ORT-415",
            version_label="v1.0",
            neo4j_graph_id="neo4j-graph-mer-ort-415-v1",
            structured_snapshot={
                "coverage_status": "Covered in hospital setting with criteria",
                "prior_authorization": "Required",
                "conservative_therapy_weeks": "12 weeks",
                "bmi_threshold": "No hard numeric cutoff; individualized risk attestation",
            },
            structured_diff=StructuredDiffOut(),
            evidence_items=[
                M2EvidenceVerification(
                    evidence_id="ev-mer-ort-001",
                    policy_code="MER-ORT-415",
                    version_label="v1.0",
                    source_document_id="doc-mer-ort-415-v1-0",
                    source_url="https://mock-policies.example.invalid/meridian/MER-ORT-415/v1.0",
                    page_number=5,
                    section_heading="3.4 Surgical Risk Attestation",
                    excerpt_text=(
                        "[MOCK] Policy requires individualized perioperative risk review rather "
                        "than a single hard BMI exclusion threshold."
                    ),
                    field_path="structured_snapshot.bmi_threshold",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=True,
                    verification_status=EvidenceVerificationStatus.VERIFIED,
                    verification_notes="Verified mock regional TKA criterion.",
                ),
                M2EvidenceVerification(
                    evidence_id="ev-mer-ort-002",
                    policy_code="MER-ORT-415",
                    version_label="v1.0",
                    source_document_id="doc-mer-ort-415-v1-0",
                    source_url="https://mock-policies.example.invalid/meridian/MER-ORT-415/v1.0",
                    page_number=6,
                    section_heading="3.5 Conflicting Footnote",
                    excerpt_text=(
                        "[MOCK] Footnote references BMI >= 45 review while Section 3.4 states "
                        "no numeric cutoff applies. Flagged as conflicting."
                    ),
                    field_path="structured_snapshot.bmi_threshold",
                    quote_exists=True,
                    quote_to_field_match=True,
                    semantic_support=False,
                    verification_status=EvidenceVerificationStatus.CONFLICTING,
                    verification_notes="Conflicting internal statements require analyst resolution.",
                ),
            ],
        ),
    ]


def build_mock_member2_comparisons() -> list[M2ComparisonBundle]:
    """Synthetic cross-payer comparison matrices and detected variations."""
    lumbar_rows = [
        M2ComparisonRow(
            criterion_key="prior_authorization",
            criterion_label="Prior Authorization (CPT-72148)",
            category=VariationCategory.PRIOR_AUTHORIZATION,
            row_status=ComparisonStatus.DIFFERENT,
            cells=[
                M2ComparisonCell(
                    policy_code="APX-RAD-104",
                    payer_name=_APEX.name,
                    status=ComparisonStatus.DIFFERENT,
                    normalized_value="required_all",
                    display_summary="Required (all specialties)",
                    evidence_ids=["ev-apx-v2-002"],
                ),
                M2ComparisonCell(
                    policy_code="MER-IMG-221",
                    payer_name=_MERIDIAN.name,
                    status=ComparisonStatus.DIFFERENT,
                    normalized_value="required_with_exception",
                    display_summary="Required (oncology note)",
                    evidence_ids=["ev-mer-v2-004"],
                    notes="Ambiguous PA waiver vs conservative-care hold waiver.",
                ),
                M2ComparisonCell(
                    policy_code="SUM-RAD-088",
                    payer_name=_SUMMIT.name,
                    status=ComparisonStatus.DIFFERENT,
                    normalized_value="waived_specialist",
                    display_summary="Waived (spine specialist)",
                    evidence_ids=["ev-sum-v11-001"],
                ),
                M2ComparisonCell(
                    policy_code="CMS-LCD-L9001",
                    payer_name=_CMS_MOCK.name,
                    status=ComparisonStatus.DIFFERENT,
                    normalized_value="not_required",
                    display_summary="Not required (post-pay audit)",
                    evidence_ids=["ev-cms-v1-001"],
                ),
            ],
        ),
        M2ComparisonRow(
            criterion_key="conservative_therapy_duration",
            criterion_label="Conservative Therapy Duration",
            category=VariationCategory.MEDICAL_NECESSITY,
            row_status=ComparisonStatus.DIFFERENT,
            cells=[
                M2ComparisonCell(
                    policy_code="APX-RAD-104",
                    payer_name=_APEX.name,
                    status=ComparisonStatus.DIFFERENT,
                    normalized_value="6_weeks",
                    display_summary="6 weeks (raised in v2.0)",
                    evidence_ids=["ev-apx-v2-001"],
                ),
                M2ComparisonCell(
                    policy_code="MER-IMG-221",
                    payer_name=_MERIDIAN.name,
                    status=ComparisonStatus.COMPARABLE,
                    normalized_value="4_weeks",
                    display_summary="4 weeks",
                    evidence_ids=["ev-mer-v2-001"],
                ),
                M2ComparisonCell(
                    policy_code="SUM-RAD-088",
                    payer_name=_SUMMIT.name,
                    status=ComparisonStatus.DIFFERENT,
                    normalized_value="6_weeks",
                    display_summary="6 weeks",
                    evidence_ids=["ev-sum-v11-001"],
                ),
                M2ComparisonCell(
                    policy_code="CMS-LCD-L9001",
                    payer_name=_CMS_MOCK.name,
                    status=ComparisonStatus.COMPARABLE,
                    normalized_value="4_weeks_guideline",
                    display_summary="4 weeks (typical)",
                    evidence_ids=["ev-cms-v1-001"],
                ),
            ],
        ),
        M2ComparisonRow(
            criterion_key="repeat_imaging_limit",
            criterion_label="Repeat Imaging Limit (12 mo)",
            category=VariationCategory.FREQUENCY_UTILIZATION,
            row_status=ComparisonStatus.DIFFERENT,
            cells=[
                M2ComparisonCell(
                    policy_code="APX-RAD-104",
                    payer_name=_APEX.name,
                    status=ComparisonStatus.DIFFERENT,
                    normalized_value="1_per_12mo",
                    display_summary="1 study / 12 months",
                    evidence_ids=["ev-apx-v2-004"],
                ),
                M2ComparisonCell(
                    policy_code="MER-IMG-221",
                    payer_name=_MERIDIAN.name,
                    status=ComparisonStatus.DIFFERENT,
                    normalized_value="1_per_12mo",
                    display_summary="1 study / 12 months (tightened)",
                    evidence_ids=["ev-mer-v2-002"],
                ),
                M2ComparisonCell(
                    policy_code="SUM-RAD-088",
                    payer_name=_SUMMIT.name,
                    status=ComparisonStatus.DIFFERENT,
                    normalized_value="2_per_12mo",
                    display_summary="2 studies / 12 months",
                    evidence_ids=["ev-sum-v11-002"],
                ),
                M2ComparisonCell(
                    policy_code="CMS-LCD-L9001",
                    payer_name=_CMS_MOCK.name,
                    status=ComparisonStatus.UNKNOWN,
                    normalized_value="no_numeric_cap",
                    display_summary="Unknown / No fixed cap",
                    evidence_ids=[],
                    notes="Medicare LCD relies on per-episode necessity rather than a fixed annual count.",
                ),
            ],
        ),
        M2ComparisonRow(
            criterion_key="red_flag_exception",
            criterion_label="Red-Flag Urgent Exception",
            category=VariationCategory.COVERAGE_ELIGIBILITY,
            row_status=ComparisonStatus.COMPARABLE,
            cells=[
                M2ComparisonCell(
                    policy_code="APX-RAD-104",
                    payer_name=_APEX.name,
                    status=ComparisonStatus.COMPARABLE,
                    normalized_value="immediate_allowed",
                    display_summary="Immediate imaging allowed",
                    evidence_ids=["ev-apx-v2-001"],
                ),
                M2ComparisonCell(
                    policy_code="MER-IMG-221",
                    payer_name=_MERIDIAN.name,
                    status=ComparisonStatus.COMPARABLE,
                    normalized_value="immediate_allowed",
                    display_summary="Immediate imaging allowed",
                    evidence_ids=["ev-mer-v2-001"],
                ),
                M2ComparisonCell(
                    policy_code="SUM-RAD-088",
                    payer_name=_SUMMIT.name,
                    status=ComparisonStatus.COMPARABLE,
                    normalized_value="immediate_allowed",
                    display_summary="Immediate imaging allowed",
                    evidence_ids=["ev-sum-v11-001"],
                ),
                M2ComparisonCell(
                    policy_code="CMS-LCD-L9001",
                    payer_name=_CMS_MOCK.name,
                    status=ComparisonStatus.COMPARABLE,
                    normalized_value="immediate_allowed",
                    display_summary="Immediate imaging supported",
                    evidence_ids=["ev-cms-v1-001"],
                ),
            ],
        ),
        M2ComparisonRow(
            criterion_key="positional_upright_mri",
            criterion_label="Positional / Upright MRI Exclusion",
            category=VariationCategory.EXCLUSIONS_RESTRICTIONS,
            row_status=ComparisonStatus.DIFFERENT,
            cells=[
                M2ComparisonCell(
                    policy_code="APX-RAD-104",
                    payer_name=_APEX.name,
                    status=ComparisonStatus.DIFFERENT,
                    normalized_value="excluded",
                    display_summary="Explicitly excluded",
                    evidence_ids=["ev-apx-v2-005"],
                ),
                M2ComparisonCell(
                    policy_code="MER-IMG-221",
                    payer_name=_MERIDIAN.name,
                    status=ComparisonStatus.UNKNOWN,
                    normalized_value="unknown_ocr",
                    display_summary="Unknown (OCR incomplete)",
                    evidence_ids=["ev-mer-v2-003"],
                ),
                M2ComparisonCell(
                    policy_code="SUM-RAD-088",
                    payer_name=_SUMMIT.name,
                    status=ComparisonStatus.UNKNOWN,
                    normalized_value="unverified_citation",
                    display_summary="Unknown (unverified quote)",
                    evidence_ids=["ev-sum-v11-003"],
                ),
                M2ComparisonCell(
                    policy_code="CMS-LCD-L9001",
                    payer_name=_CMS_MOCK.name,
                    status=ComparisonStatus.UNKNOWN,
                    normalized_value="not_stated",
                    display_summary="Unknown / Not stated",
                    evidence_ids=[],
                ),
            ],
        ),
        M2ComparisonRow(
            criterion_key="same_day_combined_coding",
            criterion_label="Same-Day Combined Code (CPT-72158)",
            category=VariationCategory.CODING_PAYMENT_RULES,
            row_status=ComparisonStatus.DIFFERENT,
            cells=[
                M2ComparisonCell(
                    policy_code="APX-RAD-104",
                    payer_name=_APEX.name,
                    status=ComparisonStatus.COMPARABLE,
                    normalized_value="combine_72158",
                    display_summary="Must bill CPT-72158",
                    evidence_ids=["ev-apx-v2-003"],
                ),
                M2ComparisonCell(
                    policy_code="MER-IMG-221",
                    payer_name=_MERIDIAN.name,
                    status=ComparisonStatus.UNKNOWN,
                    normalized_value="not_specified",
                    display_summary="Unknown / Not specified",
                    evidence_ids=[],
                ),
                M2ComparisonCell(
                    policy_code="SUM-RAD-088",
                    payer_name=_SUMMIT.name,
                    status=ComparisonStatus.COMPARABLE,
                    normalized_value="combine_72158",
                    display_summary="Unbundling flagged",
                    evidence_ids=["ev-sum-v11-001"],
                ),
                M2ComparisonCell(
                    policy_code="CMS-LCD-L9001",
                    payer_name=_CMS_MOCK.name,
                    status=ComparisonStatus.COMPARABLE,
                    normalized_value="combine_72158",
                    display_summary="Combined CPT-72158",
                    evidence_ids=["ev-cms-v1-002"],
                ),
            ],
        ),
        M2ComparisonRow(
            criterion_key="coverage_eligibility_adult",
            criterion_label="Outpatient Adult Coverage Status",
            category=VariationCategory.COVERAGE_ELIGIBILITY,
            row_status=ComparisonStatus.DIFFERENT,
            cells=[
                M2ComparisonCell(
                    policy_code="APX-RAD-104",
                    payer_name=_APEX.name,
                    status=ComparisonStatus.COMPARABLE,
                    normalized_value="covered_with_criteria",
                    display_summary="Covered (clinical criteria)",
                    evidence_ids=["ev-apx-v2-001"],
                ),
                M2ComparisonCell(
                    policy_code="MER-IMG-221",
                    payer_name=_MERIDIAN.name,
                    status=ComparisonStatus.COMPARABLE,
                    normalized_value="covered_with_criteria",
                    display_summary="Covered (clinical criteria)",
                    evidence_ids=["ev-mer-v2-001"],
                ),
                M2ComparisonCell(
                    policy_code="SUM-RAD-088",
                    payer_name=_SUMMIT.name,
                    status=ComparisonStatus.DIFFERENT,
                    normalized_value="covered_specialist_tier",
                    display_summary="Covered (specialist tiering)",
                    evidence_ids=["ev-sum-v11-001"],
                ),
                M2ComparisonCell(
                    policy_code="CMS-LCD-L9001",
                    payer_name=_CMS_MOCK.name,
                    status=ComparisonStatus.COMPARABLE,
                    normalized_value="covered_reasonable_necessary",
                    display_summary="Covered (reasonable & nec.)",
                    evidence_ids=["ev-cms-v1-001"],
                ),
            ],
        ),
    ]

    lumbar_variations = [
        M2DetectedVariation(
            variation_key="var-lumbar-pa-waiver",
            service_reference="Lumbar Spine MRI (CPT-72148)",
            criterion_key="prior_authorization",
            category=VariationCategory.PRIOR_AUTHORIZATION,
            title="Divergent prior authorization requirement & specialist waiver for CPT-72148",
            description=(
                "Apex mandates prior authorization for all outpatient lumbar MRI codes regardless "
                "of specialty, SummitCare waives PA solely for non-contrast CPT-72148 ordered by "
                "participating spine specialists, and the illustrative CMS Medicare baseline has no "
                "routine pre-service PA."
            ),
            severity_signal=SeveritySignal.HIGH,
            applicability_status=ApplicabilityStatus.ALIGNED,
            verification_status=VariationVerificationStatus.VERIFIED,
            policy_details=[
                M2VariationPolicyDetail(
                    payer_name=_APEX.name,
                    policy_code="APX-RAD-104",
                    version_label="v2.0",
                    value="Required (all specialties)",
                    status=ComparisonStatus.DIFFERENT,
                    evidence_ids=["ev-apx-v2-002"],
                ),
                M2VariationPolicyDetail(
                    payer_name=_SUMMIT.name,
                    policy_code="SUM-RAD-088",
                    version_label="v1.1",
                    value="Waived for CPT-72148 (participating spine specialist)",
                    status=ComparisonStatus.DIFFERENT,
                    evidence_ids=["ev-sum-v11-001"],
                ),
                M2VariationPolicyDetail(
                    payer_name=_CMS_MOCK.name,
                    policy_code="CMS-LCD-L9001",
                    version_label="v1.0",
                    value="Not required (post-payment review)",
                    status=ComparisonStatus.DIFFERENT,
                    evidence_ids=["ev-cms-v1-001"],
                ),
            ],
            evidence_ids=["ev-apx-v2-002", "ev-sum-v11-001", "ev-cms-v1-001"],
            rule_engine_flag="RULE_DIFF_PA_GATE",
        ),
        M2DetectedVariation(
            variation_key="var-lumbar-conservative-weeks",
            service_reference="Lumbar Spine MRI (CPT-72148/72149/72158)",
            criterion_key="conservative_therapy_duration",
            category=VariationCategory.MEDICAL_NECESSITY,
            title="Conservative therapy duration threshold diverges (6 weeks vs 4 weeks)",
            description=(
                "Apex v2.0 increased its conservative management prerequisite from 4 weeks to 6 "
                "weeks (matching SummitCare v1.1), while Meridian v2.0 and the illustrative CMS "
                "baseline remain aligned at 4 weeks."
            ),
            severity_signal=SeveritySignal.HIGH,
            applicability_status=ApplicabilityStatus.ALIGNED,
            verification_status=VariationVerificationStatus.VERIFIED,
            policy_details=[
                M2VariationPolicyDetail(
                    payer_name=_APEX.name,
                    policy_code="APX-RAD-104",
                    version_label="v2.0",
                    value="6 weeks (changed from 4 weeks)",
                    status=ComparisonStatus.DIFFERENT,
                    evidence_ids=["ev-apx-v2-001"],
                ),
                M2VariationPolicyDetail(
                    payer_name=_MERIDIAN.name,
                    policy_code="MER-IMG-221",
                    version_label="v2.0",
                    value="4 weeks",
                    status=ComparisonStatus.COMPARABLE,
                    evidence_ids=["ev-mer-v2-001"],
                ),
                M2VariationPolicyDetail(
                    payer_name=_CMS_MOCK.name,
                    policy_code="CMS-LCD-L9001",
                    version_label="v1.0",
                    value="4 weeks (typical)",
                    status=ComparisonStatus.COMPARABLE,
                    evidence_ids=["ev-cms-v1-001"],
                ),
            ],
            evidence_ids=["ev-apx-v2-001", "ev-mer-v2-001", "ev-cms-v1-001"],
            rule_engine_flag="RULE_DIFF_DURATION_GT",
        ),
        M2DetectedVariation(
            variation_key="var-lumbar-repeat-limit",
            service_reference="Lumbar Spine MRI (CPT-72148/72149/72158)",
            criterion_key="repeat_imaging_limit",
            category=VariationCategory.FREQUENCY_UTILIZATION,
            title="Annual repeat-imaging cap varies (1 vs 2 studies per rolling 12 months)",
            description=(
                "Apex v2.0 and Meridian v2.0 cap routine repeat MRI at 1 examination per rolling "
                "12 months (Meridian tightened from 2 to 1 in v2.0), whereas SummitCare v1.1 allows "
                "up to 2 examinations per 12-month benefit year for separate episodes."
            ),
            severity_signal=SeveritySignal.MODERATE,
            applicability_status=ApplicabilityStatus.ALIGNED,
            verification_status=VariationVerificationStatus.VERIFIED,
            policy_details=[
                M2VariationPolicyDetail(
                    payer_name=_APEX.name,
                    policy_code="APX-RAD-104",
                    version_label="v2.0",
                    value="1 study / 12 months",
                    status=ComparisonStatus.DIFFERENT,
                    evidence_ids=["ev-apx-v2-004"],
                ),
                M2VariationPolicyDetail(
                    payer_name=_MERIDIAN.name,
                    policy_code="MER-IMG-221",
                    version_label="v2.0",
                    value="1 study / 12 months",
                    status=ComparisonStatus.DIFFERENT,
                    evidence_ids=["ev-mer-v2-002"],
                ),
                M2VariationPolicyDetail(
                    payer_name=_SUMMIT.name,
                    policy_code="SUM-RAD-088",
                    version_label="v1.1",
                    value="2 studies / 12 months",
                    status=ComparisonStatus.DIFFERENT,
                    evidence_ids=["ev-sum-v11-002"],
                ),
            ],
            evidence_ids=["ev-apx-v2-004", "ev-mer-v2-002", "ev-sum-v11-002"],
            rule_engine_flag="RULE_DIFF_NUMERIC_CAP",
        ),
        M2DetectedVariation(
            variation_key="var-lumbar-combined-coding",
            service_reference="Lumbar Spine MRI (CPT-72148 / CPT-72149 / CPT-72158)",
            criterion_key="same_day_combined_coding",
            category=VariationCategory.CODING_PAYMENT_RULES,
            title="Same-day combined contrast coding policy explicit in Apex & CMS, absent in Meridian",
            description=(
                "Apex v2.0 and the illustrative CMS LCD explicitly require billing combined code "
                "CPT-72158 instead of separate CPT-72148 + CPT-72149 on the same encounter date. "
                "Meridian v2.0 does not explicitly state a same-day bundling rule in the reviewed excerpt."
            ),
            severity_signal=SeveritySignal.HIGH,
            applicability_status=ApplicabilityStatus.ALIGNED,
            verification_status=VariationVerificationStatus.VERIFIED,
            policy_details=[
                M2VariationPolicyDetail(
                    payer_name=_APEX.name,
                    policy_code="APX-RAD-104",
                    version_label="v2.0",
                    value="Combined CPT-72158 required",
                    status=ComparisonStatus.COMPARABLE,
                    evidence_ids=["ev-apx-v2-003"],
                ),
                M2VariationPolicyDetail(
                    payer_name=_CMS_MOCK.name,
                    policy_code="CMS-LCD-L9001",
                    version_label="v1.0",
                    value="Combined CPT-72158 guidance",
                    status=ComparisonStatus.COMPARABLE,
                    evidence_ids=["ev-cms-v1-002"],
                ),
            ],
            evidence_ids=["ev-apx-v2-003", "ev-cms-v1-002"],
            rule_engine_flag="RULE_MISSING_COMPANION_EDIT",
        ),
        M2DetectedVariation(
            variation_key="var-lumbar-specialist-eligibility",
            service_reference="Lumbar Spine MRI (CPT-72148)",
            criterion_key="coverage_eligibility_adult",
            category=VariationCategory.COVERAGE_ELIGIBILITY,
            title="Ordering-provider eligibility tiering differs across commercial policies",
            description=(
                "SummitCare distinguishes participating spine specialists for streamlined access, "
                "whereas Apex and Meridian apply uniform eligibility criteria across ordering specialties."
            ),
            severity_signal=SeveritySignal.MODERATE,
            applicability_status=ApplicabilityStatus.ALIGNED,
            verification_status=VariationVerificationStatus.VERIFIED,
            policy_details=[
                M2VariationPolicyDetail(
                    payer_name=_SUMMIT.name,
                    policy_code="SUM-RAD-088",
                    version_label="v1.1",
                    value="Specialist tiering applied",
                    status=ComparisonStatus.DIFFERENT,
                    evidence_ids=["ev-sum-v11-001"],
                ),
                M2VariationPolicyDetail(
                    payer_name=_APEX.name,
                    policy_code="APX-RAD-104",
                    version_label="v2.0",
                    value="Uniform ordering-provider rules",
                    status=ComparisonStatus.COMPARABLE,
                    evidence_ids=["ev-apx-v2-002"],
                ),
            ],
            evidence_ids=["ev-sum-v11-001", "ev-apx-v2-002"],
            rule_engine_flag="RULE_DIFF_ELIGIBILITY_TIER",
        ),
        M2DetectedVariation(
            variation_key="var-lumbar-positional-exclusion",
            service_reference="Positional / Upright Lumbar MRI",
            criterion_key="positional_upright_mri",
            category=VariationCategory.EXCLUSIONS_RESTRICTIONS,
            title="Positional/upright MRI explicitly excluded by Apex; incomplete evidence elsewhere",
            description=(
                "Apex v2.0 explicitly excludes standing/positional MRI units. Meridian's scanned "
                "appendix is OCR-incomplete and SummitCare's candidate citation failed verification; "
                "this variation is flagged for analyst confirmation prior to automated lead generation."
            ),
            severity_signal=SeveritySignal.LOW,
            applicability_status=ApplicabilityStatus.PARTIAL,
            verification_status=VariationVerificationStatus.NEEDS_REVIEW,
            policy_details=[
                M2VariationPolicyDetail(
                    payer_name=_APEX.name,
                    policy_code="APX-RAD-104",
                    version_label="v2.0",
                    value="Explicitly excluded",
                    status=ComparisonStatus.DIFFERENT,
                    evidence_ids=["ev-apx-v2-005"],
                ),
                M2VariationPolicyDetail(
                    payer_name=_MERIDIAN.name,
                    policy_code="MER-IMG-221",
                    version_label="v2.0",
                    value="Unknown (OCR incomplete)",
                    status=ComparisonStatus.UNKNOWN,
                    evidence_ids=["ev-mer-v2-003"],
                ),
            ],
            evidence_ids=["ev-apx-v2-005", "ev-mer-v2-003", "ev-sum-v11-003"],
            rule_engine_flag="RULE_INCOMPLETE_EVIDENCE_HOLD",
        ),
        M2DetectedVariation(
            variation_key="var-lumbar-oncology-pa-ambiguity",
            service_reference="Lumbar Spine MRI — Oncology Surveillance",
            criterion_key="prior_authorization",
            category=VariationCategory.PRIOR_AUTHORIZATION,
            title="Ambiguous Meridian oncology exemption scope (held out of insight engine)",
            description=(
                "Candidate variation detected where Meridian exempts oncology surveillance from "
                "conservative-care wait, but evidence semantic-support check returned False. "
                "Unverified variations must NOT be converted into payment-integrity insights."
            ),
            severity_signal=SeveritySignal.MODERATE,
            applicability_status=ApplicabilityStatus.UNKNOWN,
            verification_status=VariationVerificationStatus.UNVERIFIED,
            policy_details=[
                M2VariationPolicyDetail(
                    payer_name=_MERIDIAN.name,
                    policy_code="MER-IMG-221",
                    version_label="v2.0",
                    value="Ambiguous exemption wording",
                    status=ComparisonStatus.UNKNOWN,
                    evidence_ids=["ev-mer-v2-004"],
                )
            ],
            evidence_ids=["ev-mer-v2-004"],
            rule_engine_flag="RULE_AMBIGUOUS_LOGIC",
        ),
    ]

    tka_rows = [
        M2ComparisonRow(
            criterion_key="tka_bmi_threshold",
            criterion_label="BMI Eligibility Cutoff",
            category=VariationCategory.EXCLUSIONS_RESTRICTIONS,
            row_status=ComparisonStatus.DIFFERENT,
            cells=[
                M2ComparisonCell(
                    policy_code="APX-ORT-302",
                    payer_name=_APEX.name,
                    status=ComparisonStatus.DIFFERENT,
                    normalized_value="bmi_lt_40",
                    display_summary="BMI < 40 (ASC hard limit)",
                    evidence_ids=["ev-apx-ort-001"],
                ),
                M2ComparisonCell(
                    policy_code="MER-ORT-415",
                    payer_name=_MERIDIAN.name,
                    status=ComparisonStatus.DIFFERENT,
                    normalized_value="individualized_review",
                    display_summary="Individualized review (conflict noted)",
                    evidence_ids=["ev-mer-ort-001", "ev-mer-ort-002"],
                    notes="Footnote conflict flagged for human review.",
                ),
            ],
        ),
        M2ComparisonRow(
            criterion_key="tka_conservative_weeks",
            criterion_label="Non-Operative Care Duration",
            category=VariationCategory.MEDICAL_NECESSITY,
            row_status=ComparisonStatus.COMPARABLE,
            cells=[
                M2ComparisonCell(
                    policy_code="APX-ORT-302",
                    payer_name=_APEX.name,
                    status=ComparisonStatus.COMPARABLE,
                    normalized_value="12_weeks",
                    display_summary="12 weeks",
                    evidence_ids=["ev-apx-ort-001"],
                ),
                M2ComparisonCell(
                    policy_code="MER-ORT-415",
                    payer_name=_MERIDIAN.name,
                    status=ComparisonStatus.COMPARABLE,
                    normalized_value="12_weeks",
                    display_summary="12 weeks",
                    evidence_ids=["ev-mer-ort-001"],
                ),
            ],
        ),
        M2ComparisonRow(
            criterion_key="tka_setting_scope",
            criterion_label="Care Setting Eligibility",
            category=VariationCategory.COVERAGE_ELIGIBILITY,
            row_status=ComparisonStatus.UNKNOWN,
            cells=[
                M2ComparisonCell(
                    policy_code="APX-ORT-302",
                    payer_name=_APEX.name,
                    status=ComparisonStatus.DIFFERENT,
                    normalized_value="asc_only",
                    display_summary="Outpatient ASC scope",
                    evidence_ids=["ev-apx-ort-001"],
                ),
                M2ComparisonCell(
                    policy_code="MER-ORT-415",
                    payer_name=_MERIDIAN.name,
                    status=ComparisonStatus.UNKNOWN,
                    normalized_value="hospital_scope",
                    display_summary="Inpatient / Hospital (jurisdiction differs)",
                    evidence_ids=["ev-mer-ort-001"],
                ),
            ],
        ),
    ]

    tka_variations = [
        M2DetectedVariation(
            variation_key="var-tka-bmi-exclusion",
            service_reference="Total Knee Arthroplasty (CPT-27447)",
            criterion_key="tka_bmi_threshold",
            category=VariationCategory.EXCLUSIONS_RESTRICTIONS,
            title="Hard BMI < 40 cutoff vs individualized risk attestation (care-setting difference)",
            description=(
                "Apex ASC policy applies a hard BMI < 40 eligibility restriction, while Meridian's "
                "regional hospital policy specifies individualized risk attestation (and carries a "
                "conflicting footnote referencing BMI >= 45). Compare cautiously due to care-setting "
                "and jurisdiction mismatch."
            ),
            severity_signal=SeveritySignal.MODERATE,
            applicability_status=ApplicabilityStatus.PARTIAL,
            verification_status=VariationVerificationStatus.VERIFIED,
            policy_details=[
                M2VariationPolicyDetail(
                    payer_name=_APEX.name,
                    policy_code="APX-ORT-302",
                    version_label="v1.0",
                    value="BMI < 40 required (ASC)",
                    status=ComparisonStatus.DIFFERENT,
                    evidence_ids=["ev-apx-ort-001"],
                ),
                M2VariationPolicyDetail(
                    payer_name=_MERIDIAN.name,
                    policy_code="MER-ORT-415",
                    version_label="v1.0",
                    value="Individualized review (conflicting footnote)",
                    status=ComparisonStatus.DIFFERENT,
                    evidence_ids=["ev-mer-ort-001", "ev-mer-ort-002"],
                ),
            ],
            evidence_ids=["ev-apx-ort-001", "ev-mer-ort-001", "ev-mer-ort-002"],
            rule_engine_flag="RULE_DIFF_SETTING_RESTRICT",
        )
    ]

    return [
        M2ComparisonBundle(
            comparison_key="comp-lumbar-mri-2026",
            title="Outpatient Lumbar Spine MRI — Multi-Payer Benchmark (2026)",
            service_category="Lumbar Spine Imaging",
            procedure_codes=["CPT-72148", "CPT-72149", "CPT-72158"],
            baseline_policy_code="CMS-LCD-L9001",
            baseline_label="CMS Medicare Baseline — LCD Ref [MOCK] (v1.0)",
            compared_policy_codes=[
                "APX-RAD-104",
                "MER-IMG-221",
                "SUM-RAD-088",
                "CMS-LCD-L9001",
            ],
            applicability_aligned=True,
            applicability_notes=(
                "Aligned across outpatient adult lumbar spine MRI scope (non-emergent). "
                "Note: Illustrative Medicare baseline reflects Part B LCD guidance, not commercial plan benefits."
            ),
            criteria_matrix=lumbar_rows,
            variations=lumbar_variations,
            is_mock=True,
        ),
        M2ComparisonBundle(
            comparison_key="comp-tka-2026",
            title="Total Knee Arthroplasty — Partial Applicability Benchmark (2026)",
            service_category="Total Knee Arthroplasty",
            procedure_codes=["CPT-27447", "CPT-27486"],
            baseline_policy_code=None,
            baseline_label="No directly applicable Medicare baseline identified",
            compared_policy_codes=["APX-ORT-302", "MER-ORT-415"],
            applicability_aligned=False,
            applicability_notes=(
                "Partial applicability warning: Apex targets national outpatient ASC setting while "
                "Meridian covers US Northeast inpatient/hospital setting. No matching Medicare LCD "
                "was forced into this comparison."
            ),
            criteria_matrix=tka_rows,
            variations=tka_variations,
            is_mock=True,
        ),
    ]


def build_mock_reasoning_graph(
    *,
    policy_id: str,
    policy_code: str,
    payer_name: str,
    version_label: str | None,
    neo4j_graph_id: str | None,
) -> ReasoningGraphOut | None:
    """Return a rich React Flow-ready Policy Reasoning Graph via Member 2 mock adapter."""
    graph_id = neo4j_graph_id or f"neo4j-graph-{policy_code.lower()}"
    ver = version_label or "v1.0"

    if policy_code == "APX-RAD-104":
        nodes = [
            GraphNodeOut(
                id="n-policy",
                node_type="policy",
                label=f"APX-RAD-104 ({ver})",
                subtitle=payer_name,
                position=GraphNodePosition(x=40, y=220),
                status="active",
                metadata={"effective_date": "2026-07-01", "jurisdiction": "US National Commercial"},
                evidence_ids=[],
            ),
            GraphNodeOut(
                id="n-prev",
                node_type="policy",
                label="APX-RAD-104 (v1.1)",
                subtitle="Superseded version",
                position=GraphNodePosition(x=40, y=60),
                status="superseded",
                metadata={"effective_date": "2025-09-01", "change_type": "wording_only"},
                evidence_ids=["ev-apx-v11-001"],
            ),
            GraphNodeOut(
                id="n-service",
                node_type="service",
                label="Lumbar Spine MRI",
                subtitle="Outpatient Adult",
                position=GraphNodePosition(x=310, y=220),
                status="scoped",
                metadata={"setting": "Outpatient", "population": "Adults (18+)"},
                evidence_ids=[],
            ),
            GraphNodeOut(
                id="n-code",
                node_type="code",
                label="CPT-72148 / 72149 / 72158",
                subtitle="Procedure code refs",
                position=GraphNodePosition(x=310, y=60),
                status="verified",
                metadata={"note": "Code identifiers only; no licensed descriptions stored."},
                evidence_ids=["ev-apx-v2-002"],
            ),
            GraphNodeOut(
                id="n-pa",
                node_type="prior_auth",
                label="Prior Auth Required",
                subtitle="All ordering specialties",
                position=GraphNodePosition(x=590, y=40),
                status="required",
                metadata={"rule_id": "rule-apx-pa-all"},
                evidence_ids=["ev-apx-v2-002"],
            ),
            GraphNodeOut(
                id="n-crit",
                node_type="clinical_criterion",
                label="6 Weeks Conservative Care",
                subtitle="Raised from 4 weeks in v2.0",
                position=GraphNodePosition(x=590, y=170),
                status="verified",
                metadata={"logic": "conservative_weeks >= 6 OR red_flag == true"},
                evidence_ids=["ev-apx-v2-001"],
            ),
            GraphNodeOut(
                id="n-limit",
                node_type="limit",
                label="1 Study / 12 Months",
                subtitle="Chronic unchanged symptoms",
                position=GraphNodePosition(x=590, y=300),
                status="verified",
                metadata={"window": "rolling_12_months"},
                evidence_ids=["ev-apx-v2-004"],
            ),
            GraphNodeOut(
                id="n-excl",
                node_type="exclusion",
                label="Positional / Upright MRI",
                subtitle="Excluded indication",
                position=GraphNodePosition(x=590, y=420),
                status="excluded",
                metadata={"reason": "Not meeting routine coverage standards"},
                evidence_ids=["ev-apx-v2-005"],
            ),
            GraphNodeOut(
                id="n-decision",
                node_type="decision",
                label="Covered w/ Criteria",
                subtitle="Conditional coverage outcome",
                position=GraphNodePosition(x=890, y=170),
                status="covered_with_criteria",
                metadata={"rule_engine_evaluated": True},
                evidence_ids=["ev-apx-v2-001", "ev-apx-v2-002"],
            ),
            GraphNodeOut(
                id="n-pay",
                node_type="payment_rule",
                label="Bill Combined CPT-72158",
                subtitle="Modifiers -26 / -TC apply",
                position=GraphNodePosition(x=890, y=320),
                status="verified",
                metadata={"unbundling_flag": "CPT-72148 + CPT-72149 same encounter"},
                evidence_ids=["ev-apx-v2-003"],
            ),
            GraphNodeOut(
                id="n-ev1",
                node_type="evidence",
                label="ev-apx-v2-001 (p.4)",
                subtitle="Sec 3.1 • Verified",
                position=GraphNodePosition(x=1160, y=170),
                status="verified",
                metadata={"source_document_id": "doc-apx-rad-104-v2-0", "page": 4},
                evidence_ids=["ev-apx-v2-001"],
            ),
        ]
        edges = [
            GraphEdgeOut(id="e1", source="n-policy", target="n-prev", relationship="SUPERSEDES", label="SUPERSEDES"),
            GraphEdgeOut(id="e2", source="n-policy", target="n-service", relationship="APPLIES_TO", label="APPLIES_TO"),
            GraphEdgeOut(id="e3", source="n-service", target="n-code", relationship="CODED_AS", label="CODED_AS"),
            GraphEdgeOut(id="e4", source="n-service", target="n-pa", relationship="REQUIRES", label="REQUIRES"),
            GraphEdgeOut(id="e5", source="n-service", target="n-crit", relationship="REQUIRES", label="REQUIRES"),
            GraphEdgeOut(id="e6", source="n-service", target="n-limit", relationship="LIMITS", label="LIMITS"),
            GraphEdgeOut(id="e7", source="n-service", target="n-excl", relationship="EXCLUDES", label="EXCLUDES"),
            GraphEdgeOut(id="e8", source="n-pa", target="n-decision", relationship="RESULTS_IN", label="RESULTS_IN"),
            GraphEdgeOut(id="e9", source="n-crit", target="n-decision", relationship="RESULTS_IN", label="RESULTS_IN"),
            GraphEdgeOut(id="e10", source="n-decision", target="n-pay", relationship="APPLIES_TO", label="APPLIES_TO"),
            GraphEdgeOut(id="e11", source="n-ev1", target="n-crit", relationship="SUPPORTS", label="SUPPORTS"),
        ]
    else:
        nodes = [
            GraphNodeOut(
                id="n-policy",
                node_type="policy",
                label=f"{policy_code} ({ver})",
                subtitle=payer_name,
                position=GraphNodePosition(x=50, y=200),
                status="active",
                metadata={"policy_id": policy_id, "neo4j_graph_id": graph_id},
                evidence_ids=[],
            ),
            GraphNodeOut(
                id="n-service",
                node_type="service",
                label="Total Knee Arthroplasty" if "ORT" in policy_code else "Lumbar Spine MRI",
                subtitle="Outpatient Scope",
                position=GraphNodePosition(x=340, y=200),
                status="scoped",
                metadata={"neo4j_mock_graph": True},
                evidence_ids=[],
            ),
            GraphNodeOut(
                id="n-pa",
                node_type="prior_auth",
                label=(
                    "PA Waived (CPT-72148)"
                    if policy_code == "SUM-RAD-088"
                    else "Post-Pay Review Only"
                    if policy_code == "CMS-LCD-L9001"
                    else "Prior Auth Required"
                ),
                subtitle="Authorization rule",
                position=GraphNodePosition(x=630, y=90),
                status="verified",
                metadata={"policy_code": policy_code},
                evidence_ids=(
                    ["ev-sum-v11-001"]
                    if policy_code == "SUM-RAD-088"
                    else ["ev-cms-v1-001"]
                    if policy_code == "CMS-LCD-L9001"
                    else ["ev-mer-v2-004"]
                    if policy_code == "MER-IMG-221"
                    else ["ev-apx-ort-001"]
                    if policy_code == "APX-ORT-302"
                    else ["ev-mer-ort-001"]
                ),
            ),
            GraphNodeOut(
                id="n-crit",
                node_type="clinical_criterion",
                label=(
                    "12 Wks Non-Op Care"
                    if "ORT" in policy_code
                    else "6 Wks Conservative Care"
                    if policy_code == "SUM-RAD-088"
                    else "4 Wks Conservative Care"
                ),
                subtitle="Clinical necessity criterion",
                position=GraphNodePosition(x=630, y=240),
                status="verified",
                metadata={"source": "mock_adapter"},
                evidence_ids=[],
            ),
            GraphNodeOut(
                id="n-decision",
                node_type="decision",
                label="Covered w/ Criteria",
                subtitle="Illustrative outcome",
                position=GraphNodePosition(x=920, y=165),
                status="covered_with_criteria",
                metadata={"policy_code": policy_code},
                evidence_ids=[],
            ),
        ]
        edges = [
            GraphEdgeOut(id="e1", source="n-policy", target="n-service", relationship="APPLIES_TO", label="APPLIES_TO"),
            GraphEdgeOut(id="e2", source="n-service", target="n-pa", relationship="REQUIRES", label="REQUIRES"),
            GraphEdgeOut(id="e3", source="n-service", target="n-crit", relationship="REQUIRES", label="REQUIRES"),
            GraphEdgeOut(id="e4", source="n-pa", target="n-decision", relationship="RESULTS_IN", label="RESULTS_IN"),
            GraphEdgeOut(id="e5", source="n-crit", target="n-decision", relationship="RESULTS_IN", label="RESULTS_IN"),
        ]

    return ReasoningGraphOut(
        policy_id=policy_id,
        policy_code=policy_code,
        payer_name=payer_name,
        version_label=ver,
        neo4j_graph_id=graph_id,
        graph_source="mock_adapter",
        nodes=nodes,
        edges=edges,
        provenance_note=(
            "MOCK ADAPTER: Simulated Neo4j Policy Reasoning Graph. Graph topology is NOT duplicated "
            "in PostgreSQL; only `neo4j_graph_id` is stored as a pointer reference."
        ),
        is_mock=True,
    )


def build_mock_validation_metrics() -> list[dict]:
    """Honest validation metric records — no unmeasured accuracy numbers claimed."""
    return [
        {
            "metric_key": "val-coverage-auth-f1",
            "area": ValidationArea.COVERAGE_AUTHORIZATION.value,
            "metric_name": "Coverage & Prior Auth Exact-Match F1",
            "metric_value": None,
            "unit": "F1 (0-1)",
            "sample_size": None,
            "measurement_status": MeasurementStatus.NOT_YET_MEASURED.value,
            "notes": "Pending manually labelled reference set (10–15 policy documents). No accuracy claimed yet.",
            "is_mock": True,
        },
        {
            "metric_key": "val-codes-dates-norm",
            "area": ValidationArea.CODES_DATES_LIMITS.value,
            "metric_name": "Normalized Code, Date & Limit Accuracy",
            "metric_value": None,
            "unit": "accuracy (0-1)",
            "sample_size": None,
            "measurement_status": MeasurementStatus.NOT_YET_MEASURED.value,
            "notes": "Evaluates CPT identifier, effective date, and numeric utilization limit normalization.",
            "is_mock": True,
        },
        {
            "metric_key": "val-clinical-semantic-support",
            "area": ValidationArea.CLINICAL_CRITERIA.value,
            "metric_name": "Human Semantic-Support Agreement Rate",
            "metric_value": None,
            "unit": "rate (0-1)",
            "sample_size": None,
            "measurement_status": MeasurementStatus.NOT_YET_MEASURED.value,
            "notes": "Measured separately from quote existence via dual-reviewer annotation where feasible.",
            "is_mock": True,
        },
        {
            "metric_key": "val-evidence-citation-validity",
            "area": ValidationArea.EVIDENCE_TRACEABILITY.value,
            "metric_name": "Citation Existence & Source-Page Validity",
            "metric_value": None,
            "unit": "rate (0-1)",
            "sample_size": None,
            "measurement_status": MeasurementStatus.NOT_YET_MEASURED.value,
            "notes": "Checks whether cited passages exist verbatim on the referenced page and section.",
            "is_mock": True,
        },
        {
            "metric_key": "val-rule-engine-synthetic",
            "area": ValidationArea.RULE_ENGINE.value,
            "metric_name": "Deterministic Rule Engine Unit Coverage",
            "metric_value": None,
            "unit": "pass_rate (0-1)",
            "sample_size": None,
            "measurement_status": MeasurementStatus.MOCK_PLACEHOLDER.value,
            "notes": "Awaiting integration of Member 2's executable rule suite. Insight engine tests run separately via pytest.",
            "is_mock": True,
        },
        {
            "metric_key": "val-insight-human-relevance",
            "area": ValidationArea.INSIGHT_QUALITY.value,
            "metric_name": "Human Auditor Review-Lead Relevance Rate",
            "metric_value": None,
            "unit": "rate (0-1)",
            "sample_size": None,
            "measurement_status": MeasurementStatus.NOT_YET_MEASURED.value,
            "notes": "Tracks share of generated leads rated relevant and free of unsupported assertions by human reviewers.",
            "is_mock": True,
        },
    ]
