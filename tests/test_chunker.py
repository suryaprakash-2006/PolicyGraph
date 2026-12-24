from __future__ import annotations

from extraction.chunker import ChunkingConfig, chunk_passages, merge_extracted_policies
from schemas.policy_schema import (
    AuthorizationRequiredStatus,
    CoverageStatus,
    Evidence,
    ExtractedPolicy,
    PayerJurisdiction,
    PolicyInputMetadata,
)


def test_chunk_empty_document() -> None:
    res = chunk_passages(
        [],
        policy_code="POL-EMPTY",
        version_label="current",
        source_document_hash="a" * 64,
    )
    assert res.chunks == []
    assert res.skipped_chunks == []
    assert res.total_chars_input == 0


def test_chunk_continuation_pages_inherit_heading_and_preserve_provenance() -> None:
    passages = [
        {
            "page_number": 1,
            "section_heading": "Coverage Rationale",
            "extracted_text": "Bariatric surgery is covered when adults meet BMI criteria of at least 40.",
        },
        {
            "page_number": 2,
            "section_heading": None,
            "extracted_text": "Adolescents aged 12 to 17 years may qualify under separate severe obesity criteria.",
        },
        {
            "page_number": 15,
            "section_heading": "References",
            "extracted_text": "Pratt et al. 2018. Pediatric metabolic and bariatric surgery guidelines reference entry.",
        },
    ]
    res = chunk_passages(
        passages,
        policy_code="UHC-BARIATRIC-SURGERY",
        version_label="current",
        source_document_hash="b" * 64,
        config=ChunkingConfig(max_chars=500, overlap_chars=50, min_chunk_chars=10),
    )
    assert len(res.chunks) == 1
    assert res.chunks[0].page_start == 1
    assert res.chunks[0].page_end == 2
    assert res.chunks[0].section_headings == ["Coverage Rationale"]
    assert res.chunks[0].source_document_hash == "b" * 64
    assert res.chunks[0].segments[1].section_heading == "Coverage Rationale"
    assert len(res.skipped_chunks) == 1
    assert res.skipped_chunks[0].exclusion_reason == "reference_bibliography"


def test_chunk_boundaries_and_overlap_preserve_table_rows() -> None:
    table_text = "\n".join(
        f"Code {i:03d} | Criterion description row {i} | Coverage rule applies"
        for i in range(1, 20)
    )
    res = chunk_passages(
        [{"page_number": 3, "section_heading": "Applicable Codes", "extracted_text": table_text}],
        policy_code="TEST-TBL",
        version_label="v1",
        source_document_hash="c" * 64,
        config=ChunkingConfig(max_chars=300, overlap_chars=90, min_chunk_chars=10),
    )
    assert len(res.chunks) >= 2
    for ch in res.chunks:
        assert ch.char_count <= 300
        for line in ch.text.splitlines():
            assert line.startswith("Code ") and line.endswith("Coverage rule applies")


def test_merge_deduplicates_overlap_and_flags_conflicts() -> None:
    ev1 = Evidence(
        text="Prior authorization is required for surgery.",
        page_number=1,
        section="Coverage Rationale",
        verified_in_source=True,
        match_type="exact",
    )
    p1 = ExtractedPolicy.model_validate(
        {
            "metadata": {"policy_id": "P1", "payer_name": "Payer", "payer_type": "commercial"},
            "coverage": {
                "status": "conditional",
                "conditions": [{"statement": "Adults require BMI >= 40.", "evidence": [ev1.model_dump()]}],
            },
            "authorization": {"required": "yes"},
        }
    )
    p2 = ExtractedPolicy.model_validate(
        {
            "metadata": {"policy_id": "P1", "payer_name": "Payer", "payer_type": "commercial"},
            "coverage": {
                "status": "not_covered",
                "conditions": [{"statement": "Adults require BMI >= 40.", "evidence": [ev1.model_dump()]}],
            },
            "authorization": {"required": "no"},
        }
    )
    merged = merge_extracted_policies(
        [p1, p2],
        metadata_override=PolicyInputMetadata(
            policy_id="P1",
            payer_name="Payer",
            payer_type=PayerJurisdiction.COMMERCIAL,
            policy_version="current",
            effective_date="2026-12-01",
        ),
    )
    assert len(merged.coverage.conditions) == 1
    assert len(merged.coverage.conditions[0].evidence) == 1
    assert merged.coverage.conditions[0].evidence[0].evidence_id == "EV-001"
    assert merged.coverage.status == CoverageStatus.CONDITIONAL
    assert merged.authorization.required == AuthorizationRequiredStatus.CONDITIONAL
    assert merged.requires_manual_review is True
    assert any(f.field_path == "coverage.status" for f in merged.manual_review_flags)
    assert any(f.field_path == "authorization.required" for f in merged.manual_review_flags)
