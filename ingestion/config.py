"""Configuration constants and default paths for the ingestion pipeline."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = REPO_ROOT / "data"
SOURCE_REGISTRY_DIR = DATA_DIR / "source-registry"
DEFAULT_REGISTRY_PATH = SOURCE_REGISTRY_DIR / "sources.json"

RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
METADATA_DIR = DATA_DIR / "metadata"

INVENTORY_XLSX_PATH = METADATA_DIR / "policy_inventory.xlsx"
VALIDATION_REPORT_PATH = METADATA_DIR / "validation_report.json"
LOG_PATH = METADATA_DIR / "ingestion.log"
M1_BUNDLES_JSON_PATH = PROCESSED_DIR / "m1_policy_bundles.json"

# Network & politeness defaults
USER_AGENT = "PolicyGraphSentinel-Research/1.0 (+https://github.com/suryaprakash-2006/PolicyGraph; academic hackathon research)"
REQUEST_TIMEOUT_SECONDS = 30.0
REQUEST_DELAY_SECONDS = 1.0
MAX_RETRIES = 2
RETRY_BACKOFF_SECONDS = 2.0

# Extraction & quality thresholds
MIN_TEXT_CHARS_PER_PAGE = 40
OCR_RENDER_DPI = 200
MIN_HTML_BODY_CHARS = 250

# Canonical inventory column order (matches Member 1 deliverable specification)
INVENTORY_COLUMNS = [
    "policy_id",
    "payer_name",
    "policy_title",
    "policy_type",
    "service_category",
    "policy_number",
    "publication_date",
    "effective_date",
    "version",
    "source_url",
    "local_filename",
    "page_count",
    "retrieval_date",
    "extraction_status",
]
