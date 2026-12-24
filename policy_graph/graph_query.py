"""Reusable graph query engine for PolicyGraph Sentinel Module 5."""

from __future__ import annotations

from typing import Literal, Optional

import networkx as nx

from policy_graph.graph_schema import (
    GraphNode,
    GraphRelationship,
    NodeType,
    RelationshipType,
    SerializedPolicyGraph,
)
from schemas.policy_schema import NOT_SPECIFIED


class GraphQuery:
    """Provides typed structural and provenance queries over a Policy Reasoning Graph."""

    def __init__(self, graph: nx.MultiDiGraph) -> None:
        self._graph = graph

    @classmethod
    def from_serialized(cls, serialized: SerializedPolicyGraph) -> "GraphQuery":
        """Create a `GraphQuery` from a `SerializedPolicyGraph` snapshot."""
        g = nx.MultiDiGraph()
        for node in serialized.nodes:
            g.add_node(node.node_id, model=node)
        for rel in serialized.relationships:
            g.add_edge(
                rel.source_node_id,
                rel.target_node_id,
                key=rel.relationship_id,
                model=rel,
            )
        return cls(g)

    def _iter_nodes(self) -> list[GraphNode]:
        out: list[GraphNode] = []
        for _, data in self._graph.nodes(data=True):
            model = data.get("model")
            if isinstance(model, GraphNode):
                out.append(model)
        return out

    def _iter_relationships(self) -> list[GraphRelationship]:
        out: list[GraphRelationship] = []
        for _, _, _, data in self._graph.edges(keys=True, data=True):
            model = data.get("model")
            if isinstance(model, GraphRelationship):
                out.append(model)
        return out

    @staticmethod
    def _node_belongs_to_policy(node: GraphNode, policy_id: str) -> bool:
        if node.source_policy_id == policy_id:
            return True
        ref_ids = node.attributes.get("referencing_policy_ids", [])
        return isinstance(ref_ids, list) and policy_id in ref_ids

    def query_nodes(
        self,
        node_type: Optional[NodeType] = None,
        policy_id: Optional[str] = None,
        concept_id: Optional[str] = None,
    ) -> list[GraphNode]:
        """Filter graph nodes by `node_type`, `policy_id`, and/or `concept_id`."""
        nodes = self._iter_nodes()
        if node_type is not None:
            nodes = [n for n in nodes if n.node_type == node_type]
        if policy_id is not None:
            nodes = [n for n in nodes if self._node_belongs_to_policy(n, policy_id)]
        if concept_id is not None:
            nodes = [
                n
                for n in nodes
                if n.concept_id == concept_id
                or concept_id in n.attributes.get("concept_ids", [])
                or concept_id in n.attributes.get("component_concept_ids", [])
            ]
        return nodes

    def query_relationships(
        self,
        relationship_type: Optional[RelationshipType] = None,
        policy_id: Optional[str] = None,
    ) -> list[GraphRelationship]:
        """Filter graph relationships by `relationship_type` and/or `policy_id`."""
        rels = self._iter_relationships()
        if relationship_type is not None:
            rels = [r for r in rels if r.relationship_type == relationship_type]
        if policy_id is not None:
            rels = [
                r
                for r in rels
                if r.source_policy_id == policy_id or policy_id in r.source_policy_id.split("->")
            ]
        return rels

    def get_policy_nodes(
        self,
        policy_id: str,
        node_type: Optional[NodeType] = None,
    ) -> list[GraphNode]:
        """Retrieve all nodes associated with a given `policy_id`."""
        node_ids_seen: set[str] = set()
        results: list[GraphNode] = []

        for node in self.query_nodes(node_type=node_type, policy_id=policy_id):
            node_ids_seen.add(node.node_id)
            results.append(node)

        # Also include shared concept/procedure nodes linked via outgoing edges from policy statements
        policy_node_id = f"POLICY::{policy_id}"
        if self._graph.has_node(policy_node_id):
            for _, target, data in self._graph.out_edges(policy_node_id, data=True):
                tgt_model = self._graph.nodes[target].get("model")
                if isinstance(tgt_model, GraphNode) and tgt_model.node_id not in node_ids_seen:
                    if node_type is None or tgt_model.node_type == node_type:
                        node_ids_seen.add(tgt_model.node_id)
                        results.append(tgt_model)
        return results

    def get_clinical_conditions(self, policy_id: Optional[str] = None) -> list[GraphNode]:
        return self.query_nodes(node_type=NodeType.CLINICAL_CONDITION, policy_id=policy_id)

    def get_procedures_and_treatments(self, policy_id: Optional[str] = None) -> list[GraphNode]:
        procs = self.query_nodes(node_type=NodeType.PROCEDURE, policy_id=policy_id)
        txs = self.query_nodes(node_type=NodeType.TREATMENT, policy_id=policy_id)
        return procs + txs

    def get_coverage_requirements(self, policy_id: Optional[str] = None) -> list[GraphNode]:
        return self.query_nodes(node_type=NodeType.COVERAGE_REQUIREMENT, policy_id=policy_id)

    def get_exclusions(self, policy_id: Optional[str] = None) -> list[GraphNode]:
        return self.query_nodes(node_type=NodeType.EXCLUSION, policy_id=policy_id)

    def get_authorization_requirements(self, policy_id: Optional[str] = None) -> list[GraphNode]:
        return self.query_nodes(node_type=NodeType.AUTHORIZATION_REQUIREMENT, policy_id=policy_id)

    def get_supporting_evidence(self, statement_node_id: str) -> list[GraphNode]:
        """Retrieve all `EVIDENCE` nodes connected via SUPPORTED_BY or VERIFIED_BY from a statement."""
        if not self._graph.has_node(statement_node_id):
            return []
        ev_nodes: dict[str, GraphNode] = {}
        for _, target, data in self._graph.out_edges(statement_node_id, data=True):
            rel = data.get("model")
            if isinstance(rel, GraphRelationship) and rel.relationship_type in (
                RelationshipType.SUPPORTED_BY,
                RelationshipType.VERIFIED_BY,
            ):
                tgt = self._graph.nodes[target].get("model")
                if isinstance(tgt, GraphNode) and tgt.node_type == NodeType.EVIDENCE:
                    ev_nodes[tgt.node_id] = tgt
        return list(ev_nodes.values())

    def get_policies_for_concept(self, concept_id_or_name: str) -> list[GraphNode]:
        """Retrieve all `POLICY` nodes connected to a given clinical concept ID or name."""
        needle = concept_id_or_name.strip().lower()
        matching_concept_ids: set[str] = set()
        for node in self._iter_nodes():
            if node.node_type not in (
                NodeType.CLINICAL_CONDITION,
                NodeType.PROCEDURE,
                NodeType.TREATMENT,
                NodeType.CLINICAL_METRIC,
            ):
                continue
            if (
                (node.concept_id and node.concept_id.lower() == needle)
                or node.display_name.lower() == needle
                or (node.normalized_name and node.normalized_name.lower() == needle)
                or any(t.lower() == needle for t in node.original_terminology)
            ):
                matching_concept_ids.add(node.node_id)

        if not matching_concept_ids:
            return []

        policy_ids: set[str] = set()
        for cid in matching_concept_ids:
            c_node = self._graph.nodes[cid].get("model")
            if isinstance(c_node, GraphNode):
                if c_node.source_policy_id != NOT_SPECIFIED:
                    policy_ids.add(c_node.source_policy_id)
                for pid in c_node.attributes.get("referencing_policy_ids", []):
                    if isinstance(pid, str) and pid != NOT_SPECIFIED:
                        policy_ids.add(pid)
            for u, _, _ in self._graph.in_edges(cid, data=True):
                src = self._graph.nodes[u].get("model")
                if isinstance(src, GraphNode) and src.source_policy_id != NOT_SPECIFIED:
                    policy_ids.add(src.source_policy_id)

        return [
            p
            for p in self.query_nodes(node_type=NodeType.POLICY)
            if p.source_policy_id in policy_ids
        ]

    def find_semantically_equivalent_requirements(
        self,
        policy_id: Optional[str] = None,
    ) -> list[GraphRelationship]:
        return self.query_relationships(
            relationship_type=RelationshipType.SEMANTICALLY_MATCHES,
            policy_id=policy_id,
        )

    def find_partially_matching_requirements(
        self,
        policy_id: Optional[str] = None,
    ) -> list[GraphRelationship]:
        return self.query_relationships(
            relationship_type=RelationshipType.PARTIALLY_MATCHES,
            policy_id=policy_id,
        )

    def find_related_non_equivalent_requirements(
        self,
        policy_id: Optional[str] = None,
    ) -> list[GraphRelationship]:
        return self.query_relationships(
            relationship_type=RelationshipType.RELATED_TO,
            policy_id=policy_id,
        )

    def find_unresolved_matches(
        self,
        policy_id: Optional[str] = None,
    ) -> list[GraphRelationship]:
        return self.query_relationships(
            relationship_type=RelationshipType.UNRESOLVED_MATCH,
            policy_id=policy_id,
        )

    def get_policy_differences(
        self,
        policy_a_id: str,
        policy_b_id: str,
    ) -> list[GraphRelationship]:
        """Retrieve PARTIALLY_MATCHES, DIFFERS_FROM, and RELATED_TO edges linking two policies."""
        pair_rels: list[GraphRelationship] = []
        for rel in self._iter_relationships():
            if rel.relationship_type not in (
                RelationshipType.PARTIALLY_MATCHES,
                RelationshipType.DIFFERS_FROM,
                RelationshipType.RELATED_TO,
            ):
                continue
            src = self._graph.nodes.get(rel.source_node_id, {}).get("model")
            tgt = self._graph.nodes.get(rel.target_node_id, {}).get("model")
            if not isinstance(src, GraphNode) or not isinstance(tgt, GraphNode):
                continue
            policies = {src.source_policy_id, tgt.source_policy_id}
            if policies == {policy_a_id, policy_b_id}:
                pair_rels.append(rel)
        return pair_rels

    def get_node_relationships(
        self,
        node_id: str,
        relationship_type: Optional[RelationshipType] = None,
        direction: Literal["out", "in", "both"] = "both",
    ) -> list[GraphRelationship]:
        """Retrieve relationships involving `node_id`, optionally filtered by direction and type."""
        if not self._graph.has_node(node_id):
            return []

        rels: list[GraphRelationship] = []
        seen: set[str] = set()

        if direction in ("out", "both"):
            for _, _, _, data in self._graph.out_edges(node_id, keys=True, data=True):
                rel = data.get("model")
                if isinstance(rel, GraphRelationship) and rel.relationship_id not in seen:
                    if relationship_type is None or rel.relationship_type == relationship_type:
                        seen.add(rel.relationship_id)
                        rels.append(rel)

        if direction in ("in", "both"):
            for _, _, _, data in self._graph.in_edges(node_id, keys=True, data=True):
                rel = data.get("model")
                if isinstance(rel, GraphRelationship) and rel.relationship_id not in seen:
                    if relationship_type is None or rel.relationship_type == relationship_type:
                        seen.add(rel.relationship_id)
                        rels.append(rel)

        return rels
