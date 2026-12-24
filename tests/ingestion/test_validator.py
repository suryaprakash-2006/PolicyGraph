"""Unit tests for ingestion.validator."""

from __future__ import annotations

from ingestion.schemas import ExtractedDocument, IngestionRecord, PayerType, PolicySourceEntry
from ingestion.validator import validate_pipeline_run


def test_validator_flags_missing_url_bad_date_duplicate_and_empty() -> None:
    s1 = PolicySourceEntry(
        policy_id="doc-1",
        policy_group_code="GRP-1",
        payer_code="P1",
        payer_name="Payer One",
        payer_type=PayerType.COMMERCIAL,
        policy_title="Policy One",
        policy_type="medical_coverage_policy",
        service_category="Sleep Studies",
        policy_number="001",
        publication_date="2026-08-01",
        effective_date="2026-07-01",  # precedes publication date -> warning
        source_url="not-a-valid-url",
    )
    s2 = PolicySourceEntry(
        policy_id="doc-2",
        policy_group_code="GRP-2",
        payer_code="P2",
        payer_name="Payer Two",
        payer_type=PayerType.COMMERCIAL,
        policy_title="Policy Two",
        policy_type="medical_coverage_policy",
        service_category="Sleep Studies",
        policy_number="",  # missing metadata -> error
        publication_date="2026-99-99",  # invalid date -> error
        source_url="https://example.org/p2.pdf",
    )
    ings = {
        "doc-1": IngestionRecord(
            policy_id="doc-1",
            source_url=s1.source_url,
            retrieval_date="2026-12-24",
            sha256_hash="a" * 64,
            download_status="success",
        ),
        "doc-2": IngestionRecord(
            policy_id="doc-2",
            source_url=s2.source_url,
            retrieval_date="2026-12-24",
            sha256_hash="a" * 64,
            is_duplicate=True,
            duplicate_of="doc-1",
            download_status="success",
        ),
    }
    exts = {
        "doc-1": ExtractedDocument(
            document_id="doc-1",
            policy_id="doc-1",
            policy_group_code="GRP-1",
            payer_name="Payer One",
            policy_title="Policy One",
            policy_number="001",
            version="current",
            source_url=s1.source_url,
            retrieval_date="2026-12-24",
            extraction_status="empty",
        ),
        "doc-2": ExtractedDocument(
            document_id="doc-2",
            policy_id="doc-2",
            policy_group_code="GRP-2",
            payer_name="Payer Two",
            policy_title="Policy Two",
            policy_number="",
            version="current",
            source_url=s2.source_url,
            retrieval_date="2026-12-24",
            extraction_status="corrupted",
        ),
    }

    report = validate_pipeline_run([s1, s2], ings, exts, tesseract_available=False)
    check_names = {i.check_name for i in report.issues}
    assert "invalid_source_url" in check_names
    assert "date_ordering" in check_names
    assert "missing_metadata" in check_names
    assert "invalid_date" in check_names
    assert "duplicate_document" in check_names
    assert "empty_document" in check_names
    assert "corrupted_document" in check_names
    assert report.duplicates_detected == 1
    assert report.tesseract_available is False
