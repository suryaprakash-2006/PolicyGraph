"""Cross-module provenance tracker for PolicyGraph Sentinel Module 7.

Preserves complete traceability across Modules 1–6 (original evidence quotes,
page/section metadata, Module 2 verification results, Module 3 normalization
mappings, Module 4 matching records, Module 5 graph nodes/relationships, and
Module 6 rule IDs/evaluation statuses) without fabricating missing fields.
"""

from __future__ import annotations

from typing import Any, Optional, Sequence

import networkx as nx

from contradiction_detection.contradiction_schema import (
    ComparisonContext,
    EvidenceReference,
)
from policy_graph.graph_schema import (
    GraphNode,
    GraphRelationship,
    NodeType,
    RelationshipType,
    SerializedPolicyGraph,
)
from rule_engine.rule_schema import (
    EngineEvaluationReport,
    PolicyEvaluationReport,
    PolicyRule,
    RuleEvaluationResult,
)
from schemas.policy_schema import NOT_SPECIFIED, Evidence
from semantic_matching.matching_schema import (
    StatementEvidenceProvenance,
    StatementMatchResult,
)
from verification.verification_schema import VerificationStatus


class GraphRuleIndex:
    """Read-only lookup index built once per comparison over Modules 5–6 inputs."""

    def __init__(
        self,
        policy_graph: Optional[Any] = None,
        rule_reports: Optional[
            EngineEvaluationReport
            | PolicyEvaluationReport
            | Sequence[PolicyEvaluationReport]
        ] = None,
        rules: Optional[Sequence[PolicyRule]] = None,
    ) -> None:
        self.nodes_by_id: dict[str, GraphNode] = {}
        self.stmt_nodes_by_policy_and_id: dict[tuple[str, str], GraphNode] = {}
        self.stmt_nodes_by_policy_and_text: dict[tuple[str, str], GraphNode] = {}
        self.outgoing_rels: dict[str, list[GraphRelationship]] = {}
        self.cross_policy_rels: list[GraphRelationship] = []
        self.rules_by_stmt_node: dict[str, PolicyRule] = {}
        self.rules_by_policy_and_text: dict[tuple[str, str], PolicyRule] = {}
        self.eval_by_rule_id: dict[str, RuleEvaluationResult] = {}
        self.eval_by_policy_and_text: dict[tuple[str, str], RuleEvaluationResult] = {}

        self._index_graph(policy_graph)
        self._index_rules(rules or [])
        self._index_rule_reports(rule_reports)

    def _index_graph(self, policy_graph: Optional[Any]) -> None:
        if policy_graph is None:
            return
        serialized: Optional[SerializedPolicyGraph] = None
        if hasattr(policy_graph, "serialized") and isinstance(
            policy_graph.serialized, SerializedPolicyGraph
        ):
            serialized = policy_graph.serialized
        elif isinstance(policy_graph, SerializedPolicyGraph):
            serialized = policy_graph

        if serialized is not None:
            nodes = serialized.nodes
            rels = serialized.relationships
        elif isinstance(policy_graph, nx.MultiDiGraph):
            nodes = [
                data["node"]
                for _, data in policy_graph.nodes(data=True)
                if isinstance(data.get("node"), GraphNode)
            ]
            rels = [
                data["relationship"]
                for _, _, _, data in policy_graph.edges(keys=True, data=True)
                if isinstance(data.get("relationship"), GraphRelationship)
            ]
        else:
            return

        for node in nodes:
            self.nodes_by_id[node.node_id] = node
            if node.statement_id:
                self.stmt_nodes_by_policy_and_id[
                    (node.source_policy_id, node.statement_id)
                ] = node
            for orig in node.original_terminology:
                self.stmt_nodes_by_policy_and_text[
                    (node.source_policy_id, orig.strip().lower())
                ] = node
            self.stmt_nodes_by_policy_and_text[
                (node.source_policy_id, node.display_name.strip().lower())
            ] = node

        cross_types = {
            RelationshipType.SEMANTICALLY_MATCHES,
            RelationshipType.PARTIALLY_MATCHES,
            RelationshipType.RELATED_TO,
            RelationshipType.DIFFERS_FROM,
            RelationshipType.UNRESOLVED_MATCH,
        }
        for rel in rels:
            self.outgoing_rels.setdefault(rel.source_node_id, []).append(rel)
            if rel.relationship_type in cross_types:
                self.cross_policy_rels.append(rel)

    def _index_rules(self, rules: Sequence[PolicyRule]) -> None:
        for rule in rules:
            for nid in rule.source_graph_node_ids:
                if nid.startswith("STMT::") or nid.startswith("METRIC::"):
                    self.rules_by_stmt_node[nid] = rule
            self.rules_by_policy_and_text[
                (rule.source_policy_id, rule.original_statement.strip().lower())
            ] = rule

    def _index_rule_reports(self, rule_reports: Optional[Any]) -> None:
        if rule_reports is None:
            return
        reports: list[PolicyEvaluationReport] = []
        if isinstance(rule_reports, EngineEvaluationReport):
            reports = list(rule_reports.policy_reports)
        elif isinstance(rule_reports, PolicyEvaluationReport):
            reports = [rule_reports]
        elif isinstance(rule_reports, Sequence):
            reports = [r for r in rule_reports if isinstance(r, PolicyEvaluationReport)]

        for rep in reports:
            for res in rep.results:
                self.eval_by_rule_id[res.rule_id] = res
                self.eval_by_policy_and_text[
                    (res.policy_id, res.original_statement.strip().lower())
                ] = res

    def find_statement_node(
        self, policy_id: str, statement_id: str, original_text: str
    ) -> Optional[GraphNode]:
        if statement_id and statement_id != NOT_SPECIFIED:
            hit = self.stmt_nodes_by_policy_and_id.get((policy_id, statement_id))
            if hit is not None:
                return hit
        return self.stmt_nodes_by_policy_and_text.get(
            (policy_id, original_text.strip().lower())
        )

    def find_rule(
        self,
        policy_id: str,
        statement_node: Optional[GraphNode],
        original_text: str,
    ) -> Optional[PolicyRule]:
        if statement_node is not None and statement_node.node_id in self.rules_by_stmt_node:
            return self.rules_by_stmt_node[statement_node.node_id]
        return self.rules_by_policy_and_text.get(
            (policy_id, original_text.strip().lower())
        )

    def find_rule_evaluation(
        self,
        policy_id: str,
        rule: Optional[PolicyRule],
        original_text: str,
    ) -> Optional[RuleEvaluationResult]:
        if rule is not None and rule.rule_id in self.eval_by_rule_id:
            return self.eval_by_rule_id[rule.rule_id]
        return self.eval_by_policy_and_text.get(
            (policy_id, original_text.strip().lower())
        )

    def linked_child_nodes(self, stmt_node: Optional[GraphNode]) -> list[GraphNode]:
        if stmt_node is None:
            return []
        children: list[GraphNode] = []
        for rel in self.outgoing_rels.get(stmt_node.node_id, []):
            tgt = self.nodes_by_id.get(rel.target_node_id)
            if tgt is not None:
                children.append(tgt)
        return children


class ProvenanceTracker:
    """Assembles evidence, verification, graph, normalization, and rule provenance."""

    def build_evidence_references(
        self,
        policy_a_id: str,
        statement_a_id: str,
        prov_a: Optional[StatementEvidenceProvenance],
        node_a: Optional[GraphNode],
        rule_a: Optional[PolicyRule],
        policy_b_id: str,
        statement_b_id: str,
        prov_b: Optional[StatementEvidenceProvenance],
        node_b: Optional[GraphNode],
        rule_b: Optional[PolicyRule],
    ) -> list[EvidenceReference]:
        """Collect deduplicated `EvidenceReference` items across both policies."""
        refs: list[EvidenceReference] = []
        seen: set[tuple[str, str, Optional[int], str]] = set()

        def _append_from_m1(
            pid: str, sid: str, items: Sequence[Evidence]
        ) -> None:
            for ev in items:
                key = (pid, ev.evidence_id or "", ev.page_number, ev.text)
                if key in seen:
                    continue
                seen.add(key)
                refs.append(
                    EvidenceReference(
                        evidence_id=ev.evidence_id,
                        policy_id=pid,
                        statement_id=sid,
                        quote=ev.text,
                        page_number=ev.page_number,
                        section=ev.section,
                        source_document_name=ev.source_document_name,
                        char_start=ev.char_start,
                        char_end=ev.char_end,
                        verified_in_source=ev.verified_in_source,
                    )
                )

        def _append_from_m5(
            pid: str, sid: str, node: Optional[GraphNode], rule: Optional[PolicyRule]
        ) -> None:
            m5_refs = list(node.evidence_references) if node is not None else []
            if rule is not None:
                m5_refs.extend(rule.evidence_references)
            for ref in m5_refs:
                key = (pid, ref.evidence_id or "", ref.page_number, ref.quote)
                if key in seen:
                    continue
                seen.add(key)
                refs.append(
                    EvidenceReference(
                        evidence_id=ref.evidence_id,
                        policy_id=pid,
                        statement_id=sid,
                        quote=ref.quote,
                        page_number=ref.page_number,
                        section=ref.section,
                        source_document_name=ref.source_document_name,
                        char_start=ref.char_start,
                        char_end=ref.char_end,
                        verified_in_source=ref.verified_in_source,
                    )
                )

        if prov_a is not None:
            _append_from_m1(policy_a_id, statement_a_id, prov_a.evidence)
        _append_from_m5(policy_a_id, statement_a_id, node_a, rule_a)
        if prov_b is not None:
            _append_from_m1(policy_b_id, statement_b_id, prov_b.evidence)
        _append_from_m5(policy_b_id, statement_b_id, node_b, rule_b)
        return refs

    def resolve_verification_statuses(
        self,
        prov_a: Optional[StatementEvidenceProvenance],
        node_a: Optional[GraphNode],
        rule_a: Optional[PolicyRule],
        eval_a: Optional[RuleEvaluationResult],
        prov_b: Optional[StatementEvidenceProvenance],
        node_b: Optional[GraphNode],
        rule_b: Optional[PolicyRule],
        eval_b: Optional[RuleEvaluationResult],
    ) -> tuple[
        Optional[VerificationStatus],
        Optional[VerificationStatus],
        list[str],
    ]:
        """Resolve verification status on each side without fabricating missing status."""
        ver_a = self._pick_status(prov_a, node_a, rule_a, eval_a)
        ver_b = self._pick_status(prov_b, node_b, rule_b, eval_b)

        notes: list[str] = []
        notes.append(
            f"Policy A verification: {ver_a.value if ver_a is not None else 'not_verified'}"
        )
        notes.append(
            f"Policy B verification: {ver_b.value if ver_b is not None else 'not_verified'}"
        )
        for label, prov, ver in (("A", prov_a, ver_a), ("B", prov_b, ver_b)):
            if prov is not None and prov.verification_result is not None:
                for reason in prov.verification_result.review_reasons:
                    msg = f"Policy {label} review reason: {reason}"
                    if msg not in notes:
                        notes.append(msg)
            if ver == VerificationStatus.CONTRADICTED:
                notes.append(
                    f"Policy {label} statement was flagged CONTRADICTED by Module 2 verification."
                )
            elif ver == VerificationStatus.INSUFFICIENT:
                notes.append(
                    f"Policy {label} statement has INSUFFICIENT supporting evidence verification."
                )
            elif ver == VerificationStatus.PARTIALLY_SUPPORTED:
                notes.append(
                    f"Policy {label} statement is only PARTIALLY_SUPPORTED by source evidence."
                )
        return ver_a, ver_b, notes

    def build_context(
        self,
        match_result: Optional[StatementMatchResult],
        node_a: Optional[GraphNode],
        node_b: Optional[GraphNode],
        rule_a: Optional[PolicyRule],
        rule_b: Optional[PolicyRule],
        eval_a: Optional[RuleEvaluationResult],
        eval_b: Optional[RuleEvaluationResult],
        index: GraphRuleIndex,
        patient_pop_a: list[str],
        patient_pop_b: list[str],
        population_comparable: bool,
        exceptions_a: list[str],
        exceptions_b: list[str],
        shared_terms: list[str],
        conflicting_pairs: list[str],
        uncertain_terms: list[str],
    ) -> ComparisonContext:
        """Assemble full Modules 3–6 provenance context."""
        graph_nodes_a: list[str] = []
        graph_nodes_b: list[str] = []
        rel_ids: list[str] = []

        if node_a is not None:
            graph_nodes_a.append(node_a.node_id)
            for child in index.linked_child_nodes(node_a):
                if child.node_id not in graph_nodes_a:
                    graph_nodes_a.append(child.node_id)
            for rel in index.outgoing_rels.get(node_a.node_id, []):
                if node_b is not None and rel.target_node_id == node_b.node_id:
                    rel_ids.append(rel.relationship_id)

        if node_b is not None:
            graph_nodes_b.append(node_b.node_id)
            for child in index.linked_child_nodes(node_b):
                if child.node_id not in graph_nodes_b:
                    graph_nodes_b.append(child.node_id)
            for rel in index.outgoing_rels.get(node_b.node_id, []):
                if node_a is not None and rel.target_node_id == node_a.node_id:
                    rel_ids.append(rel.relationship_id)

        norm_a = (
            list(node_a.provenance.normalization_mappings)
            if node_a is not None and node_a.provenance is not None
            else []
        )
        norm_b = (
            list(node_b.provenance.normalization_mappings)
            if node_b is not None and node_b.provenance is not None
            else []
        )

        rule_ids_a = [rule_a.rule_id] if rule_a is not None else []
        rule_ids_b = [rule_b.rule_id] if rule_b is not None else []
        rule_statuses: dict[str, str] = {}
        if eval_a is not None:
            rule_statuses[eval_a.rule_id] = eval_a.evaluation_status.value
        if eval_b is not None:
            rule_statuses[eval_b.rule_id] = eval_b.evaluation_status.value

        shared_ids = (
            list(match_result.concept_match.shared_concept_ids)
            if match_result is not None
            else []
        )
        matching_cls = match_result.classification if match_result is not None else None
        matching_id = match_result.match_id if match_result is not None else None
        sim_score = (
            match_result.semantic_similarity_score if match_result is not None else None
        )

        proc_service: Optional[str] = None
        for node in (node_a, node_b):
            if node is not None:
                for child in index.linked_child_nodes(node):
                    if child.node_type == NodeType.PROCEDURE:
                        proc_service = child.normalized_name or child.display_name
                        break
            if proc_service:
                break

        cond_ctx: list[str] = []
        for node in (node_a, node_b):
            if node is not None:
                for child in index.linked_child_nodes(node):
                    if child.node_type == NodeType.CLINICAL_CONDITION:
                        name = child.normalized_name or child.display_name
                        if name not in cond_ctx:
                            cond_ctx.append(name)

        return ComparisonContext(
            shared_concept_ids=shared_ids,
            shared_canonical_terms=shared_terms,
            conflicting_concept_pairs=conflicting_pairs,
            uncertain_terms=uncertain_terms,
            procedure_or_service=proc_service,
            condition_context=cond_ctx,
            patient_population_a=patient_pop_a,
            patient_population_b=patient_pop_b,
            population_comparable=population_comparable,
            exceptions_or_qualifiers_a=exceptions_a,
            exceptions_or_qualifiers_b=exceptions_b,
            matching_id=matching_id,
            matching_classification=matching_cls,
            semantic_similarity_score=sim_score,
            graph_node_ids_a=graph_nodes_a,
            graph_node_ids_b=graph_nodes_b,
            graph_relationship_ids=list(dict.fromkeys(rel_ids)),
            rule_ids_a=rule_ids_a,
            rule_ids_b=rule_ids_b,
            rule_evaluation_statuses=rule_statuses,
            normalization_mappings_a=norm_a,
            normalization_mappings_b=norm_b,
        )

    @staticmethod
    def _pick_status(
        prov: Optional[StatementEvidenceProvenance],
        node: Optional[GraphNode],
        rule: Optional[PolicyRule],
        eval_res: Optional[RuleEvaluationResult],
    ) -> Optional[VerificationStatus]:
        if prov is not None:
            if prov.verification_status is not None:
                return prov.verification_status
            if prov.verification_result is not None:
                return prov.verification_result.verification_status
        if node is not None:
            if node.verification_status is not None:
                return node.verification_status
            if node.provenance is not None and node.provenance.verification_status is not None:
                return node.provenance.verification_status
        if eval_res is not None and eval_res.verification_status is not None:
            return eval_res.verification_status
        if rule is not None and rule.verification_status is not None:
            return rule.verification_status
        return None
