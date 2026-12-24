"""Deterministic RuleValidator for Module 6 PolicyRule objects and graph links."""

from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence, Union

import networkx as nx

from policy_graph.graph_schema import SerializedPolicyGraph
from rule_engine.rule_schema import (
    LogicalOperator,
    PolicyRule,
    RuleType,
    RuleValidationIssue,
    RuleValidationReport,
    ThresholdSpec,
)
from rule_engine.threshold_evaluator import _canonical_unit, _parse_numeric_and_unit
from schemas.policy_schema import NOT_SPECIFIED


_VALID_RULE_TYPES = {item.value for item in RuleType}
_VALID_LOGICAL_OPS = {item.value for item in LogicalOperator}
_VALID_THRESHOLD_OPS = {"=", "!=", "<", "<=", ">", ">=", "between", "range", "not_specified"}
_ALLOWED_REL_TYPES = {
    "CONTAINS",
    "APPLIES_TO",
    "REQUIRES",
    "COVERS",
    "EXCLUDES",
    "TREATS",
    "HAS_THRESHOLD",
    "HAS_DURATION",
    "REQUIRES_AUTHORIZATION",
    "SUPPORTED_BY",
    "VERIFIED_BY",
}


class RuleValidator:
    """Validates constructed rules without silently altering or discarding invalid ones."""

    def validate(
        self,
        rules: Sequence[Union[PolicyRule, Mapping[str, Any]]],
        policy_graph: Optional[
            Union[SerializedPolicyGraph, nx.MultiDiGraph, Any]
        ] = None,
    ) -> RuleValidationReport:
        """Run structural, threshold, logical, provenance, and graph-link checks."""
        errors: list[RuleValidationIssue] = []
        warnings: list[RuleValidationIssue] = []
        affected_rule_ids: list[str] = []
        recommendations: list[str] = []

        node_ids, rel_map = self._extract_graph_index(policy_graph)
        seen_rule_ids: set[str] = set()

        for idx, raw_rule in enumerate(rules):
            if isinstance(raw_rule, PolicyRule):
                rule_dict = raw_rule.model_dump(mode="python")
                rule_obj: Optional[PolicyRule] = raw_rule
            elif isinstance(raw_rule, Mapping):
                rule_dict = dict(raw_rule)
                rule_obj = None
            else:
                errors.append(
                    RuleValidationIssue(
                        severity="error",
                        code="INVALID_RULE_OBJECT",
                        message=f"Rule at index {idx} has unsupported type {type(raw_rule).__name__}.",
                        rule_ids=[f"index_{idx}"],
                    )
                )
                continue

            raw_id = str(rule_dict.get("rule_id") or "").strip()
            rule_ref = raw_id if raw_id else f"index_{idx}"

            # 1. Missing or duplicate rule identifier
            if not raw_id or raw_id.lower() == NOT_SPECIFIED:
                self._add_issue(
                    errors,
                    affected_rule_ids,
                    recommendations,
                    severity="error",
                    code="MISSING_RULE_ID",
                    message=f"Rule at index {idx} is missing a valid rule_id.",
                    rule_id=rule_ref,
                    recommendation=f"Assign a deterministic identifier to rule {rule_ref}.",
                )
            elif raw_id in seen_rule_ids:
                self._add_issue(
                    errors,
                    affected_rule_ids,
                    recommendations,
                    severity="error",
                    code="DUPLICATE_RULE_ID",
                    message=f"Duplicate rule_id '{raw_id}' encountered.",
                    rule_id=raw_id,
                    recommendation=f"Deduplicate rule '{raw_id}' in RuleBuilder.",
                )
            else:
                seen_rule_ids.add(raw_id)

            # 2. Missing policy identifier
            policy_id = str(rule_dict.get("source_policy_id") or "").strip()
            if not policy_id or policy_id.lower() == NOT_SPECIFIED:
                self._add_issue(
                    errors,
                    affected_rule_ids,
                    recommendations,
                    severity="error",
                    code="MISSING_POLICY_ID",
                    message=f"Rule '{rule_ref}' is missing source_policy_id.",
                    rule_id=rule_ref,
                    recommendation=f"Associate rule '{rule_ref}' with an explicit policy_id.",
                )

            # 3. Invalid rule type
            rule_type_val = rule_dict.get("rule_type")
            if isinstance(rule_type_val, RuleType):
                rule_type_str = rule_type_val.value
            else:
                rule_type_str = str(rule_type_val or "").strip()
            if rule_type_str not in _VALID_RULE_TYPES:
                self._add_issue(
                    errors,
                    affected_rule_ids,
                    recommendations,
                    severity="error",
                    code="INVALID_RULE_TYPE",
                    message=f"Rule '{rule_ref}' has invalid rule_type '{rule_type_str}'.",
                    rule_id=rule_ref,
                    recommendation=f"Use a valid RuleType for '{rule_ref}'.",
                )

            # 4 & 8. Logical operator and structure validation
            op_val = rule_dict.get("logical_operator")
            op_str = op_val.value if isinstance(op_val, LogicalOperator) else str(op_val or "")
            conditions = rule_dict.get("conditions") or []
            if op_str not in _VALID_LOGICAL_OPS:
                self._add_issue(
                    errors,
                    affected_rule_ids,
                    recommendations,
                    severity="error",
                    code="INVALID_LOGICAL_OPERATOR",
                    message=f"Rule '{rule_ref}' has invalid logical_operator '{op_str}'.",
                    rule_id=rule_ref,
                    recommendation=f"Review logical operator on rule '{rule_ref}'.",
                )
            elif op_str == LogicalOperator.UNKNOWN.value:
                self._add_issue(
                    warnings,
                    affected_rule_ids,
                    recommendations,
                    severity="warning",
                    code="UNSUPPORTED_LOGICAL_STRUCTURE",
                    message=(
                        f"Rule '{rule_ref}' has multiple or unstructured conditions with "
                        "LogicalOperator.UNKNOWN."
                    ),
                    rule_id=rule_ref,
                    recommendation=f"Manually confirm AND/OR relationship for rule '{rule_ref}'.",
                )
            elif op_str == LogicalOperator.NOT.value and len(conditions) > 1:
                self._add_issue(
                    errors,
                    affected_rule_ids,
                    recommendations,
                    severity="error",
                    code="UNSUPPORTED_LOGICAL_STRUCTURE",
                    message=f"Rule '{rule_ref}' uses NOT operator with {len(conditions)} top-level conditions.",
                    rule_id=rule_ref,
                    recommendation=f"Specify explicit single target or tree for NOT in '{rule_ref}'.",
                )
            elif not conditions:
                self._add_issue(
                    warnings,
                    affected_rule_ids,
                    recommendations,
                    severity="warning",
                    code="NO_STRUCTURED_CONDITIONS",
                    message=f"Rule '{rule_ref}' has no structured conditions extracted.",
                    rule_id=rule_ref,
                    recommendation=f"Review original text for '{rule_ref}' to confirm conditions.",
                )

            # 5 & 6. Threshold numeric & unit checks
            specs: list[Any] = list(rule_dict.get("thresholds") or []) + list(
                rule_dict.get("durations") or []
            )
            for cond in conditions:
                cond_thresh = (
                    cond.get("threshold") if isinstance(cond, Mapping) else getattr(cond, "threshold", None)
                )
                if cond_thresh is not None:
                    specs.append(cond_thresh)

            seen_specs: set[tuple[str, str, str, str]] = set()
            for raw_spec in specs:
                spec_dict = (
                    raw_spec.model_dump(mode="python")
                    if isinstance(raw_spec, ThresholdSpec)
                    else (dict(raw_spec) if isinstance(raw_spec, Mapping) else {})
                )
                metric_name = str(spec_dict.get("metric_name") or "").strip()
                op_t = str(spec_dict.get("operator") or NOT_SPECIFIED)
                val_t = str(spec_dict.get("value") or NOT_SPECIFIED)
                unit_t = str(spec_dict.get("unit") or NOT_SPECIFIED)
                sig = (metric_name, op_t, val_t, unit_t)
                if sig in seen_specs:
                    continue
                seen_specs.add(sig)

                if op_t not in _VALID_THRESHOLD_OPS or op_t == NOT_SPECIFIED:
                    self._add_issue(
                        errors,
                        affected_rule_ids,
                        recommendations,
                        severity="error",
                        code="INVALID_THRESHOLD_OPERATOR",
                        message=f"Rule '{rule_ref}' threshold '{metric_name}' has invalid/missing operator '{op_t}'.",
                        rule_id=rule_ref,
                        recommendation=f"Verify comparison operator for '{metric_name}' in '{rule_ref}'.",
                    )

                num_val, _ = _parse_numeric_and_unit(val_t)
                if val_t == NOT_SPECIFIED or num_val is None:
                    self._add_issue(
                        errors,
                        affected_rule_ids,
                        recommendations,
                        severity="error",
                        code="INVALID_THRESHOLD_VALUE",
                        message=f"Rule '{rule_ref}' threshold '{metric_name}' has non-numeric or missing value '{val_t}'.",
                        rule_id=rule_ref,
                        recommendation=f"Inspect threshold value for '{metric_name}' in '{rule_ref}'.",
                    )
                elif op_t in {"between", "range"}:
                    max_t = str(spec_dict.get("max_value") or NOT_SPECIFIED)
                    max_num, _ = _parse_numeric_and_unit(max_t)
                    if max_t == NOT_SPECIFIED or max_num is None or num_val > max_num:
                        self._add_issue(
                            errors,
                            affected_rule_ids,
                            recommendations,
                            severity="error",
                            code="INVALID_THRESHOLD_RANGE",
                            message=f"Rule '{rule_ref}' range threshold '{metric_name}' has invalid bounds '{val_t}'..'{max_t}'.",
                            rule_id=rule_ref,
                            recommendation=f"Verify range bounds for '{metric_name}' in '{rule_ref}'.",
                        )

                if spec_dict.get("is_duration") or spec_dict.get("is_age"):
                    if unit_t == NOT_SPECIFIED or _canonical_unit(unit_t) == NOT_SPECIFIED:
                        self._add_issue(
                            warnings,
                            affected_rule_ids,
                            recommendations,
                            severity="warning",
                            code="MISSING_MEASUREMENT_UNIT",
                            message=f"Rule '{rule_ref}' duration/age threshold '{metric_name}' is missing a unit.",
                            rule_id=rule_ref,
                            recommendation=f"Verify measurement unit for '{metric_name}' in '{rule_ref}'.",
                        )

            # 7. Missing evidence references
            evidence_refs = rule_dict.get("evidence_references") or []
            if not evidence_refs:
                self._add_issue(
                    warnings,
                    affected_rule_ids,
                    recommendations,
                    severity="warning",
                    code="MISSING_EVIDENCE_REFERENCES",
                    message=f"Rule '{rule_ref}' has no attached evidence references.",
                    rule_id=rule_ref,
                    recommendation=f"Verify supporting evidence for rule '{rule_ref}'.",
                )

            # 9. Ambiguous / uncertain conditions
            ambiguous = bool(rule_dict.get("requires_manual_review"))
            uncertain_conds = [
                c
                for c in conditions
                if (c.get("uncertain") if isinstance(c, Mapping) else getattr(c, "uncertain", False))
            ]
            if ambiguous or uncertain_conds:
                self._add_issue(
                    warnings,
                    affected_rule_ids,
                    recommendations,
                    severity="warning",
                    code="AMBIGUOUS_CONDITION_OR_REVIEW_FLAG",
                    message=f"Rule '{rule_ref}' carries ambiguous/uncertain terms or manual-review flags.",
                    rule_id=rule_ref,
                    recommendation=f"Human reviewer should confirm terminology/logic for '{rule_ref}'.",
                )

            # 10. Missing provenance
            if rule_dict.get("provenance") is None and not (rule_dict.get("source_graph_node_ids") or []):
                self._add_issue(
                    warnings,
                    affected_rule_ids,
                    recommendations,
                    severity="warning",
                    code="MISSING_PROVENANCE",
                    message=f"Rule '{rule_ref}' lacks source provenance and graph node traceability.",
                    rule_id=rule_ref,
                    recommendation=f"Attach provenance record to '{rule_ref}'.",
                )

            # 11. Unsupported relationships / node links when graph supplied
            if node_ids is not None:
                source_nodes = list(rule_dict.get("source_graph_node_ids") or [])
                missing_nodes = [nid for nid in source_nodes if nid not in node_ids]
                if missing_nodes:
                    self._add_issue(
                        errors,
                        affected_rule_ids,
                        recommendations,
                        severity="error",
                        code="MISSING_GRAPH_NODE_REFERENCE",
                        message=f"Rule '{rule_ref}' references nonexistent graph nodes: {missing_nodes}.",
                        rule_id=rule_ref,
                        node_ids=missing_nodes,
                        recommendation=f"Rebuild rules from current graph for '{rule_ref}'.",
                    )

                source_rels = list(rule_dict.get("source_relationship_ids") or [])
                for rel_id in source_rels:
                    rel_info = rel_map.get(rel_id)
                    if rel_info is None:
                        self._add_issue(
                            errors,
                            affected_rule_ids,
                            recommendations,
                            severity="error",
                            code="MISSING_GRAPH_RELATIONSHIP_REFERENCE",
                            message=f"Rule '{rule_ref}' references nonexistent relationship '{rel_id}'.",
                            rule_id=rule_ref,
                            recommendation=f"Rebuild rules from current graph for '{rule_ref}'.",
                        )
                    else:
                        rel_type, src_nid, tgt_nid = rel_info
                        if rel_type not in _ALLOWED_REL_TYPES:
                            self._add_issue(
                                errors,
                                affected_rule_ids,
                                recommendations,
                                severity="error",
                                code="UNSUPPORTED_RULE_RELATIONSHIP",
                                message=(
                                    f"Rule '{rule_ref}' uses non-rule relationship type "
                                    f"'{rel_type}' ({src_nid} -> {tgt_nid})."
                                ),
                                rule_id=rule_ref,
                                node_ids=[src_nid, tgt_nid],
                                recommendation=f"Exclude relationship '{rel_id}' from rule construction.",
                            )

        is_valid = len(errors) == 0
        if not is_valid:
            status = "invalid"
        elif warnings:
            status = "valid_with_warnings"
        else:
            status = "valid"

        return RuleValidationReport(
            is_valid=is_valid,
            status=status,
            errors=errors,
            warnings=warnings,
            affected_rule_ids=affected_rule_ids,
            manual_review_recommendations=recommendations,
        )

    @staticmethod
    def _add_issue(
        bucket: list[RuleValidationIssue],
        affected_rule_ids: list[str],
        recommendations: list[str],
        severity: str,
        code: str,
        message: str,
        rule_id: str,
        recommendation: str,
        node_ids: Optional[list[str]] = None,
    ) -> None:
        bucket.append(
            RuleValidationIssue(
                severity=severity,  # type: ignore[arg-type]
                code=code,
                message=message,
                rule_ids=[rule_id],
                node_ids=node_ids or [],
                requires_manual_review=True,
            )
        )
        if rule_id not in affected_rule_ids:
            affected_rule_ids.append(rule_id)
        if recommendation not in recommendations:
            recommendations.append(recommendation)

    @staticmethod
    def _extract_graph_index(
        policy_graph: Optional[Any],
    ) -> tuple[Optional[set[str]], dict[str, tuple[str, str, str]]]:
        if policy_graph is None:
            return None, {}
        if hasattr(policy_graph, "serialized") and isinstance(
            policy_graph.serialized, SerializedPolicyGraph
        ):
            ser = policy_graph.serialized
            return (
                {n.node_id for n in ser.nodes},
                {
                    r.relationship_id: (
                        r.relationship_type.value,
                        r.source_node_id,
                        r.target_node_id,
                    )
                    for r in ser.relationships
                },
            )
        if isinstance(policy_graph, SerializedPolicyGraph):
            return (
                {n.node_id for n in policy_graph.nodes},
                {
                    r.relationship_id: (
                        r.relationship_type.value,
                        r.source_node_id,
                        r.target_node_id,
                    )
                    for r in policy_graph.relationships
                },
            )
        if isinstance(policy_graph, nx.MultiDiGraph):
            nodes = set(policy_graph.nodes())
            rels: dict[str, tuple[str, str, str]] = {}
            for u, v, k, data in policy_graph.edges(keys=True, data=True):
                rel_obj = data.get("relationship")
                rel_id = getattr(rel_obj, "relationship_id", None) or data.get("relationship_id") or str(k)
                rel_type_raw = getattr(rel_obj, "relationship_type", None) or data.get("relationship_type") or ""
                rel_type = rel_type_raw.value if hasattr(rel_type_raw, "value") else str(rel_type_raw)
                rels[str(rel_id)] = (rel_type, str(u), str(v))
            return nodes, rels
        return None, {}
