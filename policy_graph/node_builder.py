"""Deterministic node builder for PolicyGraph Sentinel Module 5."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Optional

from normalization.normalization_schema import (
    CertaintyStatus,
    NormalizedPolicyResult,
    NormalizedStatement,
    NormalizedTermMapping,
)
from policy_graph.graph_schema import (
    EvidenceProvenanceRef,
    GraphNode,
    NodeType,
)
from policy_graph.provenance_manager import ProvenanceManager, make_evidence_node_id
from schemas.policy_schema import NOT_SPECIFIED, CoverageStatus, Evidence
from verification.contradiction_checker import _extract_durations, _extract_thresholds
from verification.verification_schema import EvidenceMatchResult, VerificationReport


def _slug(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", text.strip().upper()).strip("_")
    return cleaned or "UNKNOWN"


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def _statement_node_type(category: str) -> NodeType:
    if category in ("coverage_condition", "medical_necessity"):
        return NodeType.COVERAGE_REQUIREMENT
    if category in (
        "clinical_symptom",
        "clinical_diagnosis",
        "previous_treatment",
        "other_eligibility",
    ):
        return NodeType.ELIGIBILITY_CRITERION
    if category in (
        "authorization_condition",
        "authorization_documentation",
        "authorization_exception",
    ):
        return NodeType.AUTHORIZATION_REQUIREMENT
    if category == "exclusion":
        return NodeType.EXCLUSION
    if category == "payment_condition":
        return NodeType.PAYMENT_CONDITION
    if category in ("symptom_duration", "clinical_threshold"):
        return NodeType.CLINICAL_METRIC
    return NodeType.POLICY_STATEMENT


def _concept_node_type(category: str) -> Optional[NodeType]:
    if category in ("imaging", "procedure"):
        return NodeType.PROCEDURE
    if category == "treatment":
        return NodeType.TREATMENT
    if category == "measurement":
        return NodeType.CLINICAL_METRIC
    if category in ("diagnosis", "symptom", "clinical_concept"):
        return NodeType.CLINICAL_CONDITION
    return None


@dataclass
class BuiltPolicyElements:
    """Container holding all deterministic nodes and lookup tables built for one policy."""

    policy_id: str
    policy_node: GraphNode
    procedure_node: Optional[GraphNode]
    nodes: list[GraphNode] = field(default_factory=list)
    statement_nodes_by_key: dict[tuple[str, str], GraphNode] = field(default_factory=dict)
    statement_nodes_by_id: dict[str, GraphNode] = field(default_factory=dict)
    statement_concept_links: dict[str, list[GraphNode]] = field(default_factory=dict)
    statement_metric_links: dict[str, list[tuple[GraphNode, str]]] = field(default_factory=dict)
    statement_evidence_links: dict[str, list[GraphNode]] = field(default_factory=dict)
    evidence_nodes_by_id: dict[str, GraphNode] = field(default_factory=dict)
    source_statements_by_node_id: dict[str, NormalizedStatement] = field(default_factory=dict)


class NodeBuilder:
    """Constructs deterministic, non-duplicative `GraphNode` objects from Modules 1–3."""

    def __init__(self, provenance_manager: Optional[ProvenanceManager] = None) -> None:
        self.provenance_manager = provenance_manager or ProvenanceManager()

    def build_policy_nodes(
        self,
        normalized_policy: NormalizedPolicyResult,
        verification_report: Optional[VerificationReport] = None,
    ) -> BuiltPolicyElements:
        """Build policy, statement, clinical concept, metric, and evidence nodes for a policy."""
        extracted = normalized_policy.extracted_policy
        ver_report = verification_report or normalized_policy.verification_report
        policy_id = (
            normalized_policy.policy_id
            if normalized_policy.policy_id != NOT_SPECIFIED
            else extracted.metadata.policy_id
        )
        if policy_id == NOT_SPECIFIED:
            policy_id = f"POLICY_{_short_hash(extracted.metadata.policy_title + extracted.metadata.procedure_name)}"

        nodes_by_id: dict[str, GraphNode] = {}

        def _register_node(node: GraphNode) -> GraphNode:
            existing = nodes_by_id.get(node.node_id)
            if existing is None:
                nodes_by_id[node.node_id] = node
                return node
            merged = self.merge_nodes(existing, node)
            nodes_by_id[node.node_id] = merged
            return merged

        # Index Module 2 evidence match metadata if available
        ev_match_by_quote: dict[str, EvidenceMatchResult] = {}
        if ver_report is not None:
            for vr in ver_report.results:
                for m in vr.evidence_matches:
                    ev_match_by_quote.setdefault(m.original_quote.strip(), m)

        # 1. Policy Node
        meta = extracted.metadata
        meta_ev_refs = self.provenance_manager.build_evidence_refs(policy_id, meta.evidence)
        policy_node = GraphNode(
            node_id=f"POLICY::{policy_id}",
            node_type=NodeType.POLICY,
            display_name=(
                meta.policy_title if meta.policy_title != NOT_SPECIFIED else policy_id
            ),
            normalized_name=meta.policy_title if meta.policy_title != NOT_SPECIFIED else None,
            original_terminology=[meta.policy_title] if meta.policy_title != NOT_SPECIFIED else [],
            source_policy_id=policy_id,
            attributes={
                "policy_id": policy_id,
                "payer_name": meta.payer_name,
                "payer_type": meta.payer_type.value,
                "procedure_name": meta.procedure_name,
                "normalized_procedure_name": normalized_policy.normalized_procedure_name,
                "procedure_codes": list(meta.procedure_codes),
                "policy_version": meta.policy_version,
                "effective_date": meta.effective_date,
                "source_document_name": meta.source_document_name,
                "coverage_status": extracted.coverage.status.value,
                "authorization_required": extracted.authorization.required.value,
                "medicare_reference_only": meta.medicare_reference_only,
            },
            evidence_references=meta_ev_refs,
            requires_manual_review=extracted.requires_manual_review,
            review_reasons=[
                f"[{f.reason.value}] {f.description}" for f in extracted.manual_review_flags
            ],
        )
        _register_node(policy_node)

        for ev in meta.evidence:
            ev_node = self._build_evidence_node(policy_id, ev, ev_match_by_quote)
            _register_node(ev_node)

        # 2. Policy-level Procedure Node (keeping anatomical/site distinctions intact!)
        procedure_node: Optional[GraphNode] = None
        orig_proc = normalized_policy.original_procedure_name
        norm_proc = normalized_policy.normalized_procedure_name
        if orig_proc and orig_proc != NOT_SPECIFIED:
            proc_display = norm_proc if norm_proc != NOT_SPECIFIED else orig_proc
            resolved_proc_mappings = [
                m
                for m in normalized_policy.procedure_term_mappings
                if m.concept_id and m.certainty_status != CertaintyStatus.UNCERTAIN
            ]
            exact_single_concept = (
                len(resolved_proc_mappings) == 1
                and proc_display.lower() == resolved_proc_mappings[0].normalized_term.lower()
            )
            proc_concept_id = (
                resolved_proc_mappings[0].concept_id if exact_single_concept else None
            )
            proc_node_id = (
                f"PROCEDURE::{proc_concept_id}"
                if proc_concept_id
                else f"PROCEDURE::{_slug(proc_display)}"
            )
            proc_uncertain = any(
                m.certainty_status == CertaintyStatus.UNCERTAIN
                for m in normalized_policy.procedure_term_mappings
            )
            procedure_node = _register_node(
                GraphNode(
                    node_id=proc_node_id,
                    node_type=NodeType.PROCEDURE,
                    display_name=proc_display,
                    normalized_name=proc_display,
                    original_terminology=[orig_proc],
                    concept_id=proc_concept_id,
                    source_policy_id=policy_id,
                    attributes={
                        "procedure_codes": list(normalized_policy.procedure_codes),
                        "component_concept_ids": [
                            m.concept_id for m in resolved_proc_mappings if m.concept_id
                        ],
                    },
                    requires_manual_review=proc_uncertain,
                    review_reasons=[
                        m.review_reason
                        for m in normalized_policy.procedure_term_mappings
                        if m.review_reason
                    ],
                )
            )

        elements = BuiltPolicyElements(
            policy_id=policy_id,
            policy_node=policy_node,
            procedure_node=procedure_node,
        )
        for ev in meta.evidence:
            ev_node = nodes_by_id[make_evidence_node_id(policy_id, ev)]
            elements.evidence_nodes_by_id[ev_node.node_id] = ev_node

        # 3. Statement, Clinical Concept, Metric, and Evidence Nodes
        for stmt in normalized_policy.statements:
            stmt_node = self._build_statement_node(policy_id, stmt)
            if stmt_node.node_id in nodes_by_id:
                # Disambiguate if two different field_paths accidentally shared a statement_id.
                stmt_node = stmt_node.model_copy(
                    update={"node_id": f"{stmt_node.node_id}::{_short_hash(stmt.field_path)}"}
                )
            stmt_node = _register_node(stmt_node)
            elements.statement_nodes_by_key[(stmt.statement_id, stmt.field_path)] = stmt_node
            elements.statement_nodes_by_id.setdefault(stmt.statement_id, stmt_node)
            elements.source_statements_by_node_id[stmt_node.node_id] = stmt

            # Evidence nodes for this statement
            ev_nodes_for_stmt: list[GraphNode] = []
            for ev in stmt.evidence:
                ev_node = _register_node(self._build_evidence_node(policy_id, ev, ev_match_by_quote))
                elements.evidence_nodes_by_id[ev_node.node_id] = ev_node
                ev_nodes_for_stmt.append(ev_node)
            elements.statement_evidence_links[stmt_node.node_id] = ev_nodes_for_stmt

            # Clinical concept nodes from Module 3 term mappings
            concept_nodes_for_stmt: list[GraphNode] = []
            for mapping in stmt.term_mappings:
                c_node = self._build_concept_node(policy_id, mapping, stmt)
                if c_node is not None:
                    c_node = _register_node(c_node)
                    concept_nodes_for_stmt.append(c_node)
            elements.statement_concept_links[stmt_node.node_id] = concept_nodes_for_stmt

            # Duration & threshold metric nodes
            metric_links = self._build_metric_nodes_for_statement(policy_id, stmt)
            registered_metrics: list[tuple[GraphNode, str]] = []
            for m_node, edge_kind in metric_links:
                if m_node.node_id != stmt_node.node_id:
                    m_node = _register_node(m_node)
                    registered_metrics.append((m_node, edge_kind))
            elements.statement_metric_links[stmt_node.node_id] = registered_metrics

        # Link structured thresholds from Module 1 ClinicalCriteria as well
        for idx, th in enumerate(extracted.clinical_criteria.thresholds_and_measurements, start=1):
            th_id = th.threshold_id or f"THRESH-{idx:03d}"
            stmt_match = elements.statement_nodes_by_id.get(th_id)
            if stmt_match is not None:
                updated = stmt_match.model_copy(
                    update={
                        "attributes": {
                            **stmt_match.attributes,
                            "metric_name": th.metric_name,
                            "operator": th.operator,
                            "value": th.value,
                            "unit": th.unit,
                            "raw_expression": th.raw_expression,
                        }
                    }
                )
                nodes_by_id[stmt_match.node_id] = updated

        elements.nodes = list(nodes_by_id.values())
        return elements

    def _build_statement_node(
        self,
        policy_id: str,
        stmt: NormalizedStatement,
    ) -> GraphNode:
        node_type = _statement_node_type(stmt.category)
        provenance = self.provenance_manager.build_statement_provenance(policy_id, stmt)
        ev_refs = list(provenance.evidence_refs)

        conf_score: Optional[float] = None
        if stmt.verification_result is not None:
            conf_score = stmt.verification_result.confidence_score

        return GraphNode(
            node_id=f"STMT::{policy_id}::{stmt.statement_id}",
            node_type=node_type,
            display_name=stmt.normalized_statement,
            normalized_name=stmt.normalized_statement,
            original_terminology=[stmt.original_statement],
            concept_id=stmt.concept_ids[0] if len(stmt.concept_ids) == 1 else None,
            source_policy_id=policy_id,
            statement_id=stmt.statement_id,
            attributes={
                "field_path": stmt.field_path,
                "category": stmt.category,
                "statement_origin": stmt.statement_origin.value,
                "requirement_level": stmt.requirement_level.value,
                "concept_ids": list(stmt.concept_ids),
                "code_hints": list(stmt.code_hints),
                "normalization_certainty": stmt.certainty_status.value,
                "preserved_features": stmt.preserved_features.model_dump(),
            },
            evidence_references=ev_refs,
            verification_status=stmt.verification_status,
            confidence_score=conf_score,
            confidence_is_calibrated=False,
            requires_manual_review=stmt.requires_manual_review,
            review_reasons=list(stmt.review_reasons),
            provenance=provenance,
        )

    def _build_concept_node(
        self,
        policy_id: str,
        mapping: NormalizedTermMapping,
        stmt: NormalizedStatement,
    ) -> Optional[GraphNode]:
        if mapping.certainty_status == CertaintyStatus.UNCERTAIN or mapping.requires_manual_review:
            # Ambiguous terminology: NEVER merge across policies or assign a guessed concept_id.
            node_type = _concept_node_type(mapping.category) or NodeType.CLINICAL_CONDITION
            return GraphNode(
                node_id=f"UNCERTAIN::{policy_id}::{_slug(mapping.original_term)}",
                node_type=node_type,
                display_name=mapping.original_term,
                normalized_name=None,
                original_terminology=[mapping.original_term],
                concept_id=None,
                source_policy_id=policy_id,
                attributes={
                    "uncertain": True,
                    "candidate_meanings": list(mapping.candidate_meanings),
                    "normalization_method": mapping.normalization_method.value,
                    "resource_name": mapping.resource_name,
                },
                evidence_references=self.provenance_manager.build_evidence_refs(
                    policy_id, stmt.evidence
                ),
                confidence_score=None,
                confidence_is_calibrated=False,
                requires_manual_review=True,
                review_reasons=[
                    mapping.review_reason
                    or f"Ambiguous medical term '{mapping.original_term}' requires manual review."
                ],
            )

        if not mapping.concept_id:
            return None

        c_type = _concept_node_type(mapping.category)
        if c_type is None:
            return None

        return GraphNode(
            node_id=f"{c_type.value}::{mapping.concept_id}",
            node_type=c_type,
            display_name=mapping.normalized_term,
            normalized_name=mapping.normalized_term,
            original_terminology=[mapping.original_term],
            concept_id=mapping.concept_id,
            source_policy_id=policy_id,
            attributes={
                "category": mapping.category,
                "normalization_method": mapping.normalization_method.value,
                "resource_name": mapping.resource_name,
            },
            evidence_references=self.provenance_manager.build_evidence_refs(
                policy_id, stmt.evidence
            ),
            confidence_score=mapping.confidence_score,
            confidence_is_calibrated=False,
            requires_manual_review=False,
        )

    def _build_metric_nodes_for_statement(
        self,
        policy_id: str,
        stmt: NormalizedStatement,
    ) -> list[tuple[GraphNode, str]]:
        metrics: list[tuple[GraphNode, str]] = []
        text = stmt.normalized_statement
        ev_refs = self.provenance_manager.build_evidence_refs(policy_id, stmt.evidence)

        for dur in _extract_durations(text):
            kind = "age" if dur.is_age else "duration"
            edge_kind = "HAS_DURATION"
            node = GraphNode(
                node_id=f"METRIC::{policy_id}::{kind.upper()}::{_slug(dur.raw_text)}",
                node_type=NodeType.CLINICAL_METRIC,
                display_name=dur.raw_text,
                normalized_name=dur.raw_text,
                original_terminology=[dur.raw_text],
                source_policy_id=policy_id,
                attributes={
                    "metric_kind": kind,
                    "metric_concept": dur.metric_concept,
                    "operator": dur.operator,
                    "value": dur.raw_value,
                    "unit": dur.unit,
                    "raw_expression": dur.raw_text,
                },
                evidence_references=ev_refs,
            )
            metrics.append((node, edge_kind))

        for th in _extract_thresholds(text):
            node = GraphNode(
                node_id=f"METRIC::{policy_id}::THRESHOLD::{_slug(th.raw_text)}",
                node_type=NodeType.CLINICAL_METRIC,
                display_name=th.raw_text,
                normalized_name=th.raw_text,
                original_terminology=[th.raw_text],
                source_policy_id=policy_id,
                attributes={
                    "metric_kind": "threshold",
                    "metric_concept": th.metric_concept,
                    "operator": th.operator,
                    "value": th.raw_value,
                    "unit": th.unit,
                    "raw_expression": th.raw_text,
                },
                evidence_references=ev_refs,
            )
            metrics.append((node, "HAS_THRESHOLD"))

        return metrics

    @staticmethod
    def _build_evidence_node(
        policy_id: str,
        ev: Evidence,
        ev_match_by_quote: dict[str, EvidenceMatchResult],
    ) -> GraphNode:
        ev_node_id = make_evidence_node_id(policy_id, ev)
        matched = ev_match_by_quote.get(ev.text.strip())
        char_start = matched.char_start if matched is not None else ev.char_start
        char_end = matched.char_end if matched is not None else ev.char_end
        verified = matched.verified_in_source if matched is not None else ev.verified_in_source
        match_type = matched.match_type if matched is not None else ev.match_type

        unverified = verified is False
        return GraphNode(
            node_id=ev_node_id,
            node_type=NodeType.EVIDENCE,
            display_name=ev.text,
            normalized_name=None,
            original_terminology=[ev.text],
            source_policy_id=policy_id,
            attributes={
                "evidence_id": ev.evidence_id,
                "quote": ev.text,
                "page_number": ev.page_number,
                "section": ev.section,
                "source_document_name": ev.source_document_name,
                "char_start": char_start,
                "char_end": char_end,
                "verified_in_source": verified,
                "match_type": match_type,
            },
            evidence_references=[
                EvidenceProvenanceRef(
                    evidence_id=ev.evidence_id,
                    evidence_node_id=ev_node_id,
                    quote=ev.text,
                    page_number=ev.page_number,
                    section=ev.section,
                    source_document_name=ev.source_document_name,
                    char_start=char_start,
                    char_end=char_end,
                    verified_in_source=verified,
                )
            ],
            requires_manual_review=unverified,
            review_reasons=(
                ["Evidence quote could not be verified verbatim in source document."]
                if unverified
                else []
            ),
        )

    @staticmethod
    def merge_nodes(existing: GraphNode, incoming: GraphNode) -> GraphNode:
        """Merge duplicate node registrations safely while preserving all source terminology & refs."""
        orig_terms = list(existing.original_terminology)
        for t in incoming.original_terminology:
            if t not in orig_terms:
                orig_terms.append(t)

        ev_refs = list(existing.evidence_references)
        seen_ev = {r.evidence_node_id or r.quote for r in ev_refs}
        for r in incoming.evidence_references:
            key = r.evidence_node_id or r.quote
            if key not in seen_ev:
                seen_ev.add(key)
                ev_refs.append(r)

        reasons = list(existing.review_reasons)
        for reason in incoming.review_reasons:
            if reason not in reasons:
                reasons.append(reason)

        policy_ids: list[str] = []
        for pid in (
            existing.attributes.get("referencing_policy_ids", [])
            + [existing.source_policy_id, incoming.source_policy_id]
        ):
            if isinstance(pid, str) and pid != NOT_SPECIFIED and pid not in policy_ids:
                policy_ids.append(pid)

        merged_attrs = {**existing.attributes, **incoming.attributes}
        if policy_ids:
            merged_attrs["referencing_policy_ids"] = policy_ids

        return existing.model_copy(
            update={
                "original_terminology": orig_terms,
                "evidence_references": ev_refs,
                "attributes": merged_attrs,
                "requires_manual_review": (
                    existing.requires_manual_review or incoming.requires_manual_review
                ),
                "review_reasons": reasons,
                "verification_status": existing.verification_status or incoming.verification_status,
                "confidence_score": existing.confidence_score
                if existing.confidence_score is not None
                else incoming.confidence_score,
            }
        )
