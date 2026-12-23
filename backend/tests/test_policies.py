from __future__ import annotations

from fastapi.testclient import TestClient


def test_list_policies_and_filters(client: TestClient) -> None:
    res = client.get("/api/policies")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 6
    assert body["mock_data_active"] is True

    filtered = client.get("/api/policies", params={"service_category": "Lumbar Spine Imaging"})
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 4

    medicare = client.get("/api/policies", params={"payer_type": "medicare"})
    assert medicare.status_code == 200
    assert medicare.json()["total"] == 1
    assert medicare.json()["items"][0]["policy_code"] == "CMS-LCD-L9001"


def test_get_policy_detail_and_404(client: TestClient) -> None:
    ok = client.get("/api/policies/APX-RAD-104")
    assert ok.status_code == 200
    data = ok.json()
    assert data["current_version"] == "v2.0"
    assert data["neo4j_graph_id"] == "neo4j-graph-apx-rad-104-v2"
    assert data["is_mock"] is True

    missing = client.get("/api/policies/DOES-NOT-EXIST")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


def test_policy_versions_distinguish_wording_vs_requirement_changes(client: TestClient) -> None:
    res = client.get("/api/policies/APX-RAD-104/versions")
    assert res.status_code == 200
    body = res.json()
    assert body["total_versions"] == 3
    assert body["requirement_change_count"] == 1
    assert body["wording_only_count"] == 1

    by_ver = {v["version_label"]: v for v in body["versions"]}
    assert by_ver["v1.1"]["change_type"] == "wording_only"
    assert by_ver["v1.1"]["structured_diff"]["has_requirement_changes"] is False
    assert by_ver["v1.1"]["structured_diff"]["has_wording_changes"] is True

    assert by_ver["v2.0"]["change_type"] == "requirement_change"
    assert by_ver["v2.0"]["structured_diff"]["has_requirement_changes"] is True
    assert len(by_ver["v2.0"]["structured_diff"]["changed_requirements"]) == 2
