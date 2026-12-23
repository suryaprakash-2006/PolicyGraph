from __future__ import annotations

from fastapi.testclient import TestClient


def test_benchmark_overview_counts(client: TestClient) -> None:
    res = client.get("/api/benchmark/overview")
    assert res.status_code == 200
    body = res.json()
    assert body["payer_count"] == 4
    assert body["commercial_payer_count"] == 3
    assert body["medicare_baseline_count"] == 1
    assert body["policy_count"] == 6
    assert body["variation_count"] == 8
    assert body["verified_variation_count"] == 6
    assert body["insight_count"] == 6
    assert body["pending_review_count"] == 6
    assert body["applicability_summary"]["without_medicare_baseline"] == 1


def test_benchmark_compare_heatmap_and_payer_filter(client: TestClient) -> None:
    res = client.get("/api/benchmark/compare")
    assert res.status_code == 200
    body = res.json()
    assert len(body["columns"]) == 4
    assert any(r["row_status"] == "comparable" for r in body["rows"])
    assert any(r["row_status"] == "different" for r in body["rows"])
    assert any(
        c["status"] == "unknown" for r in body["rows"] for c in r["cells"]
    )

    subset = client.get(
        "/api/benchmark/compare",
        params={"payer_ids": ["pay-payer_apex", "pay-payer_meridian"]},
    )
    assert subset.status_code == 200
    assert len(subset.json()["columns"]) == 2

    tka = client.get("/api/benchmark/compare", params={"comparison_id": "comp-tka-2026"})
    assert tka.status_code == 200
    assert tka.json()["baseline_policy_id"] is None
    assert tka.json()["applicability_aligned"] is False


def test_variations_include_non_verified_without_insights(client: TestClient) -> None:
    res = client.get("/api/benchmark/variations")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 8
    assert body["verified_count"] == 6
    assert body["unverified_or_review_count"] == 2
    for item in body["items"]:
        if item["verification_status"] != "verified":
            assert item["linked_insight_id"] is None
        else:
            assert item["linked_insight_id"] is not None
