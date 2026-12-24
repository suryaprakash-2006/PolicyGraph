"""Provenance management for PolicyGraph Sentinel Module 5."""

from __future__ import annotations

import hashlib
from typing import Optional

import networkx as nx

from normalization.normalization_schema import NormalizedStatement
from policy_graph.graph_schema import (
    EvidenceProvenanceRef,
    GraphNode,
    GraphRelationship,
    ProvenanceRecord,
)
from schemas.policy_schema import NOT_SPECIFIED, Evidence
from semantic_matching.matching_schema import StatementMatchResult
from verification.verification_schema import VerificationResult, VerificationStatus


def make_evidence_node_id(policy_id: str, evidence: Evidence) -> str:
    """Return a deterministic EVIDENCE node identifier scoped to a policy and quote/location."""
    fingerprint_raw = "|".join(
        [
            policy_id or NOT_SPECIFIED,
            evidence.text.strip(),
            str(evidence.page_number or ""),
            evidence.section or NOT_SPECIFIED,
            evidence.source_document_name or NOT_SPECIFIED,
        ]
    )
    digest = hashlib.sha256(fingerprint_raw.encode("utf-8")).hexdigest()[:12]
    safe_pol = (policy_id or NOT_SPECIFIED).replace(" ", "_")
    return f"EVIDENCE::{safe_pol}::{digest}"


class ProvenanceManager:
    """Builds and queries cross-module provenance on graph nodes and relationships."""

    @staticmethod
    def build_evidence_refs(
        policy_id: str,
        evidences: list[Evidence],
    ) -> list[EvidenceProvenanceRef]:
        """Convert Module 1 `Evidence` items into traceable `EvidenceProvenanceRef` records."""
        refs: list[EvidenceProvenanceRef] = []
        seen_ids: set[str] = set()
        for ev in evidences:
            ev_node_id = make_evidence_node_id(policy_id, ev)
            if ev_node_id in seen_ids:
                continue
            seen_ids.add(ev_node_id)
            refs.append(
                EvidenceProvenanceRef(
                    evidence_id=ev.evidence_id,
                    evidence_node_id=ev_node_id,
                    quote=ev.text,
                    page_number=ev.page_number,
                    section=ev.section,
                    source_document_name=ev.source_document_name,
                    char_start=ev.char_start,
                    char_end=ev.char_end,
                    verified_in_source=ev.verified_in_source,
                )
            )
        return refs

    def build_statement_provenance(
        self,
        policy_id: str,
        stmt: NormalizedStatement,
        verification_result: Optional[VerificationResult] = None,
    ) -> ProvenanceRecord:
        """Assemble full Module 1 + Module 2 + Module 3 provenance for a statement."""
        ver = verification_result or stmt.verification_result
        ver_status: Optional[VerificationStatus] = (
            ver.verification_status if ver is not None else stmt.verification_status
        )
        ver_reasons = list(ver.review_reasons) if ver is not None else []
        refs = self.build_evidence_refs(policy_id, stmt.evidence)

        return ProvenanceRecord(
            policy_id=policy_id,
            statement_id=stmt.statement_id,
            field_path=stmt.field_path,
            original_statement=stmt.original_statement,
            normalized_statement=stmt.normalized_statement,
            evidence_refs=refs,
            verification_status=ver_status,
            verification_reasons=ver_reasons,
            normalization_mappings=[m.model_copy(deep=True) for m in stmt.term_mappings],
        )

    def build_match_provenance(
        self,
        match_result: StatementMatchResult,
    ) -> ProvenanceRecord:
        """Build relationship provenance from a Module 4 `StatementMatchResult`."""
        combined_refs: list[EvidenceProvenanceRef] = []
        combined_refs.extend(
            self.build_evidence_refs(match_result.policy_a_id, match_result.provenance_a.evidence)
        )
        combined_refs.extend(
            self.build_evidence_refs(match_result.policy_b_id, match_result.provenance_b.evidence)
        )
        return ProvenanceRecord(
            policy_id=f"{match_result.policy_a_id}<->{match_result.policy_b_id}",
            statement_id=f"{match_result.statement_a_id}<->{match_result.statement_b_id}",
            field_path=(
                f"{match_result.provenance_a.field_path}<->"
                f"{match_result.provenance_b.field_path}"
            ),
            original_statement=(
                f"{match_result.original_statement_a} || {match_result.original_statement_b}"
            ),
            normalized_statement=(
                f"{match_result.normalized_statement_a} || {match_result.normalized_statement_b}"
            ),
            evidence_refs=combined_refs,
            verification_status=(
                match_result.provenance_a.verification_status
                or match_result.provenance_b.verification_status
            ),
            matching_result_id=match_result.match_id,
            matching_classification=match_result.classification,
        )

    @staticmethod
    def get_node_provenance(graph: nx.MultiDiGraph, node_id: str) -> Optional[ProvenanceRecord]:
        """Retrieve `ProvenanceRecord` from a node in the NetworkX graph."""
        if not graph.has_node(node_id):
            return None
        model = graph.nodes[node_id].get("model")
        if isinstance(model, GraphNode):
            return model.provenance
        return None

    @staticmethod
    def get_relationship_provenance(
        graph: nx.MultiDiGraph,
        relationship_id: str,
    ) -> Optional[ProvenanceRecord]:
        """Retrieve `ProvenanceRecord` from an edge matching `relationship_id`."""
        for _, _, key, data in graph.edges(keys=True, data=True):
            if key == relationship_id:
                model = data.get("model")
                if isinstance(model, GraphRelationship):
                    return model.provenance
        return None

    @staticmethod
    def get_node_evidence_refs(
        graph: nx.MultiDiGraph,
        node_id: str,
    ) -> list[EvidenceProvenanceRef]:
        """Retrieve all `EvidenceProvenanceRef` records attached to a node."""
        if not graph.has_node(node_id):
            return []
        model = graph.nodes[node_id].get("model")
        if isinstance(model, GraphNode):
            return list(model.evidence_references)
        return []
