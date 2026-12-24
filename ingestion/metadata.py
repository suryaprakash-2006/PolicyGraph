"""Policy inventory Excel generation and M1->M3 contract JSON export."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ingestion.config import INVENTORY_COLUMNS
from ingestion.schemas import (
    ExtractedDocument,
    IngestionRecord,
    M1ExtractedPagePassage,
    M1PayerMetadata,
    M1PolicyDocumentBundle,
    M1PolicyVersionPayload,
    PolicyInventoryRow,
    PolicySourceEntry,
    ValidationReport,
)


def build_inventory_rows(
    sources: list[PolicySourceEntry],
    ingestions: dict[str, IngestionRecord],
    extractions: dict[str, ExtractedDocument],
) -> list[PolicyInventoryRow]:
    rows: list[PolicyInventoryRow] = []
    for src in sources:
        ing = ingestions.get(src.policy_id)
        ext = extractions.get(src.policy_id)
        pub_date = src.publication_date or (ext.detected_publication_date if ext else None)
        eff_date = src.effective_date or (ext.detected_effective_date if ext else None)
        rows.append(
            PolicyInventoryRow(
                policy_id=src.policy_id,
                payer_name=src.payer_name,
                policy_title=src.policy_title,
                policy_type=src.policy_type,
                service_category=src.service_category,
                policy_number=src.policy_number,
                publication_date=pub_date,
                effective_date=eff_date,
                version=src.version,
                source_url=src.source_url,
                local_filename=ing.local_filename if ing else None,
                page_count=ext.page_count if ext else 0,
                retrieval_date=ing.retrieval_date if ing else date.today().isoformat(),
                extraction_status=ext.extraction_status if ext else "failed",
            )
        )
    return rows


def _style_header_row(ws, header_fill: PatternFill, header_font: Font) -> None:
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions


def _auto_size_columns(ws, max_width: int = 55) -> None:
    for col_idx, col_cells in enumerate(ws.columns, start=1):
        max_len = 10
        for cell in col_cells:
            val = "" if cell.value is None else str(cell.value)
            max_len = max(max_len, min(len(val), max_width))
        ws.column_dimensions[get_column_letter(col_idx)].width = max_len + 3


def write_policy_inventory_xlsx(
    output_path: Path,
    inventory_rows: list[PolicyInventoryRow],
    sources: list[PolicySourceEntry],
    ingestions: dict[str, IngestionRecord],
    extractions: dict[str, ExtractedDocument],
    validation_report: ValidationReport,
) -> Path:
    """Write formatted policy_inventory.xlsx with 4 structured tabs."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)

    # Sheet 1: Policy_Inventory (exact 14 required fields)
    ws_inv = wb.active
    ws_inv.title = "Policy_Inventory"
    ws_inv.append(INVENTORY_COLUMNS)
    for row in inventory_rows:
        data = row.model_dump()
        ws_inv.append([data[col] if data[col] is not None else "" for col in INVENTORY_COLUMNS])
    _style_header_row(ws_inv, header_fill, header_font)
    _auto_size_columns(ws_inv)

    # Sheet 2: Provenance_And_Technical
    ws_prov = wb.create_sheet("Provenance_And_Technical")
    prov_headers = [
        "policy_id",
        "policy_group_code",
        "sha256_hash",
        "file_size_bytes",
        "content_type",
        "http_status",
        "download_status",
        "is_duplicate",
        "duplicate_of",
        "total_chars",
        "total_tables",
        "total_segments",
        "ocr_pages",
        "empty_pages",
        "proprietary_markers",
        "error_or_warnings",
    ]
    ws_prov.append(prov_headers)
    for src in sources:
        ing = ingestions.get(src.policy_id)
        ext = extractions.get(src.policy_id)
        notes = []
        if ext and ext.error_message:
            notes.append(ext.error_message)
        elif ing and ing.error_message:
            notes.append(ing.error_message)
        if ext and ext.quality_warnings:
            notes.extend(ext.quality_warnings)
        ws_prov.append(
            [
                src.policy_id,
                src.policy_group_code,
                ing.sha256_hash if ing else "",
                ing.file_size_bytes if ing else 0,
                ing.content_type if ing else "",
                ing.http_status if ing and ing.http_status is not None else "",
                ing.download_status if ing else "failed",
                bool(ing.is_duplicate) if ing else False,
                ing.duplicate_of if ing and ing.duplicate_of else "",
                ext.total_chars if ext else 0,
                ext.total_tables if ext else 0,
                ext.total_segments if ext else 0,
                ext.ocr_pages if ext else 0,
                ext.empty_pages if ext else 0,
                ", ".join(ext.proprietary_markers_detected) if ext else "",
                " | ".join(notes),
            ]
        )
    _style_header_row(ws_prov, header_fill, header_font)
    _auto_size_columns(ws_prov, max_width=65)

    # Sheet 3: Validation_Issues
    ws_val = wb.create_sheet("Validation_Issues")
    ws_val.append(["severity", "check_name", "policy_id", "field", "message"])
    for issue in validation_report.issues:
        ws_val.append([issue.severity, issue.check_name, issue.policy_id, issue.field or "", issue.message])
    _style_header_row(ws_val, header_fill, header_font)
    _auto_size_columns(ws_val, max_width=70)

    # Sheet 4: Summary_And_Limitations
    ws_sum = wb.create_sheet("Summary_And_Limitations")
    ws_sum.append(["Metric / Section", "Value"])
    payer_counts = Counter(r.payer_name for r in inventory_rows)
    cat_counts = Counter(r.service_category for r in inventory_rows)
    summary_items = [
        ("Run Timestamp", validation_report.run_timestamp),
        ("Total Sources", validation_report.total_sources),
        ("Downloads Succeeded", validation_report.downloads_succeeded),
        ("Downloads Failed", validation_report.downloads_failed),
        ("Duplicates Detected", validation_report.duplicates_detected),
        ("Tesseract OCR Available", validation_report.tesseract_available),
        ("Extraction Status Counts", json.dumps(validation_report.extraction_counts)),
        ("Sources by Payer", json.dumps(dict(payer_counts))),
        ("Sources by Service Category", json.dumps(dict(cat_counts))),
    ]
    for k, v in summary_items:
        ws_sum.append([k, v])
    ws_sum.append(["", ""])
    ws_sum.append(["Limitations & Responsible Use", "Notes"])
    for lim in validation_report.limitations:
        ws_sum.append(["Limitation", lim])
    _style_header_row(ws_sum, header_fill, header_font)
    _auto_size_columns(ws_sum, max_width=90)

    wb.save(str(output_path))
    return output_path


def build_m1_bundles(
    sources: list[PolicySourceEntry],
    ingestions: dict[str, IngestionRecord],
    extractions: dict[str, ExtractedDocument],
) -> tuple[list[M1PolicyDocumentBundle], list[str]]:
    """Convert successfully extracted policies into Member 3's M1PolicyDocumentBundle schema.

    Returns (bundles, skipped_policy_ids) for documents lacking required SHA-256 or effective_date.
    """
    grouped: dict[str, list[PolicySourceEntry]] = defaultdict(list)
    for src in sources:
        grouped[src.policy_group_code].append(src)

    bundles: list[M1PolicyDocumentBundle] = []
    skipped: list[str] = []

    for policy_code, group_sources in grouped.items():
        group_sources_sorted = sorted(group_sources, key=lambda s: s.version_number)
        versions: list[M1PolicyVersionPayload] = []

        for src in group_sources_sorted:
            ing = ingestions.get(src.policy_id)
            ext = extractions.get(src.policy_id)
            if not ing or not ing.sha256_hash or len(ing.sha256_hash) != 64:
                skipped.append(src.policy_id)
                continue
            if not ext or ext.extraction_status in ("failed", "corrupted", "empty"):
                skipped.append(src.policy_id)
                continue

            eff_str = src.effective_date or ext.detected_effective_date
            pub_str = src.publication_date or ext.detected_publication_date
            if not eff_str:
                # Never fabricate an effective date required by M3's strict schema
                skipped.append(src.policy_id)
                continue

            eff_date = date.fromisoformat(eff_str)
            pub_date = date.fromisoformat(pub_str) if pub_str else None
            ret_date = date.fromisoformat(ing.retrieval_date)

            passages = [
                M1ExtractedPagePassage(
                    source_document_id=ext.document_id,
                    page_number=seg.page_number,
                    section_heading=seg.section_heading,
                    extracted_text=seg.text,
                )
                for page in ext.pages
                for seg in page.segments
            ]

            versions.append(
                M1PolicyVersionPayload(
                    version_label=src.version,
                    version_number=src.version_number,
                    is_current=src.is_current,
                    effective_date=eff_date,
                    publication_date=pub_date,
                    retrieval_date=ret_date,
                    source_url=src.source_url,
                    source_document_id=ext.document_id,
                    document_hash=ing.sha256_hash,
                    change_type=src.change_type,
                    change_summary=src.change_summary,
                    text_diff_summary=src.text_diff_summary,
                    passages=passages,
                )
            )

        if not versions:
            continue

        lead = group_sources_sorted[-1]
        bundles.append(
            M1PolicyDocumentBundle(
                payer=M1PayerMetadata(
                    code=lead.payer_code,
                    name=lead.payer_name,
                    payer_type=lead.payer_type,
                    jurisdiction=lead.jurisdiction,
                    line_of_business=lead.line_of_business,
                    website_url=lead.website_url,
                ),
                policy_code=policy_code,
                title=lead.policy_title,
                service_category=lead.service_category,
                procedure_codes=lead.procedure_codes,
                product_line=lead.product_line,
                jurisdiction=lead.jurisdiction,
                population=lead.population,
                applicability_context=lead.applicability_context,
                versions=versions,
                is_mock=False,
            )
        )

    return bundles, skipped


def write_json(path: Path, payload: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str, ensure_ascii=False), encoding="utf-8")
    return path
