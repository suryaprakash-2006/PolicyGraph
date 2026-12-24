"""Pydantic schemas for source registry, extraction outputs, validation, and M1->M3 contract."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class PayerType(StrEnum):
    COMMERCIAL = "commercial"
    MEDICARE = "medicare"


class ChangeType(StrEnum):
    INITIAL = "initial"
    WORDING_ONLY = "wording_only"
    REQUIREMENT_CHANGE = "requirement_change"
    MIXED = "mixed"


class PolicySourceEntry(BaseModel):
    """Entry describing a single publicly accessible policy document (or version)."""

    model_config = ConfigDict(extra="forbid")

    policy_id: str = Field(description="Stable unique ID for this policy document/version")
    policy_group_code: str = Field(
        description="Shared policy code grouping multiple versions of the same policy (maps to M1 policy_code)"
    )
    payer_code: str
    payer_name: str
    payer_type: PayerType
    policy_title: str
    policy_type: str = Field(
        description="e.g., medical_coverage_policy | reimbursement_policy | cms_ncd | cms_lcd | cms_billing_article"
    )
    service_category: str
    policy_number: str
    procedure_codes: list[str] = Field(default_factory=list)
    product_line: str = "Commercial"
    jurisdiction: str = "US National"
    population: str = "See source document"
    line_of_business: str = "Commercial"
    website_url: str | None = None
    applicability_context: dict[str, Any] = Field(default_factory=dict)
    publication_date: str | None = Field(
        default=None, description="ISO YYYY-MM-DD if known; null if not published on source"
    )
    effective_date: str | None = Field(
        default=None, description="ISO YYYY-MM-DD if known; null if not stated"
    )
    version: str = "current"
    version_number: int = Field(default=1, ge=1)
    is_current: bool = True
    change_type: ChangeType = ChangeType.INITIAL
    change_summary: str = "Initial ingested snapshot."
    text_diff_summary: str | None = None
    source_url: str
    expected_format: Literal["pdf", "html", "json", "auto"] = "auto"
    notes: str | None = None


class SourceRegistry(BaseModel):
    """Collection of curated public policy source entries."""

    registry_version: str = "1.0"
    description: str = "Publicly accessible healthcare payer and CMS policy sources."
    sources: list[PolicySourceEntry]


class IngestionRecord(BaseModel):
    """Result of fetching and snapshotting a single policy document."""

    policy_id: str
    source_url: str
    final_url: str | None = None
    retrieval_date: str
    http_status: int | None = None
    content_type: str | None = None
    original_filename: str | None = None
    local_path: str | None = None
    local_filename: str | None = None
    file_size_bytes: int = 0
    sha256_hash: str | None = None
    is_duplicate: bool = False
    duplicate_of: str | None = None
    robots_allowed: bool | None = None
    download_status: Literal["success", "skipped_existing", "failed", "blocked_robots"]
    error_message: str | None = None


class ExtractedTable(BaseModel):
    """Structured table extracted from a specific page of a policy document."""

    table_index: int
    page_number: int = Field(ge=1)
    section_heading: str | None = None
    headers: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    row_count: int = 0
    col_count: int = 0


class ExtractedSegment(BaseModel):
    """Atomic extracted text segment retaining full provenance for Member 2."""

    segment_id: str
    document_id: str
    page_number: int = Field(ge=1)
    section_heading: str | None = None
    source_document_ref: str
    text: str
    char_count: int
    extraction_method: Literal["pymupdf", "ocr_tesseract", "html_bs4", "cms_ncd_json"]


class ExtractedPage(BaseModel):
    """Extraction results for a single original page."""

    page_number: int = Field(ge=1)
    raw_text: str
    char_count: int
    extraction_method: Literal["pymupdf", "ocr_tesseract", "html_bs4", "cms_ncd_json", "empty"]
    ocr_used: bool = False
    ocr_status: Literal["not_needed", "success", "tesseract_unavailable", "failed"] = "not_needed"
    headings: list[str] = Field(default_factory=list)
    tables: list[ExtractedTable] = Field(default_factory=list)
    segments: list[ExtractedSegment] = Field(default_factory=list)
    quality_warnings: list[str] = Field(default_factory=list)


class ExtractedDocument(BaseModel):
    """Complete extracted representation of one policy document."""

    document_id: str
    policy_id: str
    policy_group_code: str
    payer_name: str
    policy_title: str
    policy_number: str
    version: str
    source_url: str
    local_filename: str | None = None
    content_type: str | None = None
    sha256_hash: str | None = None
    retrieval_date: str
    publication_date: str | None = None
    effective_date: str | None = None
    detected_publication_date: str | None = None
    detected_effective_date: str | None = None
    page_count: int = 0
    total_chars: int = 0
    total_tables: int = 0
    total_segments: int = 0
    ocr_pages: int = 0
    empty_pages: int = 0
    extraction_status: Literal["success", "partial", "empty", "failed", "corrupted"]
    quality_warnings: list[str] = Field(default_factory=list)
    error_message: str | None = None
    proprietary_markers_detected: list[str] = Field(default_factory=list)
    pages: list[ExtractedPage] = Field(default_factory=list)


class PolicyInventoryRow(BaseModel):
    """Canonical 14-column inventory record for policy_inventory.xlsx."""

    policy_id: str
    payer_name: str
    policy_title: str
    policy_type: str
    service_category: str
    policy_number: str
    publication_date: str | None = None
    effective_date: str | None = None
    version: str
    source_url: str
    local_filename: str | None = None
    page_count: int = 0
    retrieval_date: str
    extraction_status: str


class ValidationIssue(BaseModel):
    """Single validation finding produced by data quality checks."""

    severity: Literal["error", "warning", "info"]
    check_name: str
    policy_id: str
    field: str | None = None
    message: str


class ValidationReport(BaseModel):
    """Aggregated validation results across an ingestion run."""

    run_timestamp: str
    total_sources: int
    downloads_succeeded: int
    downloads_failed: int
    duplicates_detected: int
    extraction_counts: dict[str, int]
    tesseract_available: bool
    issues: list[ValidationIssue] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


# ---------- Member 3 Integration Contract (exact field alignment) ----------
# Matches backend/app/schemas/integrations.py on origin/feature/backend-dashboard


class M1PayerMetadata(BaseModel):
    code: str
    name: str
    payer_type: PayerType
    jurisdiction: str
    line_of_business: str
    website_url: str | None = None


class M1ExtractedPagePassage(BaseModel):
    source_document_id: str
    page_number: int | None = None
    section_heading: str | None = None
    extracted_text: str


class M1PolicyVersionPayload(BaseModel):
    version_label: str
    version_number: int = Field(ge=1)
    is_current: bool = False
    effective_date: date
    publication_date: date | None = None
    retrieval_date: date
    source_url: str
    source_document_id: str
    document_hash: str = Field(min_length=64, max_length=64, description="SHA-256 hex digest")
    change_type: ChangeType
    change_summary: str
    text_diff_summary: str | None = None
    passages: list[M1ExtractedPagePassage] = Field(default_factory=list)


class M1PolicyDocumentBundle(BaseModel):
    """Canonical payload emitted by Member 1's ingestion pipeline."""

    payer: M1PayerMetadata
    policy_code: str
    title: str
    service_category: str
    procedure_codes: list[str]
    product_line: str
    jurisdiction: str
    population: str
    applicability_context: dict[str, Any] = Field(default_factory=dict)
    versions: list[M1PolicyVersionPayload]
    is_mock: bool = False
