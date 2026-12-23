from __future__ import annotations

from fastapi.testclient import TestClient


def test_evidence_verified_vs_incomplete_vs_unverified(client: TestClient) -> None:
    verified = client.get("/api/evidence/ev-apx-v2-001")
    assert verified.status_code == 200
    v_body = verified.json()
    assert v_body["verification_status"] == "verified"
    assert v_body["is_complete"] is True
    assert v_body["warning_message"] is None
    assert v_body["page_number"] == 4

    incomplete = client.get("/api/evidence/ev-mer-v2-003")
    assert incomplete.status_code == 200
    i_body = incomplete.json()
    assert i_body["verification_status"] == "incomplete"
    assert i_body["is_complete"] is False
    assert "Incomplete evidence" in i_body["warning_message"]

    unverified = client.get("/api/evidence/ev-sum-v11-003")
    assert unverified.status_code == 200
    u_body = unverified.json()
    assert u_body["quote_exists"] is False
    assert "Unverified evidence" in u_body["warning_message"]


def test_reasoning_graph_delegates_to_adapter(client: TestClient) -> None:
    res = client.get("/api/reasoning-graph/APX-RAD-104")
    assert res.status_code == 200
    body = res.json()
    assert body["graph_source"] == "mock_adapter"
    assert body["neo4j_graph_id"] == "neo4j-graph-apx-rad-104-v2"
    assert len(body["nodes"]) >= 10
    assert any(e["relationship"] == "SUPERSEDES" for e in body["edges"])
    assert any(e["relationship"] == "SUPPORTS" for e in body["edges"])

    missing = client.get("/api/reasoning-graph/MISSING-POL")
    assert missing.status_code == 404
