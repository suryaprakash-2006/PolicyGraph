"""NetworkX MultiDiGraph constructor, serializer, and PolicyGraphBuilder for Module 5."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Optional, Sequence

import networkx as nx

from normalization.normalization_schema import NormalizedPolicyResult
from normalization.terminology_normalizer import TerminologyNormalizer
from policy_graph.graph_query import GraphQuery
from policy_graph.graph_schema import (
    GraphNode,
    GraphRelationship,
    GraphValidationReport,
    NodeType,
    PolicyGraphSummary,
    SerializedPolicyGraph,
)
from policy_graph.graph_validator import GraphValidator
from policy_graph.node_builder import BuiltPolicyElements, NodeBuilder
from policy_graph.provenance_manager import ProvenanceManager
from policy_graph.relationship_builder import RelationshipBuilder
from schemas.policy_schema import NOT_SPECIFIED, ExtractedPolicy
from semantic_matching.matching_schema import PolicyMatchingReport
from verification.verification_schema import VerificationReport


@dataclass
class PolicyGraphBuildResult:
    """Container returned by `PolicyGraphBuilder.build_graph`."""

    graph: nx.MultiDiGraph
    serialized: SerializedPolicyGraph
    validation: GraphValidationReport

    def query(self) -> GraphQuery:
        """Return a `GraphQuery` bound to the constructed NetworkX graph."""
        return GraphQuery(self.graph)

    def to_json(self, indent: int = 2) -> str:
        """Serialize the validated graph to stable JSON."""
        return self.serialized.model_dump_json(indent=indent)


class GraphConstructor:
    """Incrementally constructs and serializes a validated NetworkX `MultiDiGraph`."""

    def __init__(
        self,
        node_builder: Optional[NodeBuilder] = None,
        relationship_builder: Optional[RelationshipBuilder] = None,
        validator: Optional[GraphValidator] = None,
        provenance_manager: Optional[ProvenanceManager] = None,
        normalizer: Optional[TerminologyNormalizer] = None,
    ) -> None:
        self.provenance_manager = provenance_manager or ProvenanceManager()
        self.node_builder = node_builder or NodeBuilder(self.provenance_manager)
        self.relationship_builder = relationship_builder or RelationshipBuilder(
            self.provenance_manager
        )
        self.validator = validator or GraphValidator()
        self.normalizer = normalizer or TerminologyNormalizer()

        self.graph: nx.MultiDiGraph = nx.MultiDiGraph()
        self._statement_lookup_by_key: dict[tuple[str, str, str], GraphNode] = {}
        self._statement_lookup_by_id: dict[tuple[str, str], GraphNode] = {}

    def add_policy(
        self,
        policy: NormalizedPolicyResult | ExtractedPolicy,
        verification_report: Optional[VerificationReport] = None,
    ) -> BuiltPolicyElements:
        """Add or incrementally update a single policy inside the NetworkX `MultiDiGraph`."""
        norm_policy = self._ensure_normalized(policy, verification_report)
        ver_report = (
            verification_report.model_copy(deep=True)
            if verification_report is not None
            else norm_policy.verification_report
        )

        elements = self.node_builder.build_policy_nodes(
            normalized_policy=norm_policy,
            verification_report=ver_report,
        )
        new_node_ids = {n.node_id for n in elements.nodes}

        # If this policy already exists in the graph, prune obsolete nodes/edges for it first
        if self.graph.has_node(elements.policy_node.node_id):
            self._prune_policy_state(policy_id=elements.policy_id, keep_node_ids=new_node_ids)

        for node in elements.nodes:
            self._upsert_node(node)

        # Keep lookup tables synced with upserted node models for cross-policy matching edges
        for (stmt_id, field_path), node in elements.statement_nodes_by_key.items():
            current = self.graph.nodes[node.node_id]["model"]
            self._statement_lookup_by_key[(elements.policy_id, stmt_id, field_path)] = current
            self._statement_lookup_by_id[(elements.policy_id, stmt_id)] = current

        relationships = self.relationship_builder.build_policy_relationships(
            normalized_policy=norm_policy,
            elements=elements,
        )
        for rel in relationships:
            self._upsert_relationship(rel)

        return elements

    def _prune_policy_state(self, policy_id: str, keep_node_ids: set[str]) -> None:
        """Remove obsolete nodes and intra-policy edges when updating an existing policy."""
        # 1. Remove all intra-policy edges previously owned by `policy_id`.
        edges_to_remove = [
            (u, v, key)
            for u, v, key, data in self.graph.edges(keys=True, data=True)
            if isinstance(data.get("model"), GraphRelationship)
            and data["model"].source_policy_id == policy_id
        ]
        for u, v, key in edges_to_remove:
            self.graph.remove_edge(u, v, key=key)

        # 2. Identify policy-exclusive obsolete nodes (statements, evidence, metrics, uncertain)
        #    and remove `policy_id` from shared concept nodes.
        nodes_to_remove: list[str] = []
        for node_id, data in list(self.graph.nodes(data=True)):
            model = data.get("model")
            if not isinstance(model, GraphNode):
                continue

            is_shared_concept = (
                model.node_type
                in (
                    NodeType.CLINICAL_CONDITION,
                    NodeType.PROCEDURE,
                    NodeType.TREATMENT,
                )
                and not model.attributes.get("uncertain", False)
            )

            if is_shared_concept:
                ref_ids = [
                    pid
                    for pid in model.attributes.get("referencing_policy_ids", [])
                    if pid != policy_id
                ]
                other_policies_present = bool(ref_ids) or (
                    model.source_policy_id not in (policy_id, NOT_SPECIFIED)
                )
                if other_policies_present:
                    new_ev_refs = [
                        ref
                        for ref in model.evidence_references
                        if not (
                            ref.evidence_node_id
                            and ref.evidence_node_id.startswith(f"EVIDENCE::{policy_id}::")
                        )
                    ]
                    new_attrs = dict(model.attributes)
                    new_attrs["referencing_policy_ids"] = ref_ids
                    new_source_pid = (
                        ref_ids[0]
                        if model.source_policy_id == policy_id and ref_ids
                        else model.source_policy_id
                    )
                    updated = model.model_copy(
                        update={
                            "source_policy_id": new_source_pid,
                            "evidence_references": new_ev_refs,
                            "attributes": new_attrs,
                        }
                    )
                    self.graph.nodes[node_id]["model"] = updated
                    self.graph.nodes[node_id]["source_policy_id"] = new_source_pid
                elif node_id not in keep_node_ids:
                    nodes_to_remove.append(node_id)
            else:
                if model.source_policy_id == policy_id:
                    if node_id == f"POLICY::{policy_id}":
                        # Replace policy node cleanly from the updated policy payload
                        nodes_to_remove.append(node_id)
                    elif node_id not in keep_node_ids:
                        nodes_to_remove.append(node_id)
                    elif model.node_type not in (NodeType.EVIDENCE,):
                        # Refresh statement/metric node attributes cleanly from new payload
                        nodes_to_remove.append(node_id)

        for nid in nodes_to_remove:
            if self.graph.has_node(nid):
                self.graph.remove_node(nid)

        # 3. Clear stale statement lookup entries for `policy_id`.
        stale_keys = [k for k in self._statement_lookup_by_key if k[0] == policy_id]
        for k in stale_keys:
            del self._statement_lookup_by_key[k]
        stale_ids = [k for k in self._statement_lookup_by_id if k[0] == policy_id]
        for k in stale_ids:
            del self._statement_lookup_by_id[k]

    def add_matching_report(
        self,
        matching_report: PolicyMatchingReport,
    ) -> list[GraphRelationship]:
        """Add cross-policy relationships from a Module 4 `PolicyMatchingReport`."""
        report_copy = matching_report.model_copy(deep=True)
        rels = self.relationship_builder.build_matching_relationships(
            matching_report=report_copy,
            node_lookup_by_policy_key=self._statement_lookup_by_key,
            node_lookup_by_policy_id=self._statement_lookup_by_id,
        )
        for rel in rels:
            self._upsert_relationship(rel)
        return rels

    def validate(self) -> GraphValidationReport:
        """Validate the current NetworkX graph without silently dropping invalid entries."""
        return self.validator.validate_graph(self.graph)

    def to_serialized_graph(self, validate_before_export: bool = True) -> SerializedPolicyGraph:
        """Export the graph to a sorted, deterministic `SerializedPolicyGraph`."""
        validation = self.validate() if validate_before_export else None

        nodes = sorted(
            (
                data["model"]
                for _, data in self.graph.nodes(data=True)
                if isinstance(data.get("model"), GraphNode)
            ),
            key=lambda n: n.node_id,
        )
        relationships = sorted(
            (
                data["model"]
                for _, _, _, data in self.graph.edges(keys=True, data=True)
                if isinstance(data.get("model"), GraphRelationship)
            ),
            key=lambda r: r.relationship_id,
        )

        policy_ids = sorted(
            {
                n.source_policy_id
                for n in nodes
                if n.node_type == NodeType.POLICY and n.source_policy_id != NOT_SPECIFIED
            }
        )
        node_counts: dict[str, int] = {}
        for n in nodes:
            node_counts[n.node_type.value] = node_counts.get(n.node_type.value, 0) + 1

        rel_counts: dict[str, int] = {}
        for r in relationships:
            rel_counts[r.relationship_type.value] = (
                rel_counts.get(r.relationship_type.value, 0) + 1
            )

        summary = PolicyGraphSummary(
            total_nodes=len(nodes),
            total_relationships=len(relationships),
            policy_count=len(policy_ids),
            node_counts_by_type=dict(sorted(node_counts.items())),
            relationship_counts_by_type=dict(sorted(rel_counts.items())),
            manual_review_nodes_count=sum(1 for n in nodes if n.requires_manual_review),
            manual_review_relationships_count=sum(
                1 for r in relationships if r.requires_manual_review
            ),
        )

        return SerializedPolicyGraph(
            policy_ids=policy_ids,
            summary=summary,
            nodes=nodes,
            relationships=relationships,
            validation=validation,
        )

    def to_json(self, indent: int = 2, validate_before_export: bool = True) -> str:
        """Export the graph as deterministic JSON."""
        return self.to_serialized_graph(validate_before_export=validate_before_export).model_dump_json(
            indent=indent
        )

    def export_nodes_and_relationships(
        self,
        validate_before_export: bool = True,
    ) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
        """Export graph nodes and relationships as separate JSON-ready lists."""
        serialized = self.to_serialized_graph(validate_before_export=validate_before_export)
        return (
            [n.model_dump(mode="json") for n in serialized.nodes],
            [r.model_dump(mode="json") for r in serialized.relationships],
        )

    @classmethod
    def from_serialized_graph(cls, serialized: SerializedPolicyGraph) -> "GraphConstructor":
        """Reconstruct a `GraphConstructor` and `MultiDiGraph` from validated serialized data."""
        constructor = cls()
        for node in serialized.nodes:
            constructor._upsert_node(node.model_copy(deep=True))
            if node.statement_id:
                field_path = str(node.attributes.get("field_path", NOT_SPECIFIED))
                constructor._statement_lookup_by_key[
                    (node.source_policy_id, node.statement_id, field_path)
                ] = node
                constructor._statement_lookup_by_id.setdefault(
                    (node.source_policy_id, node.statement_id), node
                )
        for rel in serialized.relationships:
            constructor._upsert_relationship(rel.model_copy(deep=True))
        return constructor

    @classmethod
    def from_json(cls, raw_json: str) -> "GraphConstructor":
        """Reconstruct a `GraphConstructor` from a JSON string."""
        parsed = SerializedPolicyGraph.model_validate(json.loads(raw_json))
        return cls.from_serialized_graph(parsed)

    def _upsert_node(self, node: GraphNode) -> None:
        if self.graph.has_node(node.node_id):
            existing = self.graph.nodes[node.node_id].get("model")
            if isinstance(existing, GraphNode):
                merged = self.node_builder.merge_nodes(existing, node)
                self.graph.nodes[node.node_id]["model"] = merged
                self.graph.nodes[node.node_id]["node_type"] = merged.node_type.value
                self.graph.nodes[node.node_id]["display_name"] = merged.display_name
                self.graph.nodes[node.node_id]["source_policy_id"] = merged.source_policy_id
                return
        self.graph.add_node(
            node.node_id,
            model=node,
            node_type=node.node_type.value,
            display_name=node.display_name,
            source_policy_id=node.source_policy_id,
        )

    def _upsert_relationship(self, rel: GraphRelationship) -> None:
        if self.graph.has_edge(rel.source_node_id, rel.target_node_id, key=rel.relationship_id):
            return
        self.graph.add_edge(
            rel.source_node_id,
            rel.target_node_id,
            key=rel.relationship_id,
            model=rel,
            relationship_type=rel.relationship_type.value,
            source_policy_id=rel.source_policy_id,
        )

    def _ensure_normalized(
        self,
        policy: NormalizedPolicyResult | ExtractedPolicy,
        verification_report: Optional[VerificationReport] = None,
    ) -> NormalizedPolicyResult:
        if isinstance(policy, NormalizedPolicyResult):
            if verification_report is not None and policy.verification_report is None:
                return self.normalizer.normalize_policy(
                    policy.extracted_policy,
                    verification_report=verification_report,
                )
            return policy.model_copy(deep=True)
        return self.normalizer.normalize_policy(
            policy,
            verification_report=verification_report,
        )


class PolicyGraphBuilder:
    """High-level public entrypoint for building a validated Module 5 Policy Reasoning Graph."""

    def __init__(self, constructor: Optional[GraphConstructor] = None) -> None:
        self._constructor_template = constructor

    def build_graph(
        self,
        normalized_policies: (
            NormalizedPolicyResult
            | ExtractedPolicy
            | Sequence[NormalizedPolicyResult | ExtractedPolicy]
            | None
        ),
        matching_report: (
            PolicyMatchingReport | Sequence[PolicyMatchingReport] | None
        ) = None,
        verification_reports: (
            VerificationReport
            | Sequence[VerificationReport]
            | dict[str, VerificationReport]
            | None
        ) = None,
    ) -> PolicyGraphBuildResult:
        """Build a validated Policy Reasoning Graph from Modules 1–4 outputs."""
        constructor = self._constructor_template or GraphConstructor()

        policies_list: list[NormalizedPolicyResult | ExtractedPolicy]
        if normalized_policies is None:
            policies_list = []
        elif isinstance(normalized_policies, (NormalizedPolicyResult, ExtractedPolicy)):
            policies_list = [normalized_policies]
        else:
            policies_list = list(normalized_policies)

        ver_by_policy_id: dict[str, VerificationReport] = {}
        if isinstance(verification_reports, VerificationReport):
            ver_by_policy_id[verification_reports.policy_id] = verification_reports
        elif isinstance(verification_reports, dict):
            ver_by_policy_id.update(verification_reports)
        elif verification_reports is not None:
            for vr in verification_reports:
                ver_by_policy_id[vr.policy_id] = vr

        for pol in policies_list:
            pid = (
                pol.policy_id
                if isinstance(pol, NormalizedPolicyResult)
                else pol.metadata.policy_id
            )
            ver_rep = ver_by_policy_id.get(pid)
            constructor.add_policy(pol, verification_report=ver_rep)

        if matching_report is not None:
            reports = (
                [matching_report]
                if isinstance(matching_report, PolicyMatchingReport)
                else list(matching_report)
            )
            for mr in reports:
                constructor.add_matching_report(mr)

        serialized = constructor.to_serialized_graph(validate_before_export=True)
        assert serialized.validation is not None
        return PolicyGraphBuildResult(
            graph=constructor.graph,
            serialized=serialized,
            validation=serialized.validation,
        )
