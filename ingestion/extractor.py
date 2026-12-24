"""PDF, table, HTML extraction with page-number preservation, section detection, and OCR fallback."""

from __future__ import annotations

import logging
import re
import shutil
from datetime import datetime
from pathlib import Path

from ingestion.config import MIN_HTML_BODY_CHARS, MIN_TEXT_CHARS_PER_PAGE, OCR_RENDER_DPI
from ingestion.schemas import (
    ExtractedDocument,
    ExtractedPage,
    ExtractedSegment,
    ExtractedTable,
    IngestionRecord,
    PolicySourceEntry,
)

logger = logging.getLogger(__name__)

# Known section headings commonly found in US healthcare payer & CMS policies
_KNOWN_HEADINGS = (
    "table of contents",
    "coverage rationale",
    "medical necessity",
    "policy",
    "policy statement",
    "policy overview",
    "indications and limitations",
    "indications",
    "limitations",
    "exclusions",
    "not medically necessary",
    "unproven",
    "experimental",
    "documentation requirements",
    "applicable codes",
    "coding information",
    "coding",
    "reimbursement guidelines",
    "billing guidelines",
    "definitions",
    "clinical evidence",
    "background",
    "overview",
    "description",
    "references",
    "policy history",
    "revision history",
    "appendix",
    "summary of changes",
    "benefit considerations",
    "general information",
    "instructions for use",
    "centers for medicare",
)

_NUMBERED_HEADING_RE = re.compile(r"^\d{1,2}(?:\.\d{1,2}){0,2}\s+[A-Z][^\n]{2,80}$")
_ROMAN_HEADING_RE = re.compile(r"^(?:[IVX]{1,4})\.\s+[A-Z][^\n]{2,80}$")
_EFFECTIVE_DATE_RE = re.compile(
    r"(?:Effective\s+Date|Date\s+Effective|Effective)[\s.:\-]{1,40}"
    r"((?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
    r"\s+\d{1,2},?\s+\d{4}|\d{1,2}/\d{1,2}/\d{4})",
    re.I,
)
_PUB_DATE_RE = re.compile(
    r"(?:Publication\s+Date|Published|Original\s+Effective\s+Date|Last\s+Review(?:ed)?|Revision\s+Date)[\s.:\-]{1,40}"
    r"((?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
    r"\s+\d{1,2},?\s+\d{4}|\d{1,2}/\d{1,2}/\d{4})",
    re.I,
)
_POLICY_NUMBER_RE = re.compile(
    r"(?:Policy\s+Number|Policy\s+No\.?|Policy\s+#)[\s.:#\-]{1,12}([A-Z0-9][A-Z0-9.\-/]{3,30})",
    re.I,
)
_PROPRIETARY_MARKERS = {
    "interqual": re.compile(r"\bInterQual\b", re.I),
    "mcg": re.compile(r"\bMCG\b|\bMilliman Care Guidelines\b", re.I),
    "cpt_copyright": re.compile(r"CPT\s*(?:©|\(R\)|®).*?American Medical Association", re.I | re.S),
}
_BOT_CHALLENGE_RE = re.compile(
    r"verify you are human|captcha|access denied|request blocked|enable javascript and cookies",
    re.I,
)


def is_tesseract_available() -> bool:
    """Check whether both pytesseract and the tesseract OCR executable are available."""
    if shutil.which("tesseract") is None:
        return False
    try:
        import pytesseract

        _ = pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def _parse_date_to_iso(raw: str) -> str | None:
    cleaned = re.sub(r"\s+", " ", raw.strip()).replace(",", "")
    for fmt in ("%B %d %Y", "%b %d %Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(cleaned, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def detect_policy_dates(text: str) -> tuple[str | None, str | None]:
    """Best-effort extraction of (publication_date, effective_date) from policy header text."""
    sample = text[:6000]
    pub_iso: str | None = None
    eff_iso: str | None = None

    eff_match = _EFFECTIVE_DATE_RE.search(sample)
    if eff_match:
        eff_iso = _parse_date_to_iso(eff_match.group(1))

    pub_match = _PUB_DATE_RE.search(sample)
    if pub_match:
        pub_iso = _parse_date_to_iso(pub_match.group(1))

    return pub_iso, eff_iso


def detect_policy_number(text: str) -> str | None:
    """Best-effort extraction of the published policy number from header text."""
    match = _POLICY_NUMBER_RE.search(text[:4000])
    if not match:
        return None
    candidate = match.group(1).strip().rstrip(".,;:")
    return candidate if len(candidate) >= 4 else None


def detect_proprietary_markers(text: str) -> list[str]:
    """Detect references to proprietary criteria or copyrighted terminology."""
    found: list[str] = []
    for label, pattern in _PROPRIETARY_MARKERS.items():
        if pattern.search(text):
            found.append(label)
    return found


def is_probable_heading(line: str) -> bool:
    stripped = line.strip()
    if len(stripped) < 3 or len(stripped) > 100:
        return False
    if stripped.endswith(".") and len(stripped.split()) > 6:
        return False
    lower = stripped.lower().rstrip(":")
    if any(lower == h or lower.startswith(f"{h}:") for h in _KNOWN_HEADINGS):
        return True
    if _NUMBERED_HEADING_RE.match(stripped) or _ROMAN_HEADING_RE.match(stripped):
        return True
    # Short ALL-CAPS line with letters
    letters = [c for c in stripped if c.isalpha()]
    if len(letters) >= 4 and len(stripped.split()) <= 8 and stripped == stripped.upper():
        return True
    return False


def segment_page_text(
    text: str,
    document_id: str,
    page_number: int,
    source_document_ref: str,
    extraction_method: str,
    starting_section: str | None = None,
) -> tuple[list[ExtractedSegment], list[str], str | None]:
    """Split a single page's text into section-aware segments retaining document_id and page_number."""
    lines = text.splitlines()
    headings: list[str] = []
    segments: list[ExtractedSegment] = []
    current_section = starting_section
    buffer: list[str] = []
    seg_idx = 0

    def flush() -> None:
        nonlocal seg_idx, buffer
        body = "\n".join(buffer).strip()
        buffer = []
        if not body:
            return
        seg_idx += 1
        segments.append(
            ExtractedSegment(
                segment_id=f"{document_id}:p{page_number}:s{seg_idx}",
                document_id=document_id,
                page_number=page_number,
                section_heading=current_section,
                source_document_ref=source_document_ref,
                text=body,
                char_count=len(body),
                extraction_method=extraction_method,  # type: ignore[arg-type]
            )
        )

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            # Blank line marks paragraph boundary only if buffer is already substantial
            if sum(len(x) for x in buffer) >= 400:
                flush()
            else:
                buffer.append("")
            continue

        if is_probable_heading(line):
            flush()
            heading_clean = line.rstrip(":")
            headings.append(heading_clean)
            current_section = heading_clean
            continue

        buffer.append(line)

    flush()
    return segments, headings, current_section


def _ocr_pdf_page(fitz_page) -> tuple[str, str]:
    """Attempt OCR on a PyMuPDF page. Returns (text, status)."""
    if not is_tesseract_available():
        return "", "tesseract_unavailable"
    try:
        import io

        import pytesseract
        from PIL import Image

        pix = fitz_page.get_pixmap(dpi=OCR_RENDER_DPI)
        img = Image.open(io.BytesIO(pix.tobytes("png")))
        text = pytesseract.image_to_string(img) or ""
        return text.strip(), "success"
    except Exception as exc:
        logger.warning("OCR failed: %s", exc)
        return "", "failed"


def _extract_pdf_tables(pdf_path: Path) -> dict[int, list[ExtractedTable]]:
    """Extract tables page-by-page using pdfplumber, keyed by 1-indexed page number."""
    tables_by_page: dict[int, list[ExtractedTable]] = {}
    try:
        import pdfplumber

        with pdfplumber.open(str(pdf_path)) as pdf:
            for page_idx, page in enumerate(pdf.pages, start=1):
                try:
                    raw_tables = page.extract_tables() or []
                except Exception as exc:
                    logger.warning("Table extraction failed on %s page %d: %s", pdf_path.name, page_idx, exc)
                    continue
                parsed_tables: list[ExtractedTable] = []
                for t_idx, tbl in enumerate(raw_tables, start=1):
                    if not tbl:
                        continue
                    norm_rows = [
                        [(cell.replace("\n", " ").strip() if isinstance(cell, str) else "") for cell in row]
                        for row in tbl
                        if row and any((c or "").strip() if isinstance(c, str) else False for c in row)
                    ]
                    if not norm_rows:
                        continue
                    # Skip 1-row decorative banner/header frames (e.g., ['', 'Payer Title', ''])
                    # that pdfplumber detects as tables around PDF page titles.
                    if len(norm_rows) == 1:
                        non_empty = [c for c in norm_rows[0] if c]
                        if len(non_empty) <= 1 or len(norm_rows[0]) < 2:
                            continue
                    headers = norm_rows[0]
                    body_rows = norm_rows[1:] if len(norm_rows) > 1 else []
                    parsed_tables.append(
                        ExtractedTable(
                            table_index=t_idx,
                            page_number=page_idx,
                            headers=headers,
                            rows=body_rows,
                            row_count=len(body_rows),
                            col_count=max(len(r) for r in norm_rows),
                        )
                    )
                if parsed_tables:
                    tables_by_page[page_idx] = parsed_tables
    except Exception as exc:
        logger.warning("pdfplumber could not extract tables from %s: %s", pdf_path.name, exc)
    return tables_by_page


def extract_pdf(
    pdf_path: Path,
    source: PolicySourceEntry,
    ingestion: IngestionRecord,
) -> ExtractedDocument:
    """Extract page-by-page text, tables, sections, and metadata from a PDF file."""
    import pymupdf as fitz

    doc_id = source.policy_id
    source_ref = ingestion.original_filename or pdf_path.name
    base_kwargs = dict(
        document_id=doc_id,
        policy_id=source.policy_id,
        policy_group_code=source.policy_group_code,
        payer_name=source.payer_name,
        policy_title=source.policy_title,
        policy_number=source.policy_number,
        version=source.version,
        source_url=source.source_url,
        local_filename=ingestion.local_filename or pdf_path.name,
        content_type=ingestion.content_type or "application/pdf",
        sha256_hash=ingestion.sha256_hash,
        retrieval_date=ingestion.retrieval_date,
        publication_date=source.publication_date,
        effective_date=source.effective_date,
    )

    if not pdf_path.exists() or pdf_path.stat().st_size == 0:
        return ExtractedDocument(
            **base_kwargs,
            extraction_status="empty",
            error_message="PDF file is missing or zero bytes.",
        )

    # Quick magic-byte check to catch HTML error pages saved with .pdf extension
    head = pdf_path.read_bytes()[:16]
    if b"%PDF" not in head:
        return ExtractedDocument(
            **base_kwargs,
            extraction_status="corrupted",
            error_message=f"File does not begin with PDF header (first bytes: {head!r}).",
        )

    try:
        fitz_doc = fitz.open(str(pdf_path))
    except Exception as exc:
        return ExtractedDocument(
            **base_kwargs,
            extraction_status="corrupted",
            error_message=f"PyMuPDF failed to open PDF: {exc}",
        )

    try:
        if fitz_doc.is_encrypted:
            return ExtractedDocument(
                **base_kwargs,
                page_count=len(fitz_doc),
                extraction_status="failed",
                error_message="PDF is encrypted/password-protected.",
            )

        page_count = len(fitz_doc)
        if page_count == 0:
            return ExtractedDocument(
                **base_kwargs,
                page_count=0,
                extraction_status="empty",
                error_message="PDF contains 0 pages.",
            )

        tables_by_page = _extract_pdf_tables(pdf_path)

        pages: list[ExtractedPage] = []
        warnings: list[str] = []
        current_section: str | None = None
        ocr_pages = 0
        empty_pages = 0
        total_chars = 0
        total_tables = 0
        total_segments = 0
        all_header_text: list[str] = []
        proprietary_found: set[str] = set()

        for page_num in range(1, page_count + 1):
            fitz_page = fitz_doc[page_num - 1]
            text = (fitz_page.get_text("text") or "").strip()
            method = "pymupdf"
            ocr_used = False
            ocr_status = "not_needed"
            page_warnings: list[str] = []

            if len(text) < MIN_TEXT_CHARS_PER_PAGE:
                ocr_text, ocr_status = _ocr_pdf_page(fitz_page)
                if ocr_status == "success" and len(ocr_text) > len(text):
                    text = ocr_text
                    method = "ocr_tesseract"
                    ocr_used = True
                    ocr_pages += 1
                elif ocr_status == "tesseract_unavailable":
                    page_warnings.append(
                        f"Page {page_num} has minimal selectable text ({len(text)} chars); "
                        "OCR fallback unavailable (tesseract executable not installed)."
                    )
                elif ocr_status == "failed":
                    page_warnings.append(
                        f"Page {page_num} has minimal selectable text ({len(text)} chars); OCR failed."
                    )

            if not text:
                method = "empty"
                empty_pages += 1
                page_warnings.append(f"Page {page_num} produced no extracted text.")

            segments, headings, current_section = segment_page_text(
                text=text,
                document_id=doc_id,
                page_number=page_num,
                source_document_ref=source_ref,
                extraction_method=method if method != "empty" else "pymupdf",
                starting_section=current_section,
            )

            page_tables = tables_by_page.get(page_num, [])
            for tbl in page_tables:
                tbl.section_heading = headings[0] if headings else current_section

            total_chars += len(text)
            total_tables += len(page_tables)
            total_segments += len(segments)
            if page_num <= 2:
                all_header_text.append(text)
            proprietary_found.update(detect_proprietary_markers(text))
            warnings.extend(page_warnings)

            pages.append(
                ExtractedPage(
                    page_number=page_num,
                    raw_text=text,
                    char_count=len(text),
                    extraction_method=method,  # type: ignore[arg-type]
                    ocr_used=ocr_used,
                    ocr_status=ocr_status,  # type: ignore[arg-type]
                    headings=headings,
                    tables=page_tables,
                    segments=segments,
                    quality_warnings=page_warnings,
                )
            )

        header_blob = "\n".join(all_header_text)
        detected_pub, detected_eff = detect_policy_dates(header_blob)
        detected_pol_num = detect_policy_number(header_blob)
        if detected_pol_num:
            base_kwargs["policy_number"] = detected_pol_num
        if total_chars == 0:
            status = "empty"
        elif empty_pages > 0 or any("unavailable" in w or "OCR failed" in w for w in warnings):
            status = "partial"
        else:
            status = "success"

        return ExtractedDocument(
            **base_kwargs,
            detected_publication_date=detected_pub,
            detected_effective_date=detected_eff,
            page_count=page_count,
            total_chars=total_chars,
            total_tables=total_tables,
            total_segments=total_segments,
            ocr_pages=ocr_pages,
            empty_pages=empty_pages,
            extraction_status=status,  # type: ignore[arg-type]
            quality_warnings=warnings,
            proprietary_markers_detected=sorted(proprietary_found),
            pages=pages,
        )
    finally:
        fitz_doc.close()


def extract_html(
    html_path: Path,
    source: PolicySourceEntry,
    ingestion: IngestionRecord,
) -> ExtractedDocument:
    """Extract section-preserving text and tables from an HTML policy document."""
    from bs4 import BeautifulSoup

    doc_id = source.policy_id
    source_ref = ingestion.original_filename or html_path.name
    base_kwargs = dict(
        document_id=doc_id,
        policy_id=source.policy_id,
        policy_group_code=source.policy_group_code,
        payer_name=source.payer_name,
        policy_title=source.policy_title,
        policy_number=source.policy_number,
        version=source.version,
        source_url=source.source_url,
        local_filename=ingestion.local_filename or html_path.name,
        content_type=ingestion.content_type or "text/html",
        sha256_hash=ingestion.sha256_hash,
        retrieval_date=ingestion.retrieval_date,
        publication_date=source.publication_date,
        effective_date=source.effective_date,
    )

    if not html_path.exists() or html_path.stat().st_size == 0:
        return ExtractedDocument(
            **base_kwargs,
            extraction_status="empty",
            error_message="HTML file is missing or zero bytes.",
        )

    raw_html = html_path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(raw_html, "lxml")

    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg"]):
        tag.decompose()

    main_container = soup.find("main") or soup.find("article") or soup.body or soup
    full_text = re.sub(r"\n{3,}", "\n\n", main_container.get_text("\n", strip=True)).strip()

    warnings: list[str] = []
    if _BOT_CHALLENGE_RE.search(full_text[:2000]):
        warnings.append("HTML page appears to contain an access/bot-challenge message; no policy content extracted.")
        return ExtractedDocument(
            **base_kwargs,
            page_count=1,
            extraction_status="failed",
            quality_warnings=warnings,
            error_message="Blocked or JS-challenge HTML page returned.",
        )

    if len(full_text) < MIN_HTML_BODY_CHARS:
        warnings.append(
            f"HTML body text is very short ({len(full_text)} chars); "
            "source may require JavaScript rendering or returned a stub page."
        )

    # Extract tables
    tables: list[ExtractedTable] = []
    for t_idx, tbl in enumerate(main_container.find_all("table"), start=1):
        rows_data: list[list[str]] = []
        for tr in tbl.find_all("tr"):
            cells = [re.sub(r"\s+", " ", c.get_text(" ", strip=True)) for c in tr.find_all(["th", "td"])]
            if cells and any(cells):
                rows_data.append(cells)
        if not rows_data:
            continue
        tables.append(
            ExtractedTable(
                table_index=t_idx,
                page_number=1,
                headers=rows_data[0],
                rows=rows_data[1:] if len(rows_data) > 1 else [],
                row_count=max(len(rows_data) - 1, 0),
                col_count=max(len(r) for r in rows_data),
            )
        )

    # Build section-aware segments using HTML heading tags
    headings: list[str] = []
    segments: list[ExtractedSegment] = []
    current_section: str | None = None
    buffer: list[str] = []
    seg_idx = 0

    def flush() -> None:
        nonlocal seg_idx, buffer
        body = "\n".join(buffer).strip()
        buffer = []
        if not body:
            return
        seg_idx += 1
        segments.append(
            ExtractedSegment(
                segment_id=f"{doc_id}:p1:s{seg_idx}",
                document_id=doc_id,
                page_number=1,
                section_heading=current_section,
                source_document_ref=source_ref,
                text=body,
                char_count=len(body),
                extraction_method="html_bs4",
            )
        )

    for elem in main_container.find_all(["h1", "h2", "h3", "h4", "p", "li"]):
        txt = re.sub(r"\s+", " ", elem.get_text(" ", strip=True)).strip()
        if not txt:
            continue
        if elem.name in ("h1", "h2", "h3", "h4"):
            flush()
            headings.append(txt)
            current_section = txt
        else:
            buffer.append(txt)
    flush()

    detected_pub, detected_eff = detect_policy_dates(full_text)
    proprietary = detect_proprietary_markers(full_text)
    if not full_text:
        status = "empty"
    elif len(full_text) < MIN_HTML_BODY_CHARS:
        status = "partial"
    else:
        status = "success"

    page = ExtractedPage(
        page_number=1,
        raw_text=full_text,
        char_count=len(full_text),
        extraction_method="html_bs4" if full_text else "empty",
        headings=headings,
        tables=tables,
        segments=segments,
        quality_warnings=warnings,
    )

    return ExtractedDocument(
        **base_kwargs,
        detected_publication_date=detected_pub,
        detected_effective_date=detected_eff,
        page_count=1 if full_text else 0,
        total_chars=len(full_text),
        total_tables=len(tables),
        total_segments=len(segments),
        ocr_pages=0,
        empty_pages=0 if full_text else 1,
        extraction_status=status,  # type: ignore[arg-type]
        quality_warnings=warnings,
        proprietary_markers_detected=proprietary,
        pages=[page],
    )


def extract_cms_ncd_json(
    json_path: Path,
    source: PolicySourceEntry,
    ingestion: IngestionRecord,
) -> ExtractedDocument:
    """Extract structured sections, text, and dates from an official CMS NCD API JSON snapshot."""
    import html as html_lib
    import json

    from bs4 import BeautifulSoup

    doc_id = source.policy_id
    source_ref = ingestion.original_filename or json_path.name
    base_kwargs = dict(
        document_id=doc_id,
        policy_id=source.policy_id,
        policy_group_code=source.policy_group_code,
        payer_name=source.payer_name,
        policy_title=source.policy_title,
        policy_number=source.policy_number,
        version=source.version,
        source_url=source.source_url,
        local_filename=ingestion.local_filename or json_path.name,
        content_type=ingestion.content_type or "application/json",
        sha256_hash=ingestion.sha256_hash,
        retrieval_date=ingestion.retrieval_date,
        publication_date=source.publication_date,
        effective_date=source.effective_date,
    )

    if not json_path.exists() or json_path.stat().st_size == 0:
        return ExtractedDocument(
            **base_kwargs,
            extraction_status="empty",
            error_message="JSON file is missing or zero bytes.",
        )

    try:
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        records = payload.get("data", []) if isinstance(payload, dict) else []
        record = records[0] if records else {}
    except Exception as exc:
        return ExtractedDocument(
            **base_kwargs,
            extraction_status="corrupted",
            error_message=f"Failed to parse CMS NCD JSON: {exc}",
        )

    if not record:
        return ExtractedDocument(
            **base_kwargs,
            extraction_status="empty",
            error_message="CMS NCD JSON contained no data records.",
        )

    detected_eff = _parse_date_to_iso(str(record.get("effective_date") or ""))
    # CMS API provides implementation_date (not publication_date); leave publication_date None
    # so we do not conflate post-effective implementation dates with publication dates.
    detected_pub = None

    section_fields = [
        ("Benefit Category", record.get("benefit_category")),
        ("Item/Service Description", record.get("item_service_description")),
        ("Indications and Limitations of Coverage", record.get("indications_limitations")),
        ("Reasons for Denial", record.get("reasons_for_denial")),
        ("Cross Reference", record.get("cross_reference")),
        ("Revision History", record.get("revision_history")),
        ("Other Text", record.get("other_text")),
    ]

    headings: list[str] = []
    segments: list[ExtractedSegment] = []
    raw_chunks: list[str] = []
    proprietary_found: set[str] = set()
    seg_idx = 0

    for section_label, raw_val in section_fields:
        if not raw_val or not str(raw_val).strip():
            continue
        unescaped = html_lib.unescape(str(raw_val))
        soup = BeautifulSoup(unescaped, "lxml")
        cleaned = re.sub(r"\n{3,}", "\n\n", soup.get_text("\n", strip=True)).strip()
        if not cleaned:
            continue
        headings.append(section_label)
        raw_chunks.append(f"{section_label}\n{cleaned}")
        proprietary_found.update(detect_proprietary_markers(cleaned))
        seg_idx += 1
        segments.append(
            ExtractedSegment(
                segment_id=f"{doc_id}:p1:s{seg_idx}",
                document_id=doc_id,
                page_number=1,
                section_heading=section_label,
                source_document_ref=source_ref,
                text=cleaned,
                char_count=len(cleaned),
                extraction_method="cms_ncd_json",
            )
        )

    full_text = "\n\n".join(raw_chunks).strip()
    page = ExtractedPage(
        page_number=1,
        raw_text=full_text,
        char_count=len(full_text),
        extraction_method="cms_ncd_json" if full_text else "empty",
        headings=headings,
        segments=segments,
    )
    return ExtractedDocument(
        **base_kwargs,
        detected_publication_date=detected_pub,
        detected_effective_date=detected_eff,
        page_count=1 if full_text else 0,
        total_chars=len(full_text),
        total_tables=0,
        total_segments=len(segments),
        ocr_pages=0,
        empty_pages=0 if full_text else 1,
        extraction_status="success" if full_text else "empty",
        proprietary_markers_detected=sorted(proprietary_found),
        pages=[page],
    )


def extract_document(
    source: PolicySourceEntry,
    ingestion: IngestionRecord,
) -> ExtractedDocument:
    """Dispatch extraction by detected file type / content type."""
    if ingestion.download_status in ("failed", "blocked_robots") or not ingestion.local_path:
        return ExtractedDocument(
            document_id=source.policy_id,
            policy_id=source.policy_id,
            policy_group_code=source.policy_group_code,
            payer_name=source.payer_name,
            policy_title=source.policy_title,
            policy_number=source.policy_number,
            version=source.version,
            source_url=source.source_url,
            local_filename=ingestion.local_filename,
            content_type=ingestion.content_type,
            sha256_hash=ingestion.sha256_hash,
            retrieval_date=ingestion.retrieval_date,
            publication_date=source.publication_date,
            effective_date=source.effective_date,
            extraction_status="failed",
            error_message=ingestion.error_message or f"Download status: {ingestion.download_status}",
        )

    local_path = Path(ingestion.local_path)
    ctype = (ingestion.content_type or "").lower()
    suffix = local_path.suffix.lower()

    if "pdf" in ctype or suffix == ".pdf":
        return extract_pdf(local_path, source, ingestion)
    if "json" in ctype or suffix == ".json":
        return extract_cms_ncd_json(local_path, source, ingestion)
    if "html" in ctype or suffix in (".html", ".htm"):
        return extract_html(local_path, source, ingestion)

    # Fallback: sniff bytes
    head = local_path.read_bytes()[:16] if local_path.exists() else b""
    if b"%PDF" in head:
        return extract_pdf(local_path, source, ingestion)
    return extract_html(local_path, source, ingestion)
