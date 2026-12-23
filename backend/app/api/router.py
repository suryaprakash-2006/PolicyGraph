from __future__ import annotations

from fastapi import APIRouter

from app.api.endpoints import (
    benchmark,
    evidence,
    health,
    payment_integrity,
    policies,
    reasoning_graph,
    validation,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(policies.router)
api_router.include_router(benchmark.router)
api_router.include_router(evidence.router)
api_router.include_router(reasoning_graph.router)
api_router.include_router(payment_integrity.router)
api_router.include_router(validation.router)
