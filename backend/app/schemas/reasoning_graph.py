from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class GraphNodePosition(BaseModel):
    x: float
    y: float


class GraphNodeOut(BaseModel):
    id: str
    node_type: Literal[
        "policy",
        "service",
        "code",
        "diagnosis",
        "clinical_criterion",
        "prior_auth",
        "limit",
        "exclusion",
        "decision",
        "payment_rule",
        "evidence",
    ]
    label: str
    subtitle: str | None = None
    position: GraphNodePosition
    status: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    evidence_ids: list[str] = Field(default_factory=list)


class GraphEdgeOut(BaseModel):
    id: str
    source: str
    target: str
    relationship: Literal[
        "APPLIES_TO",
        "REQUIRES",
        "EXCLUDES",
        "LIMITS",
        "SUPPORTS",
        "SUPERSEDES",
        "RESULTS_IN",
        "CODED_AS",
    ]
    label: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ReasoningGraphOut(BaseModel):
    policy_id: str
    policy_code: str
    payer_name: str
    version_label: str | None = None
    neo4j_graph_id: str
    graph_source: Literal["neo4j", "networkx_adapter", "mock_adapter"]
    nodes: list[GraphNodeOut]
    edges: list[GraphEdgeOut]
    provenance_note: str
    is_mock: bool
