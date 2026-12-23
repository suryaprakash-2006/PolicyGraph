from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_endpoint_reports_mock_mode_and_db_ok(client: TestClient) -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["database"]["status"] == "ok"
    assert body["member1_ingestion"]["status"] == "mock"
    assert body["member2_ai_engine"]["status"] == "mock"
    assert body["neo4j_graph_store"]["status"] == "mock"
    assert body["mock_data_active"] is True
