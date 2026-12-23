from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.models.entities import PolicyVariation
from app.models.enums import VariationVerificationStatus
from app.services.insight_engine import PaymentIntegrityInsightEngine
from app.utils.terminology import assert_non_accusatory_language, find_prohibited_assertions


def test_insights_sorted_and_non_accusatory(client: TestClient) -> None:
    res = client.get("/api/payment-integrity/insights")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 6
    scores = [item["priority_score"] for item in body["items"]]
    assert scores == sorted(scores, reverse=True)

    for item in body["items"]:
        detail = client.get(f"/api/payment-integrity/insights/{item['id']}").json()
        assert detail["priority_breakdown"]["total_score"] == item["priority_score"]
        assert sum(c["points"] for c in detail["priority_breakdown"]["components"]) == item["priority_score"]
        combined_text = " ".join(
            [
                detail["title"],
                detail["variation_description"],
                detail["why_it_may_matter"],
                *detail["suggested_questions"],
            ]
        )
        assert find_prohibited_assertions(combined_text) == []


def test_terminology_guardrail_catches_fraud_claims() -> None:
    with pytest.raises(ValueError):
        assert_non_accusatory_language("This claim shows confirmed overpayment and fraud.")


def test_insight_engine_skips_unverified_variations(db_session) -> None:
    unverified = db_session.query(PolicyVariation).filter(
        PolicyVariation.verification_status != VariationVerificationStatus.VERIFIED.value
    ).all()
    assert len(unverified) == 2
    report = PaymentIntegrityInsightEngine(db_session).generate_for_verified_variations(unverified)
    assert report.generated_count == 0
    assert report.skipped_unverified_count == 2


def test_insight_status_update_and_audit_trail(client: TestClient) -> None:
    listing = client.get("/api/payment-integrity/insights").json()
    insight_id = listing["items"][0]["id"]

    # Same-status transition is rejected with 422
    dup = client.patch(
        f"/api/payment-integrity/insights/{insight_id}/status",
        json={
            "new_status": "pending_review",
            "reviewer_name": "Analyst A",
            "rationale": "Attempting no-op transition.",
        },
    )
    assert dup.status_code == 422

    # Valid transition updates status and records audit history
    updated = client.patch(
        f"/api/payment-integrity/insights/{insight_id}/status",
        json={
            "new_status": "in_review",
            "reviewer_name": "Analyst A",
            "rationale": "Verifying payer coding addendum against CMS LCD guidance.",
        },
    )
    assert updated.status_code == 200
    u_body = updated.json()
    assert u_body["current_status"] == "in_review"
    assert len(u_body["review_history"]) == 2
    assert u_body["review_history"][0]["new_status"] == "in_review"
    assert u_body["review_history"][0]["reviewer_name"] == "Analyst A"

    # Follow-up invalid jump check: dismissed -> validated_lead is disallowed directly
    dismissed = client.patch(
        f"/api/payment-integrity/insights/{insight_id}/status",
        json={
            "new_status": "dismissed",
            "reviewer_name": "Analyst A",
            "rationale": "Intentional benefit design verified.",
        },
    )
    assert dismissed.status_code == 200

    illegal = client.patch(
        f"/api/payment-integrity/insights/{insight_id}/status",
        json={
            "new_status": "validated_lead",
            "reviewer_name": "Analyst B",
            "rationale": "Trying illegal direct transition.",
        },
    )
    assert illegal.status_code == 422


def test_validation_metrics_stay_honest(client: TestClient) -> None:
    res = client.get("/api/validation/metrics")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 6
    assert body["measured_count"] == 0
    assert all(item["metric_value"] is None for item in body["items"])
