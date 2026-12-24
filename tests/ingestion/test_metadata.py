"""Unit tests for ingestion.metadata (policy_inventory.xlsx & M1->M3 contract)."""

from __future__ import annotations

from pathlib import Path

from openpyxl import load_workbook

from ingestion.config import INVENTORY_COLUMNS
from ingestion.metadata import build_inventory_rows, build_m1_bundles, write_policy_inventory_xlsx
from ingestion.schemas import (
    ExtractedDocument,
    ExtractedPage,
    ExtractedSegment,
    IngestionRecord,
    M1PolicyDocumentBundle,
    PayerType,
    PolicySourceEntry,
)
from ingestion.validator import validate_pipeline_run


def _fixture():
    src = PolicySourceEntry(
        policy_id="uhc-bariatric-v1",
        policy_group_code="UHC-BAR-001",
        payer_code="UHC",
        payer_name="UnitedHealthcare",
        payer_type=PayerType.COMMERCIAL,
        policy_title="Bariatric Surgery",
        policy_type="medical_coverage_policy",
        service_category="Bariatric Surgery",
        policy_number="2026T0001",
        procedure_codes=["CPT-43644", "CPT-43775"],
        publication_date="2026-05-01",
        effective_date="2026-07-01",
        version="v1.0",
        version_number=1,
        source_url="https://example.org/bariatric-surgery.pdf",
    )
    ing = IngestionRecord(
        policy_id=src.policy_id,
        source_url=src.source_url,
        retrieval_date="2026-12-24",
        http_status=200,
        content_type="application/pdf",
        original_filename="bariatric-surgery.pdf",
        local_filename="uhc-bariatric-v1__bariatric-surgery.pdf",
        file_size_bytes=12345,
        sha256_hash="f" * 64,
        download_status="success",
    )
    seg = ExtractedSegment(
        segment_id="uhc-bariatric-v1:p1:s1",
        document_id=src.policy_id,
        page_number=1,
        section_heading="Coverage Rationale",
        source_document_ref="bariatric-surgery.pdf",
        text="Sample extracted passage.",
        char_count=25,
        extraction_method="pymupdf",
    )
    ext = ExtractedDocument(
        document_id=src.policy_id,
        policy_id=src.policy_id,
        policy_group_code=src.policy_group_code,
        payer_name=src.payer_name,
        policy_title=src.policy_title,
        policy_number=src.policy_number,
        version=src.version,
        source_url=src.source_url,
        local_filename=ing.local_filename,
        sha256_hash=ing.sha256_hash,
        retrieval_date=ing.retrieval_date,
        publication_date=src.publication_date,
        effective_date=src.effective_date,
        page_count=1,
        total_chars=25,
        total_segments=1,
        extraction_status="success",
        pages=[
            ExtractedPage(
                page_number=1,
                raw_text="Sample extracted passage.",
                char_count=25,
                extraction_method="pymupdf",
                headings=["Coverage Rationale"],
                segments=[seg],
            )
        ],
    )
    return src, ing, ext


def test_inventory_xlsx_columns_and_tabs(tmp_path: Path) -> None:
    src, ing, ext = _fixture()
    report = validate_pipeline_run([src], {src.policy_id: ing}, {src.policy_id: ext}, tesseract_available=False)
    rows = build_inventory_rows([src], {src.policy_id: ing}, {src.policy_id: ext})
    xlsx = write_policy_inventory_xlsx(
        tmp_path / "policy_inventory.xlsx",
        rows,
        [src],
        {src.policy_id: ing},
        {src.policy_id: ext},
        report,
    )
    wb = load_workbook(str(xlsx))
    assert wb.sheetnames == [
        "Policy_Inventory",
        "Provenance_And_Technical",
        "Validation_Issues",
        "Summary_And_Limitations",
    ]
    ws = wb["Policy_Inventory"]
    headers = [c.value for c in ws[1]]
    assert headers == INVENTORY_COLUMNS
    assert ws.max_row == 2


def test_m1_bundle_matches_contract() -> None:
    src, ing, ext = _fixture()
    bundles, skipped = build_m1_bundles([src], {src.policy_id: ing}, {src.policy_id: ext})
    assert skipped == []
    assert len(bundles) == 1
    bundle = M1PolicyDocumentBundle.model_validate(bundles[0].model_dump())
    assert bundle.is_mock is False
    assert bundle.policy_code == "UHC-BAR-001"
    assert len(bundle.versions) == 1
    assert len(bundle.versions[0].document_hash) == 64
    assert bundle.versions[0].passages[0].page_number == 1
