"""Unit tests for ingestion.downloader."""

from __future__ import annotations

from pathlib import Path

import httpx

from ingestion.downloader import (
    PolicyDownloader,
    compute_sha256_bytes,
    derive_original_filename,
    sanitize_filename,
)
from ingestion.schemas import PayerType, PolicySourceEntry


def _make_source(policy_id: str, url: str = "https://example.org/policies/sample.pdf") -> PolicySourceEntry:
    return PolicySourceEntry(
        policy_id=policy_id,
        policy_group_code="TST-001",
        payer_code="TEST_PAYER",
        payer_name="Test Payer",
        payer_type=PayerType.COMMERCIAL,
        policy_title="Sample Policy",
        policy_type="medical_coverage_policy",
        service_category="Sleep Studies",
        policy_number="001",
        source_url=url,
    )


def test_derive_original_filename_from_url_and_disposition() -> None:
    assert derive_original_filename("https://example.org/docs/bariatric-surgery.pdf") == "bariatric-surgery.pdf"
    assert (
        derive_original_filename(
            "https://example.org/download?id=1",
            content_disposition='attachment; filename="Policy_v2.pdf"',
        )
        == "Policy_v2.pdf"
    )
    assert derive_original_filename("https://example.org/view", content_type="text/html; charset=utf-8") == "view.html"


def test_sanitize_filename_windows_chars() -> None:
    assert "<" not in sanitize_filename('bad<name>:test?.pdf')
    assert sanitize_filename("bad<name>:test?.pdf").endswith(".pdf")


def test_downloader_handles_pdf_duplicate_and_failure(tmp_path: Path) -> None:
    pdf_bytes = b"%PDF-1.4\n%fake-pdf-body-for-unit-test\n"

    def handler(request: httpx.Request) -> httpx.Response:
        if "fail" in str(request.url):
            return httpx.Response(404, text="Not found")
        return httpx.Response(200, headers={"content-type": "application/pdf"}, content=pdf_bytes)

    transport = httpx.MockTransport(handler)
    dl = PolicyDownloader(raw_dir=tmp_path, delay_seconds=0.0, max_retries=0, respect_robots=False)

    with httpx.Client(transport=transport) as client:
        rec1 = dl.ingest_source(_make_source("p1", "https://example.org/a.pdf"), client=client)
        rec2 = dl.ingest_source(_make_source("p2", "https://example.org/b.pdf"), client=client)
        rec3 = dl.ingest_source(_make_source("p3", "https://example.org/fail.pdf"), client=client)

    assert rec1.download_status == "success"
    assert rec1.original_filename == "a.pdf"
    assert rec1.sha256_hash == compute_sha256_bytes(pdf_bytes)
    assert rec1.is_duplicate is False

    assert rec2.download_status == "success"
    assert rec2.is_duplicate is True
    assert rec2.duplicate_of == "p1"

    assert rec3.download_status == "failed"
    assert rec3.http_status == 404
