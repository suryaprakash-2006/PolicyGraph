"""End-to-end Member 1 ingestion, extraction, metadata, and validation pipeline."""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from ingestion.config import (
    DEFAULT_REGISTRY_PATH,
    INVENTORY_XLSX_PATH,
    LOG_PATH,
    M1_BUNDLES_JSON_PATH,
    PROCESSED_DIR,
    RAW_DIR,
    VALIDATION_REPORT_PATH,
)
from ingestion.downloader import PolicyDownloader
from ingestion.extractor import extract_document, is_tesseract_available
from ingestion.metadata import (
    build_inventory_rows,
    build_m1_bundles,
    write_json,
    write_policy_inventory_xlsx,
)
from ingestion.schemas import (
    ExtractedDocument,
    IngestionRecord,
    SourceRegistry,
    ValidationReport,
)
from ingestion.validator import validate_pipeline_run

logger = logging.getLogger("ingestion")


def configure_logging(log_path: Path = LOG_PATH) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()

    file_handler = logging.FileHandler(str(log_path), encoding="utf-8")
    file_handler.setFormatter(formatter)
    root.addHandler(file_handler)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root.addHandler(console_handler)


def load_source_registry(registry_path: Path) -> SourceRegistry:
    raw = json.loads(registry_path.read_text(encoding="utf-8"))
    return SourceRegistry.model_validate(raw)


def run_pipeline(
    registry_path: Path = DEFAULT_REGISTRY_PATH,
    raw_dir: Path = RAW_DIR,
    processed_dir: Path = PROCESSED_DIR,
    inventory_xlsx_path: Path = INVENTORY_XLSX_PATH,
    validation_report_path: Path = VALIDATION_REPORT_PATH,
    m1_bundles_path: Path = M1_BUNDLES_JSON_PATH,
    skip_download: bool = False,
    respect_robots: bool = True,
) -> ValidationReport:
    registry = load_source_registry(registry_path)
    logger.info("Loaded %d policy source entries from %s", len(registry.sources), registry_path)

    tesseract_ok = is_tesseract_available()
    logger.info("Tesseract OCR available: %s", tesseract_ok)

    downloader = PolicyDownloader(raw_dir=raw_dir, respect_robots=respect_robots)
    ingestions: dict[str, IngestionRecord] = {}
    extractions: dict[str, ExtractedDocument] = {}

    docs_out_dir = processed_dir / "documents"
    docs_out_dir.mkdir(parents=True, exist_ok=True)

    for src in registry.sources:
        logger.info("Processing %s (%s)", src.policy_id, src.policy_title)
        ing = downloader.ingest_source(src, skip_download=skip_download)
        ingestions[src.policy_id] = ing

        ext = extract_document(src, ing)
        extractions[src.policy_id] = ext

        write_json(docs_out_dir / f"{src.policy_id}.json", ext.model_dump(mode="json"))

        logger.info(
            "Finished %s: download=%s, extraction=%s, pages=%d, chars=%d, tables=%d, segments=%d",
            src.policy_id,
            ing.download_status,
            ext.extraction_status,
            ext.page_count,
            ext.total_chars,
            ext.total_tables,
            ext.total_segments,
        )

    validation_report = validate_pipeline_run(
        sources=registry.sources,
        ingestions=ingestions,
        extractions=extractions,
        tesseract_available=tesseract_ok,
    )

    inventory_rows = build_inventory_rows(registry.sources, ingestions, extractions)
    write_policy_inventory_xlsx(
        output_path=inventory_xlsx_path,
        inventory_rows=inventory_rows,
        sources=registry.sources,
        ingestions=ingestions,
        extractions=extractions,
        validation_report=validation_report,
    )
    logger.info("Wrote policy inventory to %s (%d rows)", inventory_xlsx_path, len(inventory_rows))

    m1_bundles, skipped_m1 = build_m1_bundles(registry.sources, ingestions, extractions)
    write_json(m1_bundles_path, [b.model_dump(mode="json") for b in m1_bundles])
    logger.info(
        "Wrote %d M1PolicyDocumentBundle record(s) to %s (skipped=%d: %s)",
        len(m1_bundles),
        m1_bundles_path,
        len(skipped_m1),
        skipped_m1,
    )

    write_json(validation_report_path, validation_report.model_dump(mode="json"))
    logger.info("Wrote validation report to %s", validation_report_path)

    return validation_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PolicyGraph Sentinel — Member 1 Ingestion Pipeline")
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY_PATH)
    parser.add_argument("--skip-download", action="store_true")
    parser.add_argument("--log-file", type=Path, default=LOG_PATH)
    args = parser.parse_args(argv)

    configure_logging(args.log_file)
    report = run_pipeline(registry_path=args.registry, skip_download=args.skip_download)
    logger.info(
        "Pipeline complete: total=%d, dl_ok=%d, dl_fail=%d, dups=%d, extraction=%s",
        report.total_sources,
        report.downloads_succeeded,
        report.downloads_failed,
        report.duplicates_detected,
        report.extraction_counts,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
