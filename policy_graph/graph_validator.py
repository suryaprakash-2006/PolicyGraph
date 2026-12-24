"""Comprehensive structural and semantic validator for Module 5 Policy Reasoning Graph."""

from __future__ import annotations

import networkx as nx

from policy_graph.graph_schema import (
    GraphNode,
    GraphRelationship,
    GraphValidationIssue,
    GraphValidationReport,
    NodeType,
    RelationshipType,
    SerializedPolicyGraph,
)
from schemas.policy_schema import NOT_SPECIFIED
from semantic_matching.matching_schema import MatchClassification
from verification.verification_schema import VerificationStatus

_STATEMENT_NODE_TYPES: frozenset[NodeType] = frozenset(
    {
        NodeType.COVERAGE_REQUIREMENT,
        NodeType.ELIGIBILITY_CRITERION,
        NodeType.AUTHORIZATION_REQUIREMENT,
        NodeType.EXCLUSION,
        NodeType.PAYMENT_CONDITION,
        NodeType.POLICY_STATEMENT,
    }
)


class GraphValidator:
    """Validates graph integrity, provenance, ownership, and safety invariants.

    Never silently deletes invalid nodes or edges; reports structured errors and warnings.
    """

    def validate_graph(self, graph: nx.MultiDiGraph) -> GraphValidationReport:
        """Validate a NetworkX `MultiDiGraph` containing `GraphNode` and `GraphRelationship` models."""
        nodes: list[GraphNode] = []
        relationships: list[GraphRelationship] = []
        errors: list[GraphValidationIssue] = []

        for node_id, data in graph.nodes(data=True):
            model = data.get("model")
            if isinstance(model, GraphNode):
                nodes.append(model)
            else:
                errors.append(
                    GraphValidationIssue(
                        severity="error",
                        code="MISSING_NODE_MODEL",
                        message=f"Graph node '{node_id}' is missing a validated GraphNode model.",
                        node_ids=[str(node_id)],
                    )
                )

        for u, v, key, data in graph.edges(keys=True, data=True):
            model = data.get("model")
            if isinstance(model, GraphRelationship):
                relationships.append(model)
            else:
                errors.append(
                    GraphValidationIssue(
                        severity="error",
                        code="MISSING_RELATIONSHIP_MODEL",
                        message=(
                            f"Graph edge '{key}' ({u} -> {v}) is missing a validated "
                            f"GraphRelationship model."
                        ),
                        node_ids=[str(u), str(v)],
                        relationship_ids=[str(key)],
                    )
                )

        return self.validate_elements(nodes=nodes, relationships=relationships, initial_errors=errors)

    def validate_serialized(self, serialized: SerializedPolicyGraph) -> GraphValidationReport:
        """Validate a `SerializedPolicyGraph` snapshot."""
        return self.validate_elements(
            nodes=serialized.nodes,
            relationships=serialized.relationships,
        )

    def validate_elements(
        self,
        nodes: list[GraphNode],
        relationships: list[GraphRelationship],
        initial_errors: list[GraphValidationIssue] | None = None,
    ) -> GraphValidationReport:
        """Run all 11 validation checks across node and relationship collections."""
        errors: list[GraphValidationIssue] = list(initial_errors or [])
        warnings: list[GraphValidationIssue] = []

        # 1. Duplicate node identifiers & 5. Required node attributes
        node_map: dict[str, GraphNode] = {}
        seen_node_ids: set[str] = set()
        for node in nodes:
            if node.node_id in seen_node_ids:
                errors.append(
                    GraphValidationIssue(
                        severity="error",
                        code="DUPLICATE_NODE_ID",
                        message=f"Duplicate node identifier '{node.node_id}'.",
                        node_ids=[node.node_id],
                    )
                )
            else:
                seen_node_ids.add(node.node_id)
                node_map[node.node_id] = node

            if not node.display_name.strip():
                errors.append(
                    GraphValidationIssue(
                        severity="error",
                        code="MISSING_REQUIRED_ATTRIBUTE",
                        message=f"Node '{node.node_id}' has blank display_name.",
                        node_ids=[node.node_id],
                    )
                )

            if node.node_type == NodeType.POLICY and node.source_policy_id == NOT_SPECIFIED:
                warnings.append(
                    GraphValidationIssue(
                        severity="warning",
                        code="MISSING_POLICY_ID",
                        message=f"Policy node '{node.node_id}' has source_policy_id='not_specified'.",
                        node_ids=[node.node_id],
                    )
                )

            if node.node_type == NodeType.EVIDENCE and not (
                node.attributes.get("quote") or node.evidence_references
            ):
                errors.append(
                    GraphValidationIssue(
                        severity="error",
                        code="MISSING_REQUIRED_ATTRIBUTE",
                        message=f"Evidence node '{node.node_id}' is missing quote/evidence data.",
                        node_ids=[node.node_id],
                    )
                )

            # 6. Evidence references pointing to nonexistent EVIDENCE nodes
            for ref in node.evidence_references:
                if ref.evidence_node_id and ref.evidence_node_id not in node_map:
                    # Wait until all nodes are indexed (handled below in second pass).
                    pass

        # Second pass for evidence ref integrity and missing provenance (checks 6 & 10)
        for node in nodes:
            for ref in node.evidence_references:
                if ref.evidence_node_id and ref.evidence_node_id not in node_map:
                    errors.append(
                        GraphValidationIssue(
                            severity="error",
                            code="DANGLING_EVIDENCE_REFERENCE",
                            message=(
                                f"Node '{node.node_id}' references missing EVIDENCE node "
                                f"'{ref.evidence_node_id}'."
                            ),
                            node_ids=[node.node_id, ref.evidence_node_id],
                        )
                    )

            if node.node_type in _STATEMENT_NODE_TYPES:
                if not node.evidence_references or node.provenance is None:
                    warnings.append(
                        GraphValidationIssue(
                            severity="warning",
                            code="MISSING_PROVENANCE",
                            message=(
                                f"Statement node '{node.node_id}' ({node.node_type.value}) is "
                                f"missing supporting evidence references or provenance."
                            ),
                            node_ids=[node.node_id],
                        )
                    )

        # 2. Duplicate relationship identifiers & 3, 4, 7, 8, 9, 11 relationship checks
        seen_rel_ids: set[str] = set()
        for rel in relationships:
            if rel.relationship_id in seen_rel_ids:
                errors.append(
                    GraphValidationIssue(
                        severity="error",
                        code="DUPLICATE_RELATIONSHIP_ID",
                        message=f"Duplicate relationship identifier '{rel.relationship_id}'.",
                        relationship_ids=[rel.relationship_id],
                    )
                )
            seen_rel_ids.add(rel.relationship_id)

            # 4. Invalid relationship type
            if not isinstance(rel.relationship_type, RelationshipType):
                try:
                    RelationshipType(rel.relationship_type)
                except ValueError:
                    errors.append(
                        GraphValidationIssue(
                            severity="error",
                            code="INVALID_RELATIONSHIP_TYPE",
                            message=f"Invalid relationship type '{rel.relationship_type}'.",
                            relationship_ids=[rel.relationship_id],
                        )
                    )
                    continue

            # 3. References nonexistent nodes
            src = node_map.get(rel.source_node_id)
            tgt = node_map.get(rel.target_node_id)
            if src is None or tgt is None:
                missing = [
                    nid
                    for nid, obj in ((rel.source_node_id, src), (rel.target_node_id, tgt))
                    if obj is None
                ]
                errors.append(
                    GraphValidationIssue(
                        severity="error",
                        code="MISSING_NODE_REFERENCE",
                        message=(
                            f"Relationship '{rel.relationship_id}' references nonexistent node(s): "
                            f"{', '.join(missing)}."
                        ),
                        node_ids=missing,
                        relationship_ids=[rel.relationship_id],
                    )
                )
                continue

            # 8. Self-referencing relationship
            if rel.source_node_id == rel.target_node_id:
                errors.append(
                    GraphValidationIssue(
                        severity="error",
                        code="SELF_REFERENCING_RELATIONSHIP",
                        message=(
                            f"Relationship '{rel.relationship_id}' ({rel.relationship_type.value}) "
                            f"references the same source and target node '{rel.source_node_id}'."
                        ),
                        node_ids=[rel.source_node_id],
                        relationship_ids=[rel.relationship_id],
                    )
                )

            # 7. Incorrect policy ownership on CONTAINS / EXCLUDES edges
            if rel.relationship_type in (RelationshipType.CONTAINS, RelationshipType.EXCLUDES):
                if (
                    src.node_type == NodeType.POLICY
                    and tgt.node_type in _STATEMENT_NODE_TYPES | {NodeType.CLINICAL_METRIC}
                    and src.source_policy_id != NOT_SPECIFIED
                    and tgt.source_policy_id != NOT_SPECIFIED
                    and src.source_policy_id != tgt.source_policy_id
                ):
                    errors.append(
                        GraphValidationIssue(
                            severity="error",
                            code="INVALID_POLICY_OWNERSHIP",
                            message=(
                                f"Policy '{src.source_policy_id}' cannot {rel.relationship_type.value} "
                                f"statement '{tgt.node_id}' belonging to policy '{tgt.source_policy_id}'."
                            ),
                            node_ids=[src.node_id, tgt.node_id],
                            relationship_ids=[rel.relationship_id],
                        )
                    )

            # 9. Unsupported equivalence relationships
            if rel.relationship_type == RelationshipType.SEMANTICALLY_MATCHES:
                match_cls = rel.provenance.matching_classification if rel.provenance else None
                valid_cls = match_cls in (
                    MatchClassification.EXACT_MATCH,
                    MatchClassification.SEMANTICALLY_EQUIVALENT,
                )
                if not valid_cls:
                    errors.append(
                        GraphValidationIssue(
                            severity="error",
                            code="UNSUPPORTED_EQUIVALENCE",
                            message=(
                                f"SEMANTICALLY_MATCHES relationship '{rel.relationship_id}' lacks "
                                f"Module 4 EXACT_MATCH or SEMANTICALLY_EQUIVALENT provenance."
                            ),
                            node_ids=[src.node_id, tgt.node_id],
                            relationship_ids=[rel.relationship_id],
                        )
                    )
                if (
                    src.requires_manual_review
                    or tgt.requires_manual_review
                    or src.verification_status
                    in (VerificationStatus.INSUFFICIENT, VerificationStatus.CONTRADICTED)
                    or tgt.verification_status
                    in (VerificationStatus.INSUFFICIENT, VerificationStatus.CONTRADICTED)
                ):
                    errors.append(
                        GraphValidationIssue(
                            severity="error",
                            code="UNCERTAIN_NODE_AS_EQUIVALENT",
                            message=(
                                f"SEMANTICALLY_MATCHES relationship '{rel.relationship_id}' connects "
                                f"uncertain or unverified node(s) as equivalent."
                            ),
                            node_ids=[src.node_id, tgt.node_id],
                            relationship_ids=[rel.relationship_id],
                        )
                    )

            # 11. Uncertain/contradicted node connected via VERIFIED_BY or UNRESOLVED_MATCH without manual review flag
            if rel.relationship_type == RelationshipType.VERIFIED_BY:
                if (
                    src.verification_status
                    in (VerificationStatus.CONTRADICTED, VerificationStatus.INSUFFICIENT)
                    or src.requires_manual_review
                ) and not rel.requires_manual_review:
                    errors.append(
                        GraphValidationIssue(
                            severity="error",
                            code="UNCERTAIN_VERIFICATION_UNFLAGGED",
                            message=(
                                f"VERIFIED_BY relationship '{rel.relationship_id}' represents an "
                                f"uncertain/contradicted statement without requires_manual_review=True."
                            ),
                            node_ids=[src.node_id, tgt.node_id],
                            relationship_ids=[rel.relationship_id],
                        )
                    )

            if rel.relationship_type == RelationshipType.UNRESOLVED_MATCH and not rel.requires_manual_review:
                errors.append(
                    GraphValidationIssue(
                        severity="error",
                        code="UNRESOLVED_MATCH_UNFLAGGED",
                        message=(
                            f"UNRESOLVED_MATCH relationship '{rel.relationship_id}' must set "
                            f"requires_manual_review=True."
                        ),
                        node_ids=[src.node_id, tgt.node_id],
                        relationship_ids=[rel.relationship_id],
                    )
                )

            # Evidence ref integrity on relationships
            for ref in rel.evidence_references:
                if ref.evidence_node_id and ref.evidence_node_id not in node_map:
                    errors.append(
                        GraphValidationIssue(
                            severity="error",
                            code="DANGLING_RELATIONSHIP_EVIDENCE",
                            message=(
                                f"Relationship '{rel.relationship_id}' references missing EVIDENCE "
                                f"node '{ref.evidence_node_id}'."
                            ),
                            node_ids=[ref.evidence_node_id],
                            relationship_ids=[rel.relationship_id],
                        )
                    )

        affected_nodes: list[str] = []
        affected_rels: list[str] = []
        recommendations: list[str] = []

        for issue in errors + warnings:
            for nid in issue.node_ids:
                if nid not in affected_nodes:
                    affected_nodes.append(nid)
            for rid in issue.relationship_ids:
                if rid not in affected_rels:
                    affected_rels.append(rid)
            if issue.requires_manual_review and issue.message not in recommendations:
                recommendations.append(issue.message)

        if errors:
            status = "invalid"
        elif warnings:
            status = "valid_with_warnings"
        else:
            status = "valid"

        return GraphValidationReport(
            is_valid=len(errors) == 0,
            status=status,
            errors=errors,
            warnings=warnings,
            affected_node_ids=affected_nodes,
            affected_relationship_ids=affected_rels,
            manual_review_recommendations=recommendations,
        )
