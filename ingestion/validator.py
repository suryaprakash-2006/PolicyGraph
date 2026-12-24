"""Data quality and validation checks for ingested healthcare policy documents."""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timezone
from urllib.parse import urlparse

from ingestion.schemas import (
    ExtractedDocument,
    IngestionRecord,
    PolicySourceEntry,
    ValidationIssue,
    ValidationReport,
)


def _is_valid_iso_date(value: str | None) -> bool:
    if not value:
        return True
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _is_valid_url(url: str | None) -> bool:
    if not url:
        return False
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def validate_pipeline_run(
    sources: list[PolicySourceEntry],
    ingestions: dict[str, IngestionRecord],
    extractions: dict[str, ExtractedDocument],
    tesseract_available: bool,
) -> ValidationReport:
    """Run all Member 1 data quality checks and build a structured report."""
    issues: list[ValidationIssue] = []
    extraction_counts: Counter[str] = Counter()
    downloads_succeeded = 0
    downloads_failed = 0
    duplicates_detected = 0

    required_text_fields = (
        "payer_name",
        "policy_title",
        "policy_type",
        "service_category",
        "policy_number",
        "version",
    )

    for src in sources:
        pid = src.policy_id
        ing = ingestions.get(pid)
        ext = extractions.get(pid)

        # 1. Missing metadata checks
        for field in required_text_fields:
            val = getattr(src, field, None)
            if not val or not str(val).strip():
                issues.append(
                    ValidationIssue(
                        severity="error",
                        check_name="missing_metadata",
                        policy_id=pid,
                        field=field,
                        message=f"Required metadata field '{field}' is missing or blank.",
                    )
                )

        # 2. Missing / invalid source URL
        if not _is_valid_url(src.source_url):
            issues.append(
                ValidationIssue(
                    severity="error",
                    check_name="invalid_source_url",
                    policy_id=pid,
                    field="source_url",
                    message=f"Invalid or missing source_url: {src.source_url!r}",
                )
            )

        # 3. Date validity checks
        effective_candidate = src.effective_date or (ext.detected_effective_date if ext else None)
        pub_candidate = src.publication_date or (ext.detected_publication_date if ext else None)

        if not _is_valid_iso_date(pub_candidate):
            issues.append(
                ValidationIssue(
                    severity="error",
                    check_name="invalid_date",
                    policy_id=pid,
                    field="publication_date",
                    message=f"Invalid publication_date format (expected YYYY-MM-DD): {pub_candidate!r}",
                )
            )
        if not _is_valid_iso_date(effective_candidate):
            issues.append(
                ValidationIssue(
                    severity="error",
                    check_name="invalid_date",
                    policy_id=pid,
                    field="effective_date",
                    message=f"Invalid effective_date format (expected YYYY-MM-DD): {effective_candidate!r}",
                )
            )
        if (
            pub_candidate
            and effective_candidate
            and _is_valid_iso_date(pub_candidate)
            and _is_valid_iso_date(effective_candidate)
            and date.fromisoformat(effective_candidate) < date.fromisoformat(pub_candidate)
        ):
            issues.append(
                ValidationIssue(
                    severity="warning",
                    check_name="date_ordering",
                    policy_id=pid,
                    field="effective_date",
                    message=(
                        f"effective_date ({effective_candidate}) precedes "
                        f"publication_date ({pub_candidate}). Verify on source document."
                    ),
                )
            )
        if not effective_candidate:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    check_name="missing_metadata",
                    policy_id=pid,
                    field="effective_date",
                    message="effective_date not stated or auto-detected; excluded from strict M1->M3 bundle until verified.",
                )
            )

        # 4. Download / duplicate checks
        if ing is None or ing.download_status in ("failed", "blocked_robots"):
            downloads_failed += 1
            issues.append(
                ValidationIssue(
                    severity="error",
                    check_name="download_failed",
                    policy_id=pid,
                    field="source_url",
                    message=f"Download status={ing.download_status if ing else 'missing'}: "
                    f"{ing.error_message if ing else 'no record'}",
                )
            )
        else:
            downloads_succeeded += 1
            if not _is_valid_iso_date(ing.retrieval_date):
                issues.append(
                    ValidationIssue(
                        severity="error",
                        check_name="invalid_date",
                        policy_id=pid,
                        field="retrieval_date",
                        message=f"Invalid retrieval_date: {ing.retrieval_date!r}",
                    )
                )
            if ing.is_duplicate:
                duplicates_detected += 1
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        check_name="duplicate_document",
                        policy_id=pid,
                        field="sha256_hash",
                        message=f"Exact SHA-256 duplicate of policy_id='{ing.duplicate_of}' ({ing.sha256_hash}).",
                    )
                )

        # 5. Extraction status, corruption, empty, page reference checks
        if ext is None:
            extraction_counts["missing"] += 1
            issues.append(
                ValidationIssue(
                    severity="error",
                    check_name="extraction_failed",
                    policy_id=pid,
                    message="No extraction output produced.",
                )
            )
            continue

        extraction_counts[ext.extraction_status] += 1
        if ext.extraction_status == "corrupted":
            issues.append(
                ValidationIssue(
                    severity="error",
                    check_name="corrupted_document",
                    policy_id=pid,
                    message=ext.error_message or "Corrupted PDF or invalid file format.",
                )
            )
        elif ext.extraction_status == "empty":
            issues.append(
                ValidationIssue(
                    severity="error",
                    check_name="empty_document",
                    policy_id=pid,
                    message=ext.error_message or "Document produced zero extracted text.",
                )
            )
        elif ext.extraction_status == "failed":
            issues.append(
                ValidationIssue(
                    severity="error",
                    check_name="extraction_failed",
                    policy_id=pid,
                    message=ext.error_message or "Text extraction failed.",
                )
            )
        elif ext.extraction_status == "partial":
            issues.append(
                ValidationIssue(
                    severity="warning",
                    check_name="partial_extraction",
                    policy_id=pid,
                    message=f"Partial extraction ({ext.empty_pages} empty pages of {ext.page_count}).",
                )
            )

        # Check every segment has a valid document_id and positive page_number
        missing_refs = 0
        for page in ext.pages:
            for seg in page.segments:
                if not seg.document_id or seg.page_number < 1 or not seg.source_document_ref:
                    missing_refs += 1
        if missing_refs:
            issues.append(
                ValidationIssue(
                    severity="error",
                    check_name="missing_page_reference",
                    policy_id=pid,
                    message=f"{missing_refs} extracted segment(s) lack document_id, page_number, or source ref.",
                )
            )

        # Flag proprietary criteria markers for responsible-use awareness
        if ext.proprietary_markers_detected:
            issues.append(
                ValidationIssue(
                    severity="info",
                    check_name="proprietary_criteria_reference",
                    policy_id=pid,
                    message=(
                        "Source references third-party/proprietary standards: "
                        f"{', '.join(ext.proprietary_markers_detected)}. "
                        "Do not reproduce proprietary criteria text downstream."
                    ),
                )
            )

        for warn in ext.quality_warnings:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    check_name="extraction_warning",
                    policy_id=pid,
                    message=warn,
                )
            )

    limitations = [
        "Only publicly accessible, non-login-gated documents were collected.",
        "Some payer sites (e.g., Aetna JS-rendered CPBs, Cigna portals, CMS MCD ASPX pages) "
        "may block automated HTTP clients or require browser rendering; such cases are recorded "
        "honestly as failed/partial rather than bypassed or fabricated.",
        "CMS LCD and Billing Article detail API endpoints (/v1/data/lcd, /v1/data/article) require "
        "AMA/CPT/CDT license-agreement auth tokens (HTTP 401) and were NOT bypassed. Public CMS NCD "
        "detail endpoints (including historical versions) and the CMS MLN E&M PDF were ingested directly.",
        "Proprietary clinical guidelines (e.g., InterQual, MCG) and licensed CPT descriptions "
        "are never reproduced; code identifiers are referenced only where permitted.",
        "Extracted policy text is preserved per page/section with SHA-256 provenance and requires "
        "Member 2 verification and human review before downstream benchmarking.",
    ]
    if not tesseract_available:
        limitations.append(
            "Tesseract OCR executable is not installed in this environment; OCR fallback is "
            "implemented in code but skipped with explicit warnings on scanned/low-text pages."
        )

    return ValidationReport(
        run_timestamp=datetime.now(timezone.utc).isoformat(),
        total_sources=len(sources),
        downloads_succeeded=downloads_succeeded,
        downloads_failed=downloads_failed,
        duplicates_detected=duplicates_detected,
        extraction_counts=dict(extraction_counts),
        tesseract_available=tesseract_available,
        issues=issues,
        limitations=limitations,
    )
