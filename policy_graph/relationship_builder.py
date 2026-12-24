"""Deterministic relationship builder for PolicyGraph Sentinel Module 5."""

from __future__ import annotations

import hashlib
from typing import Optional

from normalization.normalization_schema import NormalizedPolicyResult
from policy_graph.graph_schema import (
    EvidenceProvenanceRef,
    GraphNode,
    GraphRelationship,
    NodeType,
    RelationshipType,
)
from policy_graph.node_builder import BuiltPolicyElements
from policy_graph.provenance_manager import ProvenanceManager
from schemas.policy_schema import (
    NOT_SPECIFIED,
    AuthorizationRequiredStatus,
    CoverageStatus,
)
from semantic_matching.matching_schema import (
    MatchClassification,
    PolicyMatchingReport,
    StatementMatchResult,
)
from verification.verification_schema import VerificationStatus


def make_relationship_id(
    source_node_id: str,
    rel_type: RelationshipType,
    target_node_id: str,
    policy_id: str = NOT_SPECIFIED,
) -> str:
    """Create a deterministic, collision-resistant relationship identifier."""
    raw = f"{source_node_id}|{rel_type.value}|{target_node_id}|{policy_id}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()[:14]
    return f"REL::{digest}"


class RelationshipBuilder:
    """Creates grounded intra-policy and Module 4 cross-policy `GraphRelationship` edges."""

    def __init__(self, provenance_manager: Optional[ProvenanceManager] = None) -> None:
        self.provenance_manager = provenance_manager or ProvenanceManager()

    def build_policy_relationships(
        self,
        normalized_policy: NormalizedPolicyResult,
        elements: BuiltPolicyElements,
    ) -> list[GraphRelationship]:
        """Build intra-policy relationships strictly from extracted, verified, and normalized data."""
        rels_by_id: dict[str, GraphRelationship] = {}
        policy_id = elements.policy_id
        policy_node = elements.policy_node
        extracted = normalized_policy.extracted_policy

        def _add(rel: GraphRelationship) -> None:
            if rel.source_node_id == rel.target_node_id:
                return
            rels_by_id.setdefault(rel.relationship_id, rel)

        # 1. Policy -> Procedure (APPLIES_TO and optional COVERS / EXCLUDES)
        if elements.procedure_node is not None:
            proc_node = elements.procedure_node
            cov_status = extracted.coverage.status
            _add(
                self._make_rel(
                    source=policy_node.node_id,
                    target=proc_node.node_id,
                    rel_type=RelationshipType.APPLIES_TO,
                    policy_id=policy_id,
                    explanation=f"Policy '{policy_id}' applies to procedure '{proc_node.display_name}'.",
                    requires_manual_review=proc_node.requires_manual_review,
                )
            )
            if cov_status in (CoverageStatus.COVERED, CoverageStatus.CONDITIONAL):
                cov_ev = self.provenance_manager.build_evidence_refs(
                    policy_id, extracted.coverage.evidence
                )
                _add(
                    self._make_rel(
                        source=policy_node.node_id,
                        target=proc_node.node_id,
                        rel_type=RelationshipType.COVERS,
                        policy_id=policy_id,
                        evidence_refs=cov_ev,
                        explanation=(
                            f"Policy '{policy_id}' states coverage status '{cov_status.value}' "
                            f"for '{proc_node.display_name}'."
                        ),
                        attributes={"coverage_status": cov_status.value},
                        requires_manual_review=(
                            proc_node.requires_manual_review or extracted.requires_manual_review
                        ),
                    )
                )
            elif cov_status == CoverageStatus.NOT_COVERED:
                cov_ev = self.provenance_manager.build_evidence_refs(
                    policy_id, extracted.coverage.evidence
                )
                _add(
                    self._make_rel(
                        source=policy_node.node_id,
                        target=proc_node.node_id,
                        rel_type=RelationshipType.EXCLUDES,
                        policy_id=policy_id,
                        evidence_refs=cov_ev,
                        explanation=(
                            f"Policy '{policy_id}' states '{proc_node.display_name}' is not covered."
                        ),
                        attributes={"coverage_status": cov_status.value},
                    )
                )

        # Group statement nodes by type for policy-level connections
        eligibility_nodes: list[GraphNode] = []
        auth_requirement_nodes: list[GraphNode] = []

        for stmt_node in elements.statement_nodes_by_key.values():
            stmt = elements.source_statements_by_node_id[stmt_node.node_id]
            ev_refs = list(stmt_node.evidence_references)

            # Policy CONTAINS statement node
            _add(
                self._make_rel(
                    source=policy_node.node_id,
                    target=stmt_node.node_id,
                    rel_type=RelationshipType.CONTAINS,
                    policy_id=policy_id,
                    evidence_refs=ev_refs,
                    confidence_score=stmt_node.confidence_score,
                    explanation=f"Policy contains {stmt.category} statement '{stmt.statement_id}'.",
                    requires_manual_review=stmt_node.requires_manual_review,
                    provenance=stmt_node.provenance,
                )
            )

            if stmt_node.node_type == NodeType.ELIGIBILITY_CRITERION:
                eligibility_nodes.append(stmt_node)
            elif stmt_node.node_type == NodeType.AUTHORIZATION_REQUIREMENT and stmt.category in (
                "authorization_condition",
                "authorization_documentation",
            ):
                auth_requirement_nodes.append(stmt_node)
            elif stmt_node.node_type == NodeType.EXCLUSION:
                _add(
                    self._make_rel(
                        source=policy_node.node_id,
                        target=stmt_node.node_id,
                        rel_type=RelationshipType.EXCLUDES,
                        policy_id=policy_id,
                        evidence_refs=ev_refs,
                        confidence_score=stmt_node.confidence_score,
                        explanation=f"Policy excludes: {stmt_node.display_name}",
                        requires_manual_review=stmt_node.requires_manual_review,
                        provenance=stmt_node.provenance,
                    )
                )

            # Statement -> Concept nodes
            concept_nodes = elements.statement_concept_links.get(stmt_node.node_id, [])
            condition_targets = [
                c for c in concept_nodes if c.node_type == NodeType.CLINICAL_CONDITION
            ]
            treatment_nodes = [c for c in concept_nodes if c.node_type == NodeType.TREATMENT]

            for c_node in concept_nodes:
                if c_node.node_type == NodeType.TREATMENT:
                    rel_type = RelationshipType.TREATS
                    expl = f"Statement references treatment '{c_node.display_name}'."
                else:
                    rel_type = RelationshipType.APPLIES_TO
                    expl = f"Statement applies to {c_node.node_type.value.lower()} '{c_node.display_name}'."
                _add(
                    self._make_rel(
                        source=stmt_node.node_id,
                        target=c_node.node_id,
                        rel_type=rel_type,
                        policy_id=policy_id,
                        evidence_refs=ev_refs,
                        confidence_score=c_node.confidence_score,
                        explanation=expl,
                        requires_manual_review=(
                            stmt_node.requires_manual_review or c_node.requires_manual_review
                        ),
                        review_reasons=list(c_node.review_reasons),
                    )
                )

            # Treatment -> Clinical Condition links when both appear in the same statement
            for tx_node in treatment_nodes:
                for cond_node in condition_targets:
                    _add(
                        self._make_rel(
                            source=tx_node.node_id,
                            target=cond_node.node_id,
                            rel_type=RelationshipType.TREATS,
                            policy_id=policy_id,
                            evidence_refs=ev_refs,
                            explanation=(
                                f"Treatment '{tx_node.display_name}' referenced in relation to "
                                f"'{cond_node.display_name}'."
                            ),
                            requires_manual_review=(
                                tx_node.requires_manual_review or cond_node.requires_manual_review
                            ),
                        )
                    )

            # Statement -> Metric nodes (HAS_DURATION / HAS_THRESHOLD)
            for m_node, edge_kind in elements.statement_metric_links.get(stmt_node.node_id, []):
                rel_type = (
                    RelationshipType.HAS_DURATION
                    if edge_kind == "HAS_DURATION"
                    else RelationshipType.HAS_THRESHOLD
                )
                _add(
                    self._make_rel(
                        source=stmt_node.node_id,
                        target=m_node.node_id,
                        rel_type=rel_type,
                        policy_id=policy_id,
                        evidence_refs=ev_refs,
                        explanation=f"Statement specifies metric '{m_node.display_name}'.",
                        requires_manual_review=stmt_node.requires_manual_review,
                    )
                )

            # Statement -> Evidence nodes (SUPPORTED_BY and VERIFIED_BY)
            for ev_node in elements.statement_evidence_links.get(stmt_node.node_id, []):
                ev_verified = ev_node.attributes.get("verified_in_source")
                _add(
                    self._make_rel(
                        source=stmt_node.node_id,
                        target=ev_node.node_id,
                        rel_type=RelationshipType.SUPPORTED_BY,
                        policy_id=policy_id,
                        evidence_refs=list(ev_node.evidence_references),
                        confidence_score=stmt_node.confidence_score,
                        explanation="Statement cites supporting policy evidence quotation.",
                        requires_manual_review=(
                            stmt_node.requires_manual_review or (ev_verified is False)
                        ),
                    )
                )

                # Emit VERIFIED_BY only when Module 2 verification exists for this statement.
                if stmt.verification_result is not None:
                    ver_status = stmt.verification_result.verification_status
                    ver_uncertain = ver_status in (
                        VerificationStatus.INSUFFICIENT,
                        VerificationStatus.CONTRADICTED,
                        VerificationStatus.PARTIALLY_SUPPORTED,
                    )
                    _add(
                        self._make_rel(
                            source=stmt_node.node_id,
                            target=ev_node.node_id,
                            rel_type=RelationshipType.VERIFIED_BY,
                            policy_id=policy_id,
                            evidence_refs=list(ev_node.evidence_references),
                            confidence_score=stmt.verification_result.confidence_score,
                            explanation=(
                                f"Module 2 verification status: {ver_status.value}."
                            ),
                            attributes={"verification_status": ver_status.value},
                            requires_manual_review=(
                                stmt.verification_result.requires_manual_review or ver_uncertain
                            ),
                            review_reasons=list(stmt.verification_result.review_reasons),
                            provenance=stmt_node.provenance,
                        )
                    )

        # Policy -> EligibilityCriterion (REQUIRES at policy scope, matching Module 1 structure)
        for elig_node in eligibility_nodes:
            _add(
                self._make_rel(
                    source=policy_node.node_id,
                    target=elig_node.node_id,
                    rel_type=RelationshipType.REQUIRES,
                    policy_id=policy_id,
                    evidence_refs=list(elig_node.evidence_references),
                    explanation=(
                        f"Policy '{policy_id}' requires eligibility criterion "
                        f"'{elig_node.statement_id}'."
                    ),
                    attributes={"scope": "policy_level"},
                    requires_manual_review=(
                        policy_node.requires_manual_review or elig_node.requires_manual_review
                    ),
                )
            )

        # Policy -> AuthorizationRequirement (REQUIRES_AUTHORIZATION for conditions/docs only)
        if extracted.authorization.required in (
            AuthorizationRequiredStatus.YES,
            AuthorizationRequiredStatus.CONDITIONAL,
        ):
            for auth_node in auth_requirement_nodes:
                _add(
                    self._make_rel(
                        source=policy_node.node_id,
                        target=auth_node.node_id,
                        rel_type=RelationshipType.REQUIRES_AUTHORIZATION,
                        policy_id=policy_id,
                        evidence_refs=list(auth_node.evidence_references),
                        explanation=(
                            f"Policy '{policy_id}' requires authorization rule "
                            f"'{auth_node.statement_id}'."
                        ),
                        attributes={
                            "scope": "policy_level",
                            "authorization_required": extracted.authorization.required.value,
                        },
                        requires_manual_review=(
                            policy_node.requires_manual_review or auth_node.requires_manual_review
                        ),
                    )
                )

        return list(rels_by_id.values())

    def build_matching_relationships(
        self,
        matching_report: PolicyMatchingReport,
        node_lookup_by_policy_key: dict[tuple[str, str, str], GraphNode],
        node_lookup_by_policy_id: dict[tuple[str, str], GraphNode],
    ) -> list[GraphRelationship]:
        """Convert Module 4 `PolicyMatchingReport` results into cross-policy graph edges."""
        rels_by_id: dict[str, GraphRelationship] = {}

        for match in matching_report.matches:
            src_node = node_lookup_by_policy_key.get(
                (match.policy_a_id, match.statement_a_id, match.provenance_a.field_path)
            ) or node_lookup_by_policy_id.get((match.policy_a_id, match.statement_a_id))
            tgt_node = node_lookup_by_policy_key.get(
                (match.policy_b_id, match.statement_b_id, match.provenance_b.field_path)
            ) or node_lookup_by_policy_id.get((match.policy_b_id, match.statement_b_id))

            if src_node is None or tgt_node is None or src_node.node_id == tgt_node.node_id:
                continue

            rel_type, manual_review = self._map_classification_to_relationship(
                match=match,
                src_node=src_node,
                tgt_node=tgt_node,
            )
            provenance = self.provenance_manager.build_match_provenance(match)
            rel_id = make_relationship_id(
                src_node.node_id,
                rel_type,
                tgt_node.node_id,
                f"{match.policy_a_id}->{match.policy_b_id}::{match.match_id}",
            )
            rels_by_id.setdefault(
                rel_id,
                GraphRelationship(
                    relationship_id=rel_id,
                    source_node_id=src_node.node_id,
                    target_node_id=tgt_node.node_id,
                    relationship_type=rel_type,
                    source_policy_id=f"{match.policy_a_id}->{match.policy_b_id}",
                    evidence_references=list(provenance.evidence_refs),
                    confidence_score=match.overall_confidence_score,
                    confidence_is_calibrated=False,
                    explanation="; ".join(match.classification_reasons)
                    or f"Module 4 match classification: {match.classification.value}",
                    attributes={
                        "match_id": match.match_id,
                        "match_classification": match.classification.value,
                        "semantic_similarity_score": match.semantic_similarity_score,
                        "matching_conditions": list(match.matching_conditions),
                        "identified_differences": list(match.identified_differences),
                    },
                    requires_manual_review=manual_review,
                    review_reasons=list(match.classification_reasons) if manual_review else [],
                    provenance=provenance,
                ),
            )

        return list(rels_by_id.values())

    @staticmethod
    def _map_classification_to_relationship(
        match: StatementMatchResult,
        src_node: GraphNode,
        tgt_node: GraphNode,
    ) -> tuple[RelationshipType, bool]:
        cls = match.classification
        endpoint_uncertain = (
            src_node.requires_manual_review
            or tgt_node.requires_manual_review
            or src_node.verification_status
            in (VerificationStatus.INSUFFICIENT, VerificationStatus.CONTRADICTED)
            or tgt_node.verification_status
            in (VerificationStatus.INSUFFICIENT, VerificationStatus.CONTRADICTED)
        )

        if cls in (MatchClassification.EXACT_MATCH, MatchClassification.SEMANTICALLY_EQUIVALENT):
            if endpoint_uncertain or match.requires_manual_review:
                # Never represent an unverified/uncertain match as an established equivalence or confirmed link.
                return RelationshipType.UNRESOLVED_MATCH, True
            return RelationshipType.SEMANTICALLY_MATCHES, False

        if cls == MatchClassification.PARTIALLY_EQUIVALENT:
            return RelationshipType.PARTIALLY_MATCHES, (
                match.requires_manual_review or endpoint_uncertain
            )

        if cls == MatchClassification.RELATED_BUT_NOT_EQUIVALENT:
            return RelationshipType.RELATED_TO, (
                match.requires_manual_review or endpoint_uncertain
            )

        if cls == MatchClassification.NOT_EQUIVALENT:
            return RelationshipType.DIFFERS_FROM, match.requires_manual_review

        # REQUIRES_MANUAL_REVIEW or INSUFFICIENT_INFORMATION: never imply confirmed relatedness.
        return RelationshipType.UNRESOLVED_MATCH, True

    @staticmethod
    def _make_rel(
        source: str,
        target: str,
        rel_type: RelationshipType,
        policy_id: str,
        explanation: str,
        evidence_refs: Optional[list[EvidenceProvenanceRef]] = None,
        confidence_score: Optional[float] = None,
        attributes: Optional[dict[str, object]] = None,
        requires_manual_review: bool = False,
        review_reasons: Optional[list[str]] = None,
        provenance: Optional[object] = None,
    ) -> GraphRelationship:
        return GraphRelationship(
            relationship_id=make_relationship_id(source, rel_type, target, policy_id),
            source_node_id=source,
            target_node_id=target,
            relationship_type=rel_type,
            source_policy_id=policy_id,
            evidence_references=list(evidence_refs or []),
            confidence_score=confidence_score,
            confidence_is_calibrated=False,
            explanation=explanation,
            attributes=dict(attributes or {}),
            requires_manual_review=requires_manual_review,
            review_reasons=list(review_reasons or []),
            provenance=provenance,  # type: ignore[arg-type]
        )
