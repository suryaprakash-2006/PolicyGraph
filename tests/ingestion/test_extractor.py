"""Unit tests for ingestion.extractor."""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz

from ingestion.extractor import (
    detect_policy_dates,
    detect_policy_number,
    detect_proprietary_markers,
    extract_document,
    is_probable_heading,
)
from ingestion.schemas import IngestionRecord, PayerType, PolicySourceEntry


def _sample_source(policy_id: str = "uhc-test-001") -> PolicySourceEntry:
    return PolicySourceEntry(
        policy_id=policy_id,
        policy_group_code="UHC-TEST-001",
        payer_code="UHC",
        payer_name="UnitedHealthcare",
        payer_type=PayerType.COMMERCIAL,
        policy_title="Test Sleep Policy",
        policy_type="medical_coverage_policy",
        service_category="Sleep Studies",
        policy_number="TEST-001",
        source_url="https://example.org/test-sleep.pdf",
    )


def _create_two_page_pdf_with_table(path: Path) -> None:
    doc = fitz.open()
    p1 = doc.new_page()
    p1.insert_text(
        (50, 60),
        "Effective Date: July 1, 2026\n"
        "Publication Date: May 15, 2026\n"
        "COVERAGE RATIONALE\n"
        "Home sleep apnea testing is medically necessary for adults with suspected OSA.\n"
        "InterQual criteria may be referenced by reviewers.",
    )
    p2 = doc.new_page()
    p2.insert_text(
        (50, 60),
        "APPLICABLE CODES\n"
        "CPT 95806 and 95810 are evaluated under this policy.\n"
        "LIMITATIONS\n"
        "Repeat testing requires documented clinical change.",
    )
    # Draw a simple 2x2 grid table on page 2 for pdfplumber
    rect_coords = [(50, 140, 350, 200)]
    shape = p2.new_shape()
    shape.draw_rect(fitz.Rect(*rect_coords[0]))
    shape.draw_line((50, 170), (350, 170))
    shape.draw_line((200, 140), (200, 200))
    shape.finish(color=(0, 0, 0), width=1)
    shape.commit()
    p2.insert_text((60, 160), "Code")
    p2.insert_text((210, 160), "Category")
    p2.insert_text((60, 190), "95806")
    p2.insert_text((210, 190), "HSAT")
    doc.save(str(path))
    doc.close()


def test_extract_pdf_preserves_pages_sections_tables_and_dates(tmp_path: Path) -> None:
    pdf_path = tmp_path / "test-sleep.pdf"
    _create_two_page_pdf_with_table(pdf_path)

    ing = IngestionRecord(
        policy_id="uhc-test-001",
        source_url="https://example.org/test-sleep.pdf",
        retrieval_date="2026-12-24",
        content_type="application/pdf",
        original_filename="test-sleep.pdf",
        local_path=str(pdf_path),
        local_filename="uhc-test-001__test-sleep.pdf",
        file_size_bytes=pdf_path.stat().st_size,
        sha256_hash="a" * 64,
        download_status="success",
    )

    doc = extract_document(_sample_source(), ing)
    assert doc.extraction_status == "success"
    assert doc.page_count == 2
    assert doc.detected_effective_date == "2026-07-01"
    assert doc.detected_publication_date == "2026-05-15"
    assert "interqual" in doc.proprietary_markers_detected

    # Verify page numbers are preserved separately and never merged
    assert [p.page_number for p in doc.pages] == [1, 2]
    for page in doc.pages:
        for seg in page.segments:
            assert seg.document_id == "uhc-test-001"
            assert seg.page_number == page.page_number
            assert seg.source_document_ref == "test-sleep.pdf"

    assert any(t.page_number == 2 for t in doc.pages[1].tables)


def test_extract_corrupted_pdf_detected(tmp_path: Path) -> None:
    bad_pdf = tmp_path / "broken.pdf"
    bad_pdf.write_text("<html>not a pdf</html>", encoding="utf-8")

    ing = IngestionRecord(
        policy_id="uhc-test-001",
        source_url="https://example.org/broken.pdf",
        retrieval_date="2026-12-24",
        content_type="application/pdf",
        local_path=str(bad_pdf),
        local_filename="broken.pdf",
        download_status="success",
    )
    doc = extract_document(_sample_source(), ing)
    assert doc.extraction_status == "corrupted"


def test_extract_html_preserves_sections_and_tables(tmp_path: Path) -> None:
    html_path = tmp_path / "policy.html"
    body = "<html><body><main>"
    body += "<h1>Obesity Surgery Policy</h1>"
    body += "<p>" + ("Bariatric surgery clinical criteria for adults. " * 12) + "</p>"
    body += "<h2>Coverage Criteria</h2>"
    body += "<p>Documentation of prior medical weight management required.</p>"
    body += "<table><tr><th>Code</th><th>Type</th></tr><tr><td>43644</td><td>Bypass</td></tr></table>"
    body += "</main></body></html>"
    html_path.write_text(body, encoding="utf-8")

    ing = IngestionRecord(
        policy_id="aetna-test-001",
        source_url="https://example.org/policy.html",
        retrieval_date="2026-12-24",
        content_type="text/html",
        original_filename="policy.html",
        local_path=str(html_path),
        local_filename="aetna-test-001__policy.html",
        download_status="success",
    )
    doc = extract_document(_sample_source("aetna-test-001"), ing)
    assert doc.extraction_status == "success"
    assert doc.total_tables == 1
    assert any(seg.section_heading == "Coverage Criteria" for seg in doc.pages[0].segments)


def test_heading_and_date_helpers() -> None:
    assert is_probable_heading("COVERAGE RATIONALE") is True
    assert is_probable_heading("3.1 Conservative Therapy Criteria") is True
    assert is_probable_heading("This is a regular long sentence describing something.") is False
    pub, eff = detect_policy_dates("Published: January 5, 2026\nEffective Date: 03/01/2026")
    assert pub == "2026-01-05"
    assert eff == "2026-03-01"
    _, eff_dots = detect_policy_dates("Effective Date .................... 7/15/2026")
    assert eff_dots == "2026-07-15"
    assert "mcg" in detect_proprietary_markers("Per MCG guidelines.")
    assert detect_policy_number("Policy Number: 2026T0362SS\nEffective 12/01/2026") == "2026T0362SS"
    assert detect_policy_number("Policy No. 2026T0009VV") == "2026T0009VV"
    assert detect_policy_number("No number present here.") is None


def test_extract_pdf_detects_policy_number_and_skips_banner_frame(tmp_path: Path) -> None:
    pdf_path = tmp_path / "banner.pdf"
    doc = fitz.open()
    p1 = doc.new_page()
    shape = p1.new_shape()
    shape.draw_rect(fitz.Rect(40, 30, 550, 60))
    shape.draw_line((150, 30), (150, 60))
    shape.draw_line((440, 30), (440, 60))
    shape.finish(color=(0, 0, 0), width=1)
    shape.commit()
    p1.insert_text((170, 50), "UnitedHealthcare Commercial Policy")
    p1.insert_text(
        (50, 100),
        "Policy Number: 2026T0362SS\nEffective Date: December 1, 2026\nCOVERAGE RATIONALE\nCovered criteria text.",
    )
    doc.save(str(pdf_path))
    doc.close()

    ing = IngestionRecord(
        policy_id="uhc-banner-001",
        source_url="https://example.org/banner.pdf",
        retrieval_date="2026-12-24",
        content_type="application/pdf",
        original_filename="banner.pdf",
        local_path=str(pdf_path),
        local_filename="uhc-banner-001__banner.pdf",
        file_size_bytes=pdf_path.stat().st_size,
        sha256_hash="b" * 64,
        download_status="success",
    )
    ext = extract_document(_sample_source("uhc-banner-001"), ing)
    assert ext.policy_number == "2026T0362SS"
    assert ext.detected_effective_date == "2026-12-01"
    assert ext.total_tables == 0


def test_extract_cms_ncd_json(tmp_path: Path) -> None:
    import json

    json_path = tmp_path / "ncd_57_v5.json"
    payload = {
        "data": [
            {
                "document_id": "57",
                "document_version": 5,
                "document_display_id": "100.1",
                "title": "Bariatric Surgery",
                "effective_date": "09/24/2013",
                "implementation_date": "12/17/2013",
                "benefit_category": "Inpatient Hospital Services",
                "indications_limitations": "&lt;p&gt;&lt;strong&gt;Covered&lt;/strong&gt; for qualifying beneficiaries.&lt;/p&gt;",
                "revision_history": "&lt;p&gt;Updated 03/2025.&lt;/p&gt;",
            }
        ]
    }
    json_path.write_text(json.dumps(payload), encoding="utf-8")
    ing = IngestionRecord(
        policy_id="cms-ncd-100-1-v5",
        source_url="https://api.coverage.cms.gov/v1/data/ncd?ncdid=57&ncdver=5",
        retrieval_date="2026-12-24",
        content_type="application/json",
        original_filename="ncd_57_v5.json",
        local_path=str(json_path),
        local_filename="cms-ncd-100-1-v5__ncd_57_v5.json",
        download_status="success",
    )
    doc = extract_document(_sample_source("cms-ncd-100-1-v5"), ing)
    assert doc.extraction_status == "success"
    assert doc.detected_effective_date == "2013-09-24"
    assert doc.detected_publication_date is None
    assert doc.total_segments == 3
    assert all(seg.extraction_method == "cms_ncd_json" for seg in doc.pages[0].segments)

