# PolicyGraph Sentinel — Member 1: Data Collection & Policy Intelligence

This module implements the public policy collection, ingestion, PDF/table/HTML extraction, metadata inventory, data quality validation, and Member 2/Member 3 integration export pipeline for **PolicyGraph Sentinel** on branch `feature/data-ingestion`.

## Structure

```text
ingestion/
├── config.py              # Paths, politeness limits, thresholds, canonical inventory columns
├── schemas.py             # Pydantic models + Member 3 M1PolicyDocumentBundle contract
├── downloader.py          # robots.txt check, rate limiting, retries, SHA-256 deduplication
├── extractor.py           # PyMuPDF text, pdfplumber tables, BeautifulSoup HTML, Tesseract OCR fallback
├── metadata.py            # policy_inventory.xlsx builder & M1PolicyDocumentBundle JSON exporter
├── validator.py           # Data quality & provenance validation checks
├── pipeline.py            # End-to-end CLI orchestrator
├── requirements.txt       # Runtime dependencies
└── requirements-dev.txt   # Test dependencies

data/
├── source-registry/sources.json      # Curated public source URLs & applicability metadata
├── raw/                              # Downloaded PDFs & HTML snapshots (gitignored)
├── processed/
│   ├── documents/<policy_id>.json    # Per-page text, tables, headings, segments, warnings
│   └── m1_policy_bundles.json        # Strict M1PolicyDocumentBundle JSON for Member 2/3
└── metadata/
    ├── policy_inventory.xlsx         # 4-tab inventory workbook (14 required columns on tab 1)
    ├── validation_report.json        # Automated quality checks & documented limitations
    └── ingestion.log                 # Processing log
```

## Setup

```powershell
python -m pip install -r ingestion/requirements-dev.txt
```

Optional OCR fallback (for scanned/low-text PDFs): install Tesseract OCR (`tesseract` executable on `PATH`). When Tesseract is unavailable, OCR fallback is skipped cleanly and recorded as an explicit warning in both the per-document JSON and `validation_report.json`.

## Running the Pipeline

Download, extract, validate, and build outputs:

```powershell
python -m ingestion.pipeline --registry data/source-registry/sources.json
```

Re-run extraction, metadata, and validation offline using existing snapshots:

```powershell
python -m ingestion.pipeline --registry data/source-registry/sources.json --skip-download
```

Run tests:

```powershell
python -m pytest tests/ingestion -v
```

## Team Integration

- **Member 2 (AI & Policy Reasoning):** Consume `data/processed/documents/<policy_id>.json`. Every extracted segment retains `segment_id`, `document_id`, `page_number`, `section_heading`, `source_document_ref`, `text`, and `extraction_method`. Pages are never merged without preserving their original page numbers.
- **Member 3 (Backend & Dashboard):** Consume `data/processed/m1_policy_bundles.json`, which strictly matches `M1PolicyDocumentBundle` in `backend/app/schemas/integrations.py` (`is_mock: false`, 64-char SHA-256 `document_hash`, `passages[]` with `source_document_id`, `page_number`, `section_heading`, and `extracted_text`). PostgreSQL schema changes remain coordinated with Member 3.

## Responsible Use & Limitations

- Uses publicly accessible, non-login-gated documents only; checks `robots.txt` and enforces per-host rate limiting.
- Never fabricates missing metadata, effective dates, or policy text. Policies whose effective date cannot be verified are flagged in `Validation_Issues` and excluded from strict `M1PolicyDocumentBundle` exports.
- Does not reproduce proprietary clinical criteria (e.g., InterQual, MCG) or licensed CPT descriptions.
- Sources that block automated HTTP requests or require JS rendering (e.g., certain payer portals or CMS MCD ASPX views) are logged honestly as `failed` or `partial`.
