"""Deterministic RuleBuilder translating Module 5 graph elements into PolicyRules.

Reads only actual nodes, attributes, relationships, and provenance present in the
Module 5 graph. Never promotes policy-level relationships into clause-level rules,
never merges clinically distinct concepts, and flags ambiguous/unspecified logical
structures for manual review rather than guessing AND/OR semantics.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any, Optional, Union

import networkx as nx

from policy_graph.graph_schema import (
    GraphNode,
    GraphRelationship,
    NodeType,
    RelationshipType,
    SerializedPolicyGraph,
)
from rule_engine.rule_schema import (
    ConditionType,
    LogicalExpression,
    LogicalOperator,
    PolicyRule,
    RuleCondition,
    RuleType,
    ThresholdOperator,
    ThresholdSpec,
)
from schemas.policy_schema import NOT_SPECIFIED
from verification.contradiction_checker import _NUMBER_WORDS, _replace_number_words


_NODE_TYPE_TO_RULE_TYPE: dict[NodeType, RuleType] = {
    NodeType.COVERAGE_REQUIREMENT: RuleType.COVERAGE_RULE,
    NodeType.ELIGIBILITY_CRITERION: RuleType.ELIGIBILITY_RULE,
    NodeType.AUTHORIZATION_REQUIREMENT: RuleType.AUTHORIZATION_RULE,
    NodeType.EXCLUSION: RuleType.EXCLUSION_RULE,
    NodeType.PAYMENT_CONDITION: RuleType.PAYMENT_RULE,
    NodeType.CLINICAL_METRIC: RuleType.CLINICAL_REQUIREMENT_RULE,
    NodeType.POLICY_STATEMENT: RuleType.CLINICAL_REQUIREMENT_RULE,
}

_RULE_ELIGIBLE_NODE_TYPES = set(_NODE_TYPE_TO_RULE_TYPE.keys())

_VALID_THRESHOLD_OPERATORS: set[str] = {
    "=",
    "!=",
    "<",
    "<=",
    ">",
    ">=",
    "between",
    "range",
    "not_specified",
}

_RANGE_RE = re.compile(
    r"(?:between\s+)?(?P<low>\d+(?:\.\d+)?)\s*(?:to|and|-)\s*(?P<high>\d+(?:\.\d+)?)"
    r"(?:\s*(?P<unit>years?|yrs?|months?|mos?|weeks?|wks?|days?|kg/m2|kg/m\^2|%|mg/dl|mmhg|points?))?",
    re.IGNORECASE,
)

_FREQ_RE = re.compile(
    r"(?P<count>\d+|once|twice)\s+(?:times?\s+)?(?:per|every|in)\s+(?:(?P<period>\d+)\s+)?(?P<unit>years?|months?|weeks?|days?)",
    re.IGNORECASE,
)

_AGE_INLINE_RE = re.compile(
    r"\bage\s*(?:>=|<=|>|<|=|of at least|at least|greater than or equal to|over|under|less than|older than)?\s*(?P<val>\d+(?:\.\d+)?)\s*(?P<unit>years?|yrs?|months?)",
    re.IGNORECASE,
)

_EXPLICIT_NOT_RE = re.compile(
    r"\b(?:must not|shall not|should not|no history of|without|absence of|not eligible|is not covered|are not covered)\b",
    re.IGNORECASE,
)

_OR_RE = re.compile(r"\b(?:or|either)\b", re.IGNORECASE)
_AND_RE = re.compile(r"\b(?:and|both|all of)\b", re.IGNORECASE)
_CLAUSE_JOIN_RE = re.compile(r"\b(?:after|following|provided|when|with|for)\b", re.IGNORECASE)
_CPT_HCPCS_RE = re.compile(r"\b(?:[A-Z]\d{4}|\d{5})\b")

_CONSERVATIVE_TREATMENT_RE = re.compile(
    r"\b(?:conservative|non[- ]?surgical|physical therapy|pharmacologic|prior therapy|previous treatment)\b",
    re.IGNORECASE,
)
_DOC_KEYWORDS = (
    "documentation",
    "clinical notes",
    "medical record",
    "chart notes",
    "imaging report",
    "letter of medical necessity",
    "progress notes",
)
_PRIOR_AUTH_KEYWORDS = (
    "prior authorization",
    "preauthorization",
    "pre-authorization",
    "precertification",
    "authorization required",
    "prior auth",
)


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


class RuleBuilder:
    """Builds deterministic `PolicyRule` objects from a Module 5 graph."""

    def build_rules(
        self,
        policy_graph: Any,
        policy_ids: Optional[list[str]] = None,
    ) -> list[PolicyRule]:
        """Extract `PolicyRule` instances scoped per policy from a Module 5 graph."""
        nodes_by_id, outgoing_rels, _incoming_rels = self._normalize_graph(policy_graph)
        if not nodes_by_id:
            return []

        policy_filter = set(policy_ids) if policy_ids else None
        policy_nodes = sorted(
            [
                n
                for n in nodes_by_id.values()
                if n.node_type == NodeType.POLICY
                and (policy_filter is None or n.source_policy_id in policy_filter)
            ],
            key=lambda n: n.node_id,
        )

        rules: list[PolicyRule] = []
        seen_rule_ids: set[str] = set()

        for policy_node in policy_nodes:
            pid = policy_node.source_policy_id
            # Only traverse policy -> CONTAINS -> statement node edges for clause ownership
            contained_rels = [
                rel
                for rel in outgoing_rels.get(policy_node.node_id, [])
                if rel.relationship_type == RelationshipType.CONTAINS
            ]
            # Sort deterministically by statement node_id
            contained_rels.sort(key=lambda r: r.target_node_id)

            for contains_rel in contained_rels:
                stmt_node = nodes_by_id.get(contains_rel.target_node_id)
                if stmt_node is None or stmt_node.node_type not in _RULE_ELIGIBLE_NODE_TYPES:
                    continue
                if stmt_node.source_policy_id != pid and pid != NOT_SPECIFIED:
                    # Strictly isolate rules to their owning policy
                    continue

                rule = self._build_rule_from_statement(
                    policy_id=pid,
                    policy_node=policy_node,
                    stmt_node=stmt_node,
                    contains_rel=contains_rel,
                    nodes_by_id=nodes_by_id,
                    outgoing_rels=outgoing_rels,
                )
                if rule.rule_id not in seen_rule_ids:
                    seen_rule_ids.add(rule.rule_id)
                    rules.append(rule)

        return rules

    def _build_rule_from_statement(
        self,
        policy_id: str,
        policy_node: GraphNode,
        stmt_node: GraphNode,
        contains_rel: GraphRelationship,
        nodes_by_id: dict[str, GraphNode],
        outgoing_rels: dict[str, list[GraphRelationship]],
    ) -> PolicyRule:
        rule_type = _NODE_TYPE_TO_RULE_TYPE[stmt_node.node_type]
        attrs = dict(stmt_node.attributes or {})
        orig_text = (
            stmt_node.original_terminology[0]
            if stmt_node.original_terminology
            else stmt_node.display_name
        )
        norm_text = stmt_node.normalized_name or stmt_node.display_name
        field_path = str(attrs.get("field_path") or "")

        source_node_ids = [policy_node.node_id, stmt_node.node_id]
        source_rel_ids = [contains_rel.relationship_id]

        conditions: list[RuleCondition] = []
        thresholds: list[ThresholdSpec] = []
        durations: list[ThresholdSpec] = []

        stmt_rels = sorted(
            outgoing_rels.get(stmt_node.node_id, []),
            key=lambda r: (r.relationship_type.value, r.target_node_id),
        )

        # 1. Inspect child CLINICAL_METRIC nodes connected via HAS_THRESHOLD / HAS_DURATION
        freq_span_text = ""
        if rule_type == RuleType.PAYMENT_RULE:
            fm = _FREQ_RE.search(_replace_number_words(orig_text))
            if fm:
                freq_span_text = fm.group(0).lower()

        metric_specs_seen: set[tuple[str, str, str]] = set()
        for rel in stmt_rels:
            if rel.relationship_type in {
                RelationshipType.HAS_THRESHOLD,
                RelationshipType.HAS_DURATION,
            }:
                target = nodes_by_id.get(rel.target_node_id)
                if target is None or target.node_type != NodeType.CLINICAL_METRIC:
                    continue
                spec = self._spec_from_metric_node(target, orig_text=orig_text)
                if (
                    freq_span_text
                    and spec.is_duration
                    and (
                        spec.raw_expression.lower() in freq_span_text
                        or spec.raw_expression.lower().rstrip("s") in freq_span_text
                    )
                ):
                    # Denominator period of a frequency limit (e.g. "12 months" in "1 per 12 months")
                    continue
                if target.node_id not in source_node_ids:
                    source_node_ids.append(target.node_id)
                source_rel_ids.append(rel.relationship_id)
                self._append_spec_condition(
                    stmt_node,
                    target,
                    spec,
                    field_path,
                    orig_text,
                    conditions,
                    thresholds,
                    durations,
                    metric_specs_seen,
                )

        # 2. Standalone CLINICAL_METRIC statement node (e.g., from clinical_criteria.thresholds)
        if stmt_node.node_type == NodeType.CLINICAL_METRIC and not thresholds and not durations:
            spec = self._spec_from_metric_node(stmt_node, orig_text=orig_text)
            self._append_spec_condition(
                stmt_node,
                stmt_node,
                spec,
                field_path,
                orig_text,
                conditions,
                thresholds,
                durations,
                metric_specs_seen,
            )

        # 3. Concept nodes linked via APPLIES_TO / TREATS / COVERS / EXCLUDES / REQUIRES
        concept_targets: list[GraphNode] = []
        for rel in stmt_rels:
            if rel.relationship_type in {
                RelationshipType.APPLIES_TO,
                RelationshipType.TREATS,
                RelationshipType.COVERS,
                RelationshipType.EXCLUDES,
                RelationshipType.REQUIRES,
            }:
                target = nodes_by_id.get(rel.target_node_id)
                if target is None:
                    continue
                if target.node_id not in source_node_ids:
                    source_node_ids.append(target.node_id)
                source_rel_ids.append(rel.relationship_id)
                concept_targets.append(target)

        # 4. Construct rule-type-specific conditions
        if rule_type == RuleType.EXCLUSION_RULE:
            conditions.extend(
                self._build_exclusion_conditions(
                    stmt_node, orig_text, norm_text, concept_targets
                )
            )
        elif rule_type == RuleType.AUTHORIZATION_RULE:
            conditions.extend(
                self._build_authorization_conditions(
                    stmt_node, orig_text, norm_text, field_path, concept_targets
                )
            )
        elif rule_type == RuleType.PAYMENT_RULE:
            conditions.extend(
                self._build_payment_conditions(
                    stmt_node, orig_text, norm_text, thresholds, durations
                )
            )
        else:
            # Coverage, eligibility, or clinical requirement rule
            self._build_general_conditions(
                stmt_node=stmt_node,
                rule_type=rule_type,
                orig_text=orig_text,
                norm_text=norm_text,
                field_path=field_path,
                concept_targets=concept_targets,
                conditions=conditions,
                thresholds=thresholds,
                durations=durations,
                metric_specs_seen=metric_specs_seen,
            )

        # Check range / inline age if no explicit metric nodes captured them
        if rule_type in {
            RuleType.COVERAGE_RULE,
            RuleType.ELIGIBILITY_RULE,
            RuleType.CLINICAL_REQUIREMENT_RULE,
        }:
            self._extract_inline_range_or_age_if_needed(
                stmt_node,
                orig_text,
                conditions,
                thresholds,
                durations,
                metric_specs_seen,
            )

        logical_op, logical_expr, op_review_reasons = self._infer_logical_structure(
            stmt_node=stmt_node,
            rule_type=rule_type,
            text=orig_text,
            conditions=conditions,
        )

        # Collect review flags without mutating upstream provenance
        review_reasons = list(stmt_node.review_reasons)
        for rsn in op_review_reasons:
            if rsn not in review_reasons:
                review_reasons.append(rsn)
        for cond in conditions:
            if cond.uncertain and cond.uncertainty_reason:
                if cond.uncertainty_reason not in review_reasons:
                    review_reasons.append(cond.uncertainty_reason)

        requires_manual_review = (
            stmt_node.requires_manual_review
            or logical_op == LogicalOperator.UNKNOWN
            or any(c.uncertain for c in conditions)
            or bool(op_review_reasons)
        )

        required_values = [
            *(c.required_value for c in conditions if c.required_value),
            *(t.raw_expression for t in thresholds),
            *(d.raw_expression for d in durations),
        ]
        required_values = list(dict.fromkeys(required_values))
        required_units = list(
            dict.fromkeys(
                u
                for u in (
                    [t.unit for t in thresholds]
                    + [d.unit for d in durations]
                    + [c.required_unit or NOT_SPECIFIED for c in conditions]
                )
                if u and u != NOT_SPECIFIED
            )
        )

        rule_id = f"RULE::{policy_id}::{_short_hash(stmt_node.node_id + '|' + orig_text)}"
        return PolicyRule(
            rule_id=rule_id,
            source_policy_id=policy_id,
            source_graph_node_ids=source_node_ids,
            source_relationship_ids=list(dict.fromkeys(source_rel_ids)),
            rule_type=rule_type,
            original_statement=orig_text,
            normalized_statement=norm_text,
            conditions=conditions,
            logical_operator=logical_op,
            logical_expression=logical_expr,
            required_values=required_values,
            required_units=required_units,
            thresholds=thresholds,
            durations=durations,
            evidence_references=list(stmt_node.evidence_references),
            verification_status=stmt_node.verification_status,
            requires_manual_review=requires_manual_review,
            review_reasons=review_reasons,
            provenance=stmt_node.provenance,
        )

    def _spec_from_metric_node(
        self, node: GraphNode, orig_text: str = ""
    ) -> ThresholdSpec:
        attrs = dict(node.attributes or {})
        kind = str(attrs.get("metric_kind") or "").lower()
        metric_name = str(attrs.get("metric_name") or node.display_name or "metric")
        metric_concept = attrs.get("metric_concept") or node.normalized_name or metric_name
        operator = str(attrs.get("operator") or NOT_SPECIFIED)
        if operator not in _VALID_THRESHOLD_OPERATORS:
            operator = NOT_SPECIFIED
        value = str(attrs.get("value") or NOT_SPECIFIED)
        max_value = attrs.get("max_value")
        unit = str(attrs.get("unit") or NOT_SPECIFIED)
        raw_expr = str(attrs.get("raw_expression") or node.display_name or metric_name)

        is_duration = kind == "duration" or str(metric_concept).lower() == "duration"
        is_age = kind == "age" or "age" in str(metric_concept).lower()

        if is_duration and operator == NOT_SPECIFIED and orig_text and raw_expr:
            escaped_expr = re.escape(raw_expr)
            if re.search(
                rf"\b(?:after|following|at least|minimum(?:\s+of)?)\s+{escaped_expr}",
                orig_text,
                re.IGNORECASE,
            ) or re.search(
                rf"\bfor\s+(?:at least\s+)?{escaped_expr}(?:\s+of\b|\s+prior\b)",
                orig_text,
                re.IGNORECASE,
            ):
                operator = ">="
            elif re.search(
                rf"\b(?:within|up to|no more than|less than or equal to)\s+{escaped_expr}",
                orig_text,
                re.IGNORECASE,
            ):
                operator = "<="

        return ThresholdSpec(
            metric_name=metric_name,
            metric_concept=str(metric_concept) if metric_concept else None,
            operator=operator,  # type: ignore[arg-type]
            value=value,
            max_value=str(max_value) if max_value is not None else None,
            unit=unit,
            raw_expression=raw_expr,
            is_duration=is_duration,
            is_age=is_age,
        )

    def _append_spec_condition(
        self,
        stmt_node: GraphNode,
        metric_node: GraphNode,
        spec: ThresholdSpec,
        field_path: str,
        orig_text: str,
        conditions: list[RuleCondition],
        thresholds: list[ThresholdSpec],
        durations: list[ThresholdSpec],
        metric_specs_seen: set[tuple[str, str, str]],
    ) -> None:
        sig = (
            (spec.metric_concept or spec.metric_name).lower(),
            spec.operator,
            spec.value,
        )
        if sig in metric_specs_seen:
            return
        metric_specs_seen.add(sig)

        if spec.is_age:
            ctype = ConditionType.AGE_CRITERIA
            thresholds.append(spec)
        elif spec.is_duration:
            ctype = ConditionType.DURATION_REQUIREMENT
            durations.append(spec)
        else:
            ctype = ConditionType.NUMERICAL_THRESHOLD
            thresholds.append(spec)

        target_terms = [spec.metric_name]
        if spec.metric_concept:
            target_terms.append(spec.metric_concept.replace("_", " "))
        if _CONSERVATIVE_TREATMENT_RE.search(orig_text):
            for kw in ("conservative treatment", "conservative management", "conservative therapy"):
                if kw in orig_text.lower():
                    target_terms.append(kw)
        cond_id = f"COND::{_short_hash(stmt_node.node_id + '|metric|' + spec.raw_expression)}"
        conditions.append(
            RuleCondition(
                condition_id=cond_id,
                condition_type=ctype,
                description=spec.raw_expression,
                target_terms=list(dict.fromkeys(target_terms)),
                threshold=spec,
                required_value=spec.value if spec.value != NOT_SPECIFIED else None,
                required_unit=spec.unit if spec.unit != NOT_SPECIFIED else None,
                source_node_id=metric_node.node_id,
                uncertain=bool(metric_node.attributes.get("uncertain", False))
                or metric_node.requires_manual_review,
                uncertainty_reason=(
                    "; ".join(metric_node.review_reasons)
                    if metric_node.review_reasons
                    else None
                ),
            )
        )

    def _build_exclusion_conditions(
        self,
        stmt_node: GraphNode,
        orig_text: str,
        norm_text: str,
        concept_targets: list[GraphNode],
    ) -> list[RuleCondition]:
        concept_terms: list[str] = []
        concept_ids: list[str] = []
        uncertain = False
        reasons: list[str] = []

        for tgt in concept_targets:
            if tgt.normalized_name and tgt.normalized_name != NOT_SPECIFIED:
                concept_terms.append(tgt.normalized_name)
            concept_terms.extend(tgt.original_terminology)
            if tgt.concept_id:
                concept_ids.append(tgt.concept_id)
            if tgt.requires_manual_review or tgt.attributes.get("uncertain"):
                uncertain = True
                reasons.extend(tgt.review_reasons or ["uncertain_concept_in_exclusion"])

        cleaned_clause = re.sub(
            r"\b(?:is|are|must be|will be)?\s*(?:excluded|not covered|contraindicated|denied)"
            r"(?:\s+(?:from|under)\s+(?:coverage|benefits?|this\s+policy))?\b",
            "",
            orig_text,
            flags=re.IGNORECASE,
        ).strip(" .,:;")
        cleaned_norm_clause = re.sub(
            r"\b(?:is|are|must be|will be)?\s*(?:excluded|not covered|contraindicated|denied)"
            r"(?:\s+(?:from|under)\s+(?:coverage|benefits?|this\s+policy))?\b",
            "",
            norm_text,
            flags=re.IGNORECASE,
        ).strip(" .,:;")

        # Preserve full qualified exclusion phrase whenever the clause adds qualifiers
        # (e.g. "Screening MRI in asymptomatic members") beyond a bare linked concept ("MRI").
        stop_words = {"in", "of", "for", "the", "a", "an", "with", "to", "by", "on", "members", "patients"}
        clause_tokens = {
            tok
            for tok in re.findall(r"[a-z0-9]+", cleaned_clause.lower())
            if tok not in stop_words
        }
        concept_token_union = {
            tok
            for term in concept_terms
            for tok in re.findall(r"[a-z0-9]+", term.lower())
            if tok not in stop_words
        }
        has_extra_qualifiers = bool(clause_tokens - concept_token_union)

        if has_extra_qualifiers or not concept_terms:
            target_terms = [
                t for t in (cleaned_clause, cleaned_norm_clause) if t
            ] or [orig_text]
        else:
            target_terms = list(dict.fromkeys(concept_terms))

        if re.search(r"\b(?:unless|except|however)\b", orig_text, re.IGNORECASE):
            uncertain = True
            reasons.append("exclusion_contains_exception_clause")

        target_terms = list(dict.fromkeys(target_terms))
        cond_id = f"COND::{_short_hash(stmt_node.node_id + '|excl|' + orig_text)}"
        return [
            RuleCondition(
                condition_id=cond_id,
                condition_type=ConditionType.EXCLUSION_CONDITION,
                description=orig_text,
                target_concept_ids=list(dict.fromkeys(concept_ids)),
                target_terms=target_terms,
                required_value=f"absence_of:{target_terms[0]}",
                source_node_id=stmt_node.node_id,
                uncertain=uncertain,
                uncertainty_reason="; ".join(dict.fromkeys(reasons)) if reasons else None,
            )
        ]

    def _build_authorization_conditions(
        self,
        stmt_node: GraphNode,
        orig_text: str,
        norm_text: str,
        field_path: str,
        concept_targets: list[GraphNode],
    ) -> list[RuleCondition]:
        low = orig_text.lower()
        results: list[RuleCondition] = []
        is_doc = (
            "documentation_requirements" in field_path
            or any(k in low for k in _DOC_KEYWORDS)
        )
        is_prior_auth = any(k in low for k in _PRIOR_AUTH_KEYWORDS) or (
            "required" in field_path or "authorization.conditions" in field_path
        )

        if is_doc:
            doc_targets: list[str] = [kw for kw in _DOC_KEYWORDS if kw in low]
            if not doc_targets:
                doc_targets.append(norm_text or orig_text)
            results.append(
                RuleCondition(
                    condition_id=f"COND::{_short_hash(stmt_node.node_id + '|doc|' + orig_text)}",
                    condition_type=ConditionType.DOCUMENTATION_REQUIREMENT,
                    description=orig_text,
                    target_terms=doc_targets,
                    required_value=", ".join(doc_targets),
                    source_node_id=stmt_node.node_id,
                )
            )
        if is_prior_auth or not is_doc:
            negated = bool(
                re.search(
                    r"\b(?:prior authorization (?:is )?not required|no prior authorization required)\b",
                    low,
                )
            )
            results.append(
                RuleCondition(
                    condition_id=f"COND::{_short_hash(stmt_node.node_id + '|auth|' + orig_text)}",
                    condition_type=ConditionType.AUTHORIZATION_REQUIREMENT,
                    description=orig_text,
                    negated=negated,
                    target_terms=["prior authorization"],
                    required_value="prior_authorization_obtained=False"
                    if negated
                    else "prior_authorization_obtained=True",
                    source_node_id=stmt_node.node_id,
                )
            )
        return results

    def _build_payment_conditions(
        self,
        stmt_node: GraphNode,
        orig_text: str,
        norm_text: str,
        thresholds: list[ThresholdSpec],
        durations: list[ThresholdSpec],
    ) -> list[RuleCondition]:
        norm_num_text = _replace_number_words(orig_text)
        freq_match = _FREQ_RE.search(norm_num_text)
        codes = _CPT_HCPCS_RE.findall(orig_text)
        spec: Optional[ThresholdSpec] = None
        if freq_match:
            raw_count = freq_match.group("count").lower()
            count_val = {"once": "1", "twice": "2"}.get(raw_count, raw_count)
            unit = freq_match.group("unit").lower()
            period = freq_match.group("period") or "1"
            spec = ThresholdSpec(
                metric_name="service_frequency",
                metric_concept="service_frequency",
                operator="<=",
                value=count_val,
                unit=f"per_{period}_{unit}",
                raw_expression=freq_match.group(0),
            )
            thresholds.append(spec)

        return [
            RuleCondition(
                condition_id=f"COND::{_short_hash(stmt_node.node_id + '|pay|' + orig_text)}",
                condition_type=ConditionType.PAYMENT_CONDITION,
                description=orig_text,
                target_terms=[norm_text or orig_text],
                code_hints=codes,
                threshold=spec,
                required_value=spec.value if spec else None,
                required_unit=spec.unit if spec else None,
                source_node_id=stmt_node.node_id,
            )
        ]

    def _build_general_conditions(
        self,
        stmt_node: GraphNode,
        rule_type: RuleType,
        orig_text: str,
        norm_text: str,
        field_path: str,
        concept_targets: list[GraphNode],
        conditions: list[RuleCondition],
        thresholds: list[ThresholdSpec],
        durations: list[ThresholdSpec],
        metric_specs_seen: set[tuple[str, str, str]],
    ) -> None:
        is_prev_tx_field = "previous_treatments" in field_path
        is_doc_field = "documentation" in field_path or any(
            kw in orig_text.lower() for kw in _DOC_KEYWORDS
        )

        if is_doc_field and not concept_targets:
            doc_targets = [kw for kw in _DOC_KEYWORDS if kw in orig_text.lower()] or [
                norm_text or orig_text
            ]
            conditions.append(
                RuleCondition(
                    condition_id=f"COND::{_short_hash(stmt_node.node_id + '|gdoc|' + orig_text)}",
                    condition_type=ConditionType.DOCUMENTATION_REQUIREMENT,
                    description=orig_text,
                    target_terms=doc_targets,
                    required_value=", ".join(doc_targets),
                    source_node_id=stmt_node.node_id,
                )
            )
            return

        # Link connected concept nodes (CLINICAL_CONDITION / PROCEDURE / TREATMENT)
        for tgt in concept_targets:
            if tgt.node_type == NodeType.CLINICAL_CONDITION:
                ctype = ConditionType.CLINICAL_CONDITION
            elif tgt.node_type == NodeType.TREATMENT:
                ctype = (
                    ConditionType.PREVIOUS_TREATMENT
                    if (is_prev_tx_field or _CONSERVATIVE_TREATMENT_RE.search(orig_text))
                    else ConditionType.PROCEDURE_OR_TREATMENT
                )
            elif tgt.node_type == NodeType.PROCEDURE:
                ctype = (
                    ConditionType.PREVIOUS_TREATMENT
                    if is_prev_tx_field
                    else ConditionType.PROCEDURE_OR_TREATMENT
                )
            else:
                continue

            terms: list[str] = []
            if tgt.normalized_name and tgt.normalized_name != NOT_SPECIFIED:
                terms.append(tgt.normalized_name)
            terms.extend(tgt.original_terminology)
            if tgt.display_name and tgt.display_name not in terms:
                terms.append(tgt.display_name)
            terms = list(dict.fromkeys(t for t in terms if t and t != NOT_SPECIFIED))
            concept_ids = [tgt.concept_id] if tgt.concept_id else []
            uncertain = bool(tgt.attributes.get("uncertain", False)) or (
                tgt.requires_manual_review and not concept_ids and "ambiguous" in " ".join(tgt.review_reasons).lower()
            )
            # Also check stmt_node uncertainty
            if stmt_node.attributes.get("normalization_certainty") == "uncertain":
                uncertain = True

            conditions.append(
                RuleCondition(
                    condition_id=f"COND::{_short_hash(stmt_node.node_id + '|tgt|' + tgt.node_id)}",
                    condition_type=ctype,
                    description=f"{tgt.display_name} ({orig_text})",
                    target_concept_ids=concept_ids,
                    target_terms=terms,
                    code_hints=list((tgt.attributes or {}).get("code_hints") or []),
                    required_value=terms[0] if terms else tgt.display_name,
                    source_node_id=tgt.node_id,
                    uncertain=uncertain,
                    uncertainty_reason=(
                        "; ".join(tgt.review_reasons)
                        if uncertain and tgt.review_reasons
                        else ("uncertain_concept_mapping" if uncertain else None)
                    ),
                )
            )

        # Fallback when statement node has no concept links and no metric links yet
        if not conditions:
            if is_prev_tx_field or _CONSERVATIVE_TREATMENT_RE.search(orig_text):
                ctype = ConditionType.PREVIOUS_TREATMENT
            elif "diagnos" in field_path or "symptom" in field_path:
                ctype = ConditionType.CLINICAL_CONDITION
            elif rule_type in {RuleType.COVERAGE_RULE, RuleType.ELIGIBILITY_RULE}:
                ctype = ConditionType.CLINICAL_CONDITION
            else:
                ctype = ConditionType.PROCEDURE_OR_TREATMENT

            attrs = stmt_node.attributes or {}
            stmt_uncertain = attrs.get("normalization_certainty") == "uncertain"
            fallback_terms = [norm_text] if norm_text else [orig_text]
            if orig_text not in fallback_terms:
                fallback_terms.append(orig_text)

            conditions.append(
                RuleCondition(
                    condition_id=f"COND::{_short_hash(stmt_node.node_id + '|self|' + orig_text)}",
                    condition_type=ctype,
                    description=orig_text,
                    target_concept_ids=list(attrs.get("concept_ids") or []),
                    target_terms=fallback_terms,
                    code_hints=list(attrs.get("code_hints") or []),
                    required_value=norm_text or orig_text,
                    source_node_id=stmt_node.node_id,
                    uncertain=stmt_uncertain,
                    uncertainty_reason="uncertain_terminology_mapping" if stmt_uncertain else None,
                )
            )

    def _extract_inline_range_or_age_if_needed(
        self,
        stmt_node: GraphNode,
        orig_text: str,
        conditions: list[RuleCondition],
        thresholds: list[ThresholdSpec],
        durations: list[ThresholdSpec],
        metric_specs_seen: set[tuple[str, str, str]],
    ) -> None:
        norm_text = _replace_number_words(orig_text)
        # Check explicit numeric ranges like "BMI between 30 and 40" or "age 18 to 65 years"
        for m in _RANGE_RE.finditer(norm_text):
            low_v = m.group("low")
            high_v = m.group("high")
            unit = m.group("unit") or NOT_SPECIFIED
            prefix_ctx = norm_text[max(0, m.start() - 25) : m.start()].lower()
            is_age = "age" in prefix_ctx or unit.lower().startswith(("year", "yr")) and "age" in norm_text.lower()
            is_dur = unit.lower().startswith(("week", "wk", "day", "month", "mo"))
            metric_name = "age" if is_age else ("duration" if is_dur else "range_metric")
            if "bmi" in prefix_ctx:
                metric_name = "BMI"
            elif "a1c" in prefix_ctx:
                metric_name = "HbA1c"

            spec = ThresholdSpec(
                metric_name=metric_name,
                metric_concept=metric_name.lower(),
                operator="between",
                value=low_v,
                max_value=high_v,
                unit=unit,
                raw_expression=m.group(0).strip(),
                is_duration=is_dur,
                is_age=is_age,
            )
            sig = (metric_name.lower(), "between", f"{low_v}-{high_v}")
            if sig in metric_specs_seen:
                continue
            metric_specs_seen.add(sig)
            if is_dur:
                durations.append(spec)
                ctype = ConditionType.DURATION_REQUIREMENT
            elif is_age:
                thresholds.append(spec)
                ctype = ConditionType.AGE_CRITERIA
            else:
                thresholds.append(spec)
                ctype = ConditionType.NUMERICAL_THRESHOLD
            conditions.append(
                RuleCondition(
                    condition_id=f"COND::{_short_hash(stmt_node.node_id + '|range|' + spec.raw_expression)}",
                    condition_type=ctype,
                    description=spec.raw_expression,
                    target_terms=[metric_name],
                    threshold=spec,
                    required_value=f"{low_v}..{high_v}",
                    required_unit=unit if unit != NOT_SPECIFIED else None,
                    source_node_id=stmt_node.node_id,
                )
            )

        # Inline age if not already added
        if not any(t.is_age for t in thresholds):
            age_m = _AGE_INLINE_RE.search(norm_text)
            if age_m:
                val = age_m.group("val")
                unit = age_m.group("unit")
                low_phrase = age_m.group(0).lower()
                if "under" in low_phrase or "< " in low_phrase or "less than" in low_phrase:
                    op: ThresholdOperator = "<"
                elif "<=" in low_phrase:
                    op = "<="
                elif "greater than" in low_phrase and "equal" not in low_phrase or "over" in low_phrase or "older" in low_phrase:
                    op = ">"
                elif "=" in low_phrase and ">=" not in low_phrase and "<=" not in low_phrase:
                    op = "="
                else:
                    op = ">="
                spec = ThresholdSpec(
                    metric_name="age",
                    metric_concept="age",
                    operator=op,
                    value=val,
                    unit=unit,
                    raw_expression=age_m.group(0).strip(),
                    is_age=True,
                )
                sig = ("age", op, val)
                if sig not in metric_specs_seen:
                    metric_specs_seen.add(sig)
                    thresholds.append(spec)
                    conditions.append(
                        RuleCondition(
                            condition_id=f"COND::{_short_hash(stmt_node.node_id + '|age|' + spec.raw_expression)}",
                            condition_type=ConditionType.AGE_CRITERIA,
                            description=spec.raw_expression,
                            target_terms=["age"],
                            threshold=spec,
                            required_value=val,
                            required_unit=unit,
                            source_node_id=stmt_node.node_id,
                        )
                    )

    def _infer_logical_structure(
        self,
        stmt_node: GraphNode,
        rule_type: RuleType,
        text: str,
        conditions: list[RuleCondition],
    ) -> tuple[LogicalOperator, Optional[LogicalExpression], list[str]]:
        if not conditions:
            return LogicalOperator.UNKNOWN, None, ["no_conditions_extracted"]

        attrs = stmt_node.attributes or {}
        explicit_op = attrs.get("explicit_logical_operator")
        has_not_marker = (
            rule_type != RuleType.EXCLUSION_RULE
            and (
                bool(_EXPLICIT_NOT_RE.search(text))
                or str(explicit_op).upper() == "NOT"
            )
        )

        if len(conditions) == 1:
            leaf = LogicalExpression(operator=LogicalOperator.SINGLE, condition=conditions[0])
            if has_not_marker:
                return (
                    LogicalOperator.NOT,
                    LogicalExpression(operator=LogicalOperator.NOT, children=[leaf]),
                    [],
                )
            return LogicalOperator.SINGLE, leaf, []

        if str(explicit_op).upper() in {"AND", "OR"}:
            chosen = LogicalOperator(str(explicit_op).upper())
            children = [
                LogicalExpression(operator=LogicalOperator.SINGLE, condition=c)
                for c in conditions
            ]
            return chosen, LogicalExpression(operator=chosen, children=children), []

        has_or = bool(_OR_RE.search(text))
        has_and = bool(_AND_RE.search(text))
        has_join = bool(_CLAUSE_JOIN_RE.search(text))

        # Refuse to guess if both AND and OR appear at the same prose level, or neither appears
        if has_or and has_and:
            return (
                LogicalOperator.UNKNOWN,
                None,
                ["ambiguous_mixed_and_or_logic"],
            )
        if has_or:
            children = [
                LogicalExpression(operator=LogicalOperator.SINGLE, condition=c)
                for c in conditions
            ]
            return LogicalOperator.OR, LogicalExpression(operator=LogicalOperator.OR, children=children), []
        if has_and or has_join:
            children = [
                LogicalExpression(operator=LogicalOperator.SINGLE, condition=c)
                for c in conditions
            ]
            return LogicalOperator.AND, LogicalExpression(operator=LogicalOperator.AND, children=children), []

        return (
            LogicalOperator.UNKNOWN,
            None,
            ["unspecified_logical_connective_for_multiple_conditions"],
        )

    @staticmethod
    def _normalize_graph(
        policy_graph: Any,
    ) -> tuple[
        dict[str, GraphNode],
        dict[str, list[GraphRelationship]],
        dict[str, list[GraphRelationship]],
    ]:
        nodes_by_id: dict[str, GraphNode] = {}
        outgoing: dict[str, list[GraphRelationship]] = {}
        incoming: dict[str, list[GraphRelationship]] = {}

        if policy_graph is None:
            return nodes_by_id, outgoing, incoming

        serialized: Optional[SerializedPolicyGraph] = None
        if hasattr(policy_graph, "serialized") and isinstance(
            policy_graph.serialized, SerializedPolicyGraph
        ):
            serialized = policy_graph.serialized
        elif isinstance(policy_graph, SerializedPolicyGraph):
            serialized = policy_graph

        if serialized is not None:
            for n in serialized.nodes:
                nodes_by_id[n.node_id] = n
            for rel in serialized.relationships:
                outgoing.setdefault(rel.source_node_id, []).append(rel)
                incoming.setdefault(rel.target_node_id, []).append(rel)
            return nodes_by_id, outgoing, incoming

        if isinstance(policy_graph, nx.MultiDiGraph):
            for nid, data in policy_graph.nodes(data=True):
                node_obj = data.get("node")
                if isinstance(node_obj, GraphNode):
                    nodes_by_id[node_obj.node_id] = node_obj
                elif isinstance(data, dict) and "node_type" in data:
                    nodes_by_id[str(nid)] = GraphNode(**data)
            for _u, _v, _k, data in policy_graph.edges(keys=True, data=True):
                rel_obj = data.get("relationship")
                if isinstance(rel_obj, GraphRelationship):
                    outgoing.setdefault(rel_obj.source_node_id, []).append(rel_obj)
                    incoming.setdefault(rel_obj.target_node_id, []).append(rel_obj)
            return nodes_by_id, outgoing, incoming

        raise TypeError(
            f"Unsupported policy_graph type '{type(policy_graph).__name__}'. "
            "Expected PolicyGraphBuildResult, SerializedPolicyGraph, or nx.MultiDiGraph."
        )
