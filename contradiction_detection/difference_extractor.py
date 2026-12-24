"""Deterministic DifferenceExtractor across Modules 4, 5, and 6 outputs."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any, Optional, Sequence

from contradiction_detection.contradiction_schema import (
    ComparisonContext,
    DifferenceCategory,
    MetricComparisonDetail,
    PolicyDifference,
)
from contradiction_detection.provenance_tracker import GraphRuleIndex, ProvenanceTracker
from policy_graph.graph_schema import GraphNode, NodeType, RelationshipType
from rule_engine.rule_builder import (
    _AGE_INLINE_RE,
    _DOC_KEYWORDS,
    _FREQ_RE,
    RuleBuilder,
)
from rule_engine.rule_schema import PolicyRule, ThresholdSpec
from rule_engine.threshold_evaluator import _canonical_unit, _convert_if_supported, _parse_numeric_and_unit
from schemas.policy_schema import NOT_SPECIFIED, RequirementStrength
from semantic_matching.matching_schema import (
    MatchClassification,
    StatementEvidenceProvenance,
    StatementMatchResult,
)
from verification.contradiction_checker import (
    _extract_durations,
    _extract_thresholds,
    _replace_number_words,
)


_POSITIVE_COVERAGE_RE = re.compile(
    r"\b(?:is covered|are covered|may be covered|may be considered|eligible for|medically necessary|approved)\b",
    re.IGNORECASE,
)
_NEGATIVE_COVERAGE_RE = re.compile(
    r"\b(?:is not covered|are not covered|not covered|excluded|not eligible|contraindicated|denied|not medically necessary)\b",
    re.IGNORECASE,
)
_AUTH_REQ_RE = re.compile(
    r"\b(?:prior authorization|preauthorization|precertification|prior auth)\s+(?:is\s+)?required\b",
    re.IGNORECASE,
)
_AUTH_NOT_REQ_RE = re.compile(
    r"\b(?:prior authorization|preauthorization|precertification|prior auth)\s+(?:is\s+)?not\s+required\b|\bno\s+(?:prior authorization|preauthorization|precertification)\s+(?:is\s+)?required\b",
    re.IGNORECASE,
)
_MANDATORY_WORDS_RE = re.compile(r"\b(?:must|shall|required|is covered|are covered|mandatory)\b", re.IGNORECASE)
_PERMISSIVE_WORDS_RE = re.compile(r"\b(?:may|might|could|may be considered|may be covered|recommended|optional)\b", re.IGNORECASE)
_EXCEPTION_RE = re.compile(
    r"\b(?:unless|except(?:ing)?(?:\s+for|\s+in)?|provided that|only if|emergency|contraindicated when|in the absence of)[^.;]*",
    re.IGNORECASE,
)

_POPULATION_MARKERS: dict[str, re.Pattern[str]] = {
    "pediatric": re.compile(r"\b(?:pediatric|children|child|adolescent|minor|under\s+18)\b", re.IGNORECASE),
    "adult": re.compile(r"\b(?:adult|adults|aged\s+18|18\s+years\s+(?:and|or)\s+older)\b", re.IGNORECASE),
    "geriatric": re.compile(r"\b(?:geriatric|elderly|senior|aged\s+65)\b", re.IGNORECASE),
    "pregnant": re.compile(r"\b(?:pregnant|pregnancy|gestational|prenatal|obstetric)\b", re.IGNORECASE),
    "asymptomatic": re.compile(r"\basymptomatic\b", re.IGNORECASE),
    "symptomatic": re.compile(r"\bsymptomatic\b", re.IGNORECASE),
}

_CANONICAL_METRIC_ALIASES: dict[str, str] = {
    "bmi": "bmi",
    "body mass index": "bmi",
    "a1c": "hba1c",
    "hba1c": "hba1c",
    "hemoglobin a1c": "hba1c",
    "oxygen saturation": "oxygen_saturation",
    "spo2": "oxygen_saturation",
    "o2 sat": "oxygen_saturation",
    "pain_vas": "pain_score",
    "pain score": "pain_score",
    "vas": "pain_score",
    "age": "age",
    "patient age": "age",
    "service_frequency": "service_frequency",
}


def _short_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def _canon_metric(name: str, concept: Optional[str] = None) -> str:
    for raw in (concept or "", name):
        low = re.sub(r"[^a-z0-9_ ]+", " ", raw.lower()).strip()
        if low in _CANONICAL_METRIC_ALIASES:
            return _CANONICAL_METRIC_ALIASES[low]
        norm = low.replace(" ", "_")
        if norm in _CANONICAL_METRIC_ALIASES:
            return _CANONICAL_METRIC_ALIASES[norm]
    return re.sub(r"[^a-z0-9]+", "_", (concept or name).lower()).strip("_")


@dataclass
class ComparableStatementPair:
    """Normalized pair input gathered from Module 4 matches or Module 5 graph edges."""

    pair_id: str
    policy_a_id: str
    policy_b_id: str
    statement_a_id: str
    statement_b_id: str
    original_statement_a: str
    original_statement_b: str
    normalized_statement_a: str
    normalized_statement_b: str
    category_a: str = NOT_SPECIFIED
    category_b: str = NOT_SPECIFIED
    match_result: Optional[StatementMatchResult] = None
    prov_a: Optional[StatementEvidenceProvenance] = None
    prov_b: Optional[StatementEvidenceProvenance] = None


class DifferenceExtractor:
    """Extracts structured differences across paired healthcare policy statements."""

    def __init__(self, provenance_tracker: Optional[ProvenanceTracker] = None) -> None:
        self.provenance_tracker = provenance_tracker or ProvenanceTracker()

    def build_pairs_from_inputs(
        self,
        matching_reports: Sequence[Any],
        index: GraphRuleIndex,
        policy_filter: Optional[set[str]] = None,
    ) -> list[ComparableStatementPair]:
        """Collect unique statement pairs from Module 4 reports or Module 5 cross-policy edges."""
        pairs: list[ComparableStatementPair] = []
        seen_keys: set[tuple[str, str, str, str]] = set()

        for report in matching_reports:
            for m in report.matches:
                if policy_filter and (
                    m.policy_a_id not in policy_filter or m.policy_b_id not in policy_filter
                ):
                    continue
                key = self._pair_key(
                    m.policy_a_id,
                    m.statement_a_id,
                    m.original_statement_a,
                    m.policy_b_id,
                    m.statement_b_id,
                    m.original_statement_b,
                )
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                pairs.append(
                    ComparableStatementPair(
                        pair_id=m.match_id,
                        policy_a_id=m.policy_a_id,
                        policy_b_id=m.policy_b_id,
                        statement_a_id=m.statement_a_id,
                        statement_b_id=m.statement_b_id,
                        original_statement_a=m.original_statement_a,
                        original_statement_b=m.original_statement_b,
                        normalized_statement_a=m.normalized_statement_a,
                        normalized_statement_b=m.normalized_statement_b,
                        category_a=m.provenance_a.category,
                        category_b=m.provenance_b.category,
                        match_result=m,
                        prov_a=m.provenance_a,
                        prov_b=m.provenance_b,
                    )
                )

            # Recover comparable pairs filtered out by Module 4 default (e.g. NOT_EQUIVALENT)
            for ua in report.unmatched_policy_a:
                if policy_filter and ua.policy_id not in policy_filter:
                    continue
                for ub in report.unmatched_policy_b:
                    if policy_filter and ub.policy_id not in policy_filter:
                        continue
                    if not self._unmatched_pair_comparable(ua, ub):
                        continue
                    key = self._pair_key(
                        ua.policy_id,
                        ua.statement_id,
                        ua.original_statement,
                        ub.policy_id,
                        ub.statement_id,
                        ub.original_statement,
                    )
                    if key in seen_keys:
                        continue
                    seen_keys.add(key)
                    pairs.append(
                        ComparableStatementPair(
                            pair_id=f"UNMATCHEDPAIR::{_short_hash(ua.statement_id + '|' + ub.statement_id + '|' + ua.original_statement)}",
                            policy_a_id=ua.policy_id,
                            policy_b_id=ub.policy_id,
                            statement_a_id=ua.statement_id,
                            statement_b_id=ub.statement_id,
                            original_statement_a=ua.original_statement,
                            original_statement_b=ub.original_statement,
                            normalized_statement_a=ua.normalized_statement,
                            normalized_statement_b=ub.normalized_statement,
                            category_a=ua.category,
                            category_b=ub.category,
                            prov_a=ua.provenance,
                            prov_b=ub.provenance,
                        )
                    )

        # Supplement with Module 5 cross-policy graph edges if no matching reports covered them
        for rel in index.cross_policy_rels:
            node_a = index.nodes_by_id.get(rel.source_node_id)
            node_b = index.nodes_by_id.get(rel.target_node_id)
            if node_a is None or node_b is None:
                continue
            pid_a = node_a.source_policy_id
            pid_b = node_b.source_policy_id
            if pid_a == pid_b:
                continue
            if policy_filter and (pid_a not in policy_filter or pid_b not in policy_filter):
                continue
            orig_a = (
                node_a.original_terminology[0]
                if node_a.original_terminology
                else node_a.display_name
            )
            orig_b = (
                node_b.original_terminology[0]
                if node_b.original_terminology
                else node_b.display_name
            )
            sid_a = node_a.statement_id or node_a.node_id
            sid_b = node_b.statement_id or node_b.node_id
            key = self._pair_key(pid_a, sid_a, orig_a, pid_b, sid_b, orig_b)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            pairs.append(
                ComparableStatementPair(
                    pair_id=f"GRAPHPAIR::{rel.relationship_id}",
                    policy_a_id=pid_a,
                    policy_b_id=pid_b,
                    statement_a_id=sid_a,
                    statement_b_id=sid_b,
                    original_statement_a=orig_a,
                    original_statement_b=orig_b,
                    normalized_statement_a=node_a.normalized_name or orig_a,
                    normalized_statement_b=node_b.normalized_name or orig_b,
                    category_a=str(node_a.attributes.get("category") or node_a.node_type.value),
                    category_b=str(node_b.attributes.get("category") or node_b.node_type.value),
                )
            )

        return pairs

    def extract(
        self,
        pair: ComparableStatementPair,
        index: GraphRuleIndex,
    ) -> PolicyDifference:
        """Analyze one statement pair across all 7 domain difference dimensions."""
        node_a = index.find_statement_node(
            pair.policy_a_id, pair.statement_a_id, pair.original_statement_a
        )
        node_b = index.find_statement_node(
            pair.policy_b_id, pair.statement_b_id, pair.original_statement_b
        )
        rule_a = index.find_rule(pair.policy_a_id, node_a, pair.original_statement_a)
        rule_b = index.find_rule(pair.policy_b_id, node_b, pair.original_statement_b)
        eval_a = index.find_rule_evaluation(pair.policy_a_id, rule_a, pair.original_statement_a)
        eval_b = index.find_rule_evaluation(pair.policy_b_id, rule_b, pair.original_statement_b)

        ev_refs = self.provenance_tracker.build_evidence_references(
            pair.policy_a_id,
            pair.statement_a_id,
            pair.prov_a,
            node_a,
            rule_a,
            pair.policy_b_id,
            pair.statement_b_id,
            pair.prov_b,
            node_b,
            rule_b,
        )
        ver_a, ver_b, ver_notes = self.provenance_tracker.resolve_verification_statuses(
            pair.prov_a,
            node_a,
            rule_a,
            eval_a,
            pair.prov_b,
            node_b,
            rule_b,
            eval_b,
        )

        text_a = pair.original_statement_a
        text_b = pair.original_statement_b
        norm_a = pair.normalized_statement_a
        norm_b = pair.normalized_statement_b

        categories: list[DifferenceCategory] = []
        differences: list[str] = []
        missing_or_uncertain: list[str] = []

        # Track populations and exceptions
        pop_a = self._detect_populations(text_a)
        pop_b = self._detect_populations(text_b)
        population_comparable = True
        population_mismatch = False
        if pop_a and pop_b and set(pop_a) != set(pop_b):
            population_comparable = False
            population_mismatch = True
            differences.append(
                f"Patient population differs: {pop_a} vs {pop_b}."
            )
            categories.append(DifferenceCategory.ELIGIBILITY_DIFFERENCE)
        elif bool(pop_a) != bool(pop_b):
            population_mismatch = True
            differences.append(
                f"Population restriction present in only one policy: {pop_a or ['unspecified']} vs {pop_b or ['unspecified']}."
            )
            categories.append(DifferenceCategory.ELIGIBILITY_DIFFERENCE)

        exc_a = self._extract_exceptions(text_a)
        exc_b = self._extract_exceptions(text_b)
        exception_mismatch = (
            bool(exc_a) != bool(exc_b)
            or (
                bool(exc_a)
                and bool(exc_b)
                and [x.lower() for x in exc_a] != [x.lower() for x in exc_b]
            )
            or bool(
                pair.match_result is not None
                and pair.match_result.requirement_comparison.condition_or_exception_mismatch
            )
        )
        if exception_mismatch:
            differences.append(
                f"Conditional/exception clause differs: A={exc_a or ['none']} vs B={exc_b or ['none']}."
            )

        # Collect clinical condition / procedure concept context from Module 5 graph
        # even when Module 4 match_result is absent (e.g. recovered unmatched pairs).
        cond_concepts_a = self._graph_concepts(node_a, NodeType.CLINICAL_CONDITION, index)
        cond_concepts_b = self._graph_concepts(node_b, NodeType.CLINICAL_CONDITION, index)
        proc_concepts_a = self._graph_concepts(node_a, NodeType.PROCEDURE, index)
        proc_concepts_b = self._graph_concepts(node_b, NodeType.PROCEDURE, index)

        # Concept comparability & uncertainty from Module 4 + Module 5
        shared_terms: list[str] = []
        conflicting_pairs: list[str] = []
        uncertain_terms: list[str] = []
        if pair.match_result is not None:
            cm = pair.match_result.concept_match
            shared_terms = list(cm.shared_canonical_terms)
            conflicting_pairs = list(cm.conflicting_concept_pairs)
            uncertain_terms = list(cm.uncertain_terms)
            if cm.has_uncertain_terminology or cm.uncertain_terms:
                missing_or_uncertain.append(
                    f"Uncertain medical terminology present: {', '.join(cm.uncertain_terms)}."
                )
            if cm.has_conflicting_concepts:
                differences.append(
                    f"Conflicting clinical concepts: {', '.join(cm.conflicting_concept_pairs)}."
                )
                categories.append(DifferenceCategory.CLINICAL_REQUIREMENT_DIFFERENCE)

        if cond_concepts_a and cond_concepts_b and not (cond_concepts_a & cond_concepts_b):
            pair_desc = f"{sorted(cond_concepts_a)} vs {sorted(cond_concepts_b)}"
            if pair_desc not in conflicting_pairs:
                conflicting_pairs.append(pair_desc)
            msg = f"Clinical conditions differ across policies: {pair_desc}."
            if msg not in differences:
                differences.append(msg)
            categories.append(DifferenceCategory.CLINICAL_REQUIREMENT_DIFFERENCE)
        if proc_concepts_a and proc_concepts_b and not (proc_concepts_a & proc_concepts_b):
            pair_desc = f"{sorted(proc_concepts_a)} vs {sorted(proc_concepts_b)}"
            if pair_desc not in conflicting_pairs:
                conflicting_pairs.append(pair_desc)
            msg = f"Procedures/services differ across policies: {pair_desc}."
            if msg not in differences:
                differences.append(msg)
            categories.append(DifferenceCategory.CLINICAL_REQUIREMENT_DIFFERENCE)

        for lbl, node in (("A", node_a), ("B", node_b)):
            if node is not None and node.requires_manual_review:
                for rsn in node.review_reasons:
                    if rsn not in missing_or_uncertain:
                        missing_or_uncertain.append(f"Policy {lbl} graph flag: {rsn}")

        # Compare metrics (Thresholds, Ages, Durations, Payment frequencies)
        specs_a = self._extract_metric_specs(text_a, node_a, rule_a, index)
        specs_b = self._extract_metric_specs(text_b, node_b, rule_b, index)
        metric_comparisons, metric_cats, metric_diffs, metric_uncertainty = (
            self._compare_metrics(specs_a, specs_b)
        )
        categories.extend(metric_cats)
        differences.extend(metric_diffs)
        if metric_uncertainty:
            missing_or_uncertain.append(metric_uncertainty)

        # Coverage & Exclusion polarity + Explicit negation
        pos_a = bool(_POSITIVE_COVERAGE_RE.search(text_a))
        neg_a = bool(_NEGATIVE_COVERAGE_RE.search(text_a)) or (
            node_a is not None and node_a.node_type == NodeType.EXCLUSION
        ) or ("exclusion" in pair.category_a.lower())
        pos_b = bool(_POSITIVE_COVERAGE_RE.search(text_b))
        neg_b = bool(_NEGATIVE_COVERAGE_RE.search(text_b)) or (
            node_b is not None and node_b.node_type == NodeType.EXCLUSION
        ) or ("exclusion" in pair.category_b.lower())

        # An exclusion marker like "excluded" takes precedence if both words happen in a sentence
        eff_neg_a = neg_a
        eff_neg_b = neg_b
        eff_pos_a = pos_a and not neg_a
        eff_pos_b = pos_b and not neg_b

        coverage_polarity_conflict = False
        explicit_negation_conflict = False
        is_exclusion_involved = (
            (node_a is not None and node_a.node_type == NodeType.EXCLUSION)
            or (node_b is not None and node_b.node_type == NodeType.EXCLUSION)
            or "exclusion" in pair.category_a.lower()
            or "exclusion" in pair.category_b.lower()
            or "excluded" in text_a.lower()
            or "excluded" in text_b.lower()
        )

        # Authorization polarity & documentation differences
        docs_a = {kw for kw in _DOC_KEYWORDS if kw in text_a.lower()}
        docs_b = {kw for kw in _DOC_KEYWORDS if kw in text_b.lower()}
        auth_req_a = bool(_AUTH_REQ_RE.search(text_a))
        auth_no_a = bool(_AUTH_NOT_REQ_RE.search(text_a))
        auth_req_b = bool(_AUTH_REQ_RE.search(text_b))
        auth_no_b = bool(_AUTH_NOT_REQ_RE.search(text_b))
        authorization_polarity_conflict = (auth_req_a and auth_no_b) or (auth_no_a and auth_req_b)

        if (eff_pos_a and eff_neg_b) or (eff_neg_a and eff_pos_b):
            explicit_negation_conflict = True
            if is_exclusion_involved or (eff_pos_a and eff_neg_b) or (eff_neg_a and eff_pos_b):
                coverage_polarity_conflict = True
                categories.append(
                    DifferenceCategory.EXCLUSION_DIFFERENCE
                    if is_exclusion_involved
                    else DifferenceCategory.COVERAGE_DIFFERENCE
                )
                differences.append(
                    "Direct coverage/exclusion polarity difference: one statement authorizes/covers while the other excludes or denies."
                )
        elif (
            pair.match_result is not None
            and pair.match_result.requirement_comparison.negation_mismatch
            and not authorization_polarity_conflict
        ):
            explicit_negation_conflict = True
            categories.append(DifferenceCategory.COVERAGE_DIFFERENCE)
            differences.append("Negation difference detected between compared statements.")
        if authorization_polarity_conflict:
            categories.append(DifferenceCategory.AUTHORIZATION_DIFFERENCE)
            differences.append(
                "Authorization requirement conflict: prior authorization required in one policy vs not required in the other."
            )
        elif (
            not authorization_polarity_conflict
            and docs_a == docs_b
            and (
                (
                    ("authorization" in pair.category_a.lower() and "documentation" not in pair.category_a.lower())
                    or ("authorization" in pair.category_b.lower() and "documentation" not in pair.category_b.lower())
                )
                or (auth_req_a != auth_req_b)
                or (auth_no_a != auth_no_b)
            )
        ):
            if text_a.lower() != text_b.lower() and not (
                pair.match_result is not None
                and pair.match_result.classification
                in {MatchClassification.EXACT_MATCH, MatchClassification.SEMANTICALLY_EQUIVALENT}
            ):
                categories.append(DifferenceCategory.AUTHORIZATION_DIFFERENCE)
                differences.append("Authorization conditions differ between policies.")

        if docs_a != docs_b:
            categories.append(DifferenceCategory.DOCUMENTATION_DIFFERENCE)
            differences.append(
                f"Documentation requirements differ: A={sorted(docs_a) or ['none']} vs B={sorted(docs_b) or ['none']}."
            )

        # Payment differences
        is_payment = (
            "payment" in pair.category_a.lower()
            or "payment" in pair.category_b.lower()
            or (node_a is not None and node_a.node_type == NodeType.PAYMENT_CONDITION)
            or (node_b is not None and node_b.node_type == NodeType.PAYMENT_CONDITION)
        )
        if is_payment and (
            metric_diffs
            or (
                pair.match_result is not None
                and pair.match_result.classification
                not in {MatchClassification.EXACT_MATCH, MatchClassification.SEMANTICALLY_EQUIVALENT}
            )
        ):
            categories.append(DifferenceCategory.PAYMENT_DIFFERENCE)
            if not metric_diffs:
                differences.append("Payment/reimbursement conditions differ.")

        # Requirement strength difference (mandatory vs permissive)
        strength_a = self._detect_strength(text_a, pair.prov_a)
        strength_b = self._detect_strength(text_b, pair.prov_b)
        req_strength_diff = (
            strength_a != strength_b
            and strength_a != "unspecified"
            and strength_b != "unspecified"
        ) or bool(
            pair.match_result is not None
            and pair.match_result.requirement_comparison.requirement_strength_mismatch
        )
        if req_strength_diff:
            categories.append(DifferenceCategory.COVERAGE_DIFFERENCE)
            differences.append(
                f"Requirement strength differs ({strength_a} vs {strength_b})."
            )

        # Missing evidence check
        if not ev_refs:
            missing_or_uncertain.append("No supporting source evidence attached to either statement.")

        # Merge Module 4 identified differences unless Module 7 proved identical converted metrics
        metrics_all_equiv = (
            bool(metric_comparisons)
            and len(specs_a) == len(specs_b) == len(metric_comparisons)
            and all(mc.numerically_equivalent is True for mc in metric_comparisons)
        )
        if pair.match_result is not None and not metrics_all_equiv:
            for m_diff in pair.match_result.identified_differences:
                if m_diff not in differences:
                    differences.append(m_diff)

        # Choose primary category deterministically by domain priority
        dedup_cats = list(dict.fromkeys(categories))
        primary_category = self._select_primary_category(
            dedup_cats,
            pair=pair,
            node_a=node_a,
            node_b=node_b,
            differences=differences,
            missing_or_uncertain=missing_or_uncertain,
        )

        context = self.provenance_tracker.build_context(
            match_result=pair.match_result,
            node_a=node_a,
            node_b=node_b,
            rule_a=rule_a,
            rule_b=rule_b,
            eval_a=eval_a,
            eval_b=eval_b,
            index=index,
            patient_pop_a=pop_a,
            patient_pop_b=pop_b,
            population_comparable=population_comparable,
            exceptions_a=exc_a,
            exceptions_b=exc_b,
            shared_terms=shared_terms,
            conflicting_pairs=conflicting_pairs,
            uncertain_terms=uncertain_terms,
        )

        diff_id = f"DIFF::{pair.policy_a_id}::{pair.policy_b_id}::{_short_hash(pair.pair_id + '|' + text_a + '|' + text_b)}"
        return PolicyDifference(
            difference_id=diff_id,
            policy_a_id=pair.policy_a_id,
            policy_b_id=pair.policy_b_id,
            statement_a_id=pair.statement_a_id,
            statement_b_id=pair.statement_b_id,
            category_a=pair.category_a,
            category_b=pair.category_b,
            original_statement_a=text_a,
            original_statement_b=text_b,
            normalized_statement_a=norm_a,
            normalized_statement_b=norm_b,
            candidate_categories=dedup_cats,
            primary_category=primary_category,
            coverage_polarity_conflict=coverage_polarity_conflict,
            explicit_negation_conflict=explicit_negation_conflict,
            authorization_polarity_conflict=authorization_polarity_conflict,
            requirement_strength_difference=req_strength_diff,
            population_mismatch=population_mismatch,
            exception_or_condition_mismatch=exception_mismatch,
            has_metric_unit_or_identity_uncertainty=bool(metric_uncertainty),
            metric_comparisons=metric_comparisons,
            detected_differences=list(dict.fromkeys(differences)),
            context=context,
            supporting_evidence=ev_refs,
            verification_status_a=ver_a,
            verification_status_b=ver_b,
            verification_notes=ver_notes,
            missing_or_uncertain_reasons=list(dict.fromkeys(missing_or_uncertain)),
        )

    def _extract_metric_specs(
        self,
        text: str,
        node: Optional[GraphNode],
        rule: Optional[PolicyRule],
        index: GraphRuleIndex,
    ) -> list[ThresholdSpec]:
        specs: list[ThresholdSpec] = []
        seen: set[tuple[str, str, str, str]] = set()

        def _add_spec(sp: ThresholdSpec) -> None:
            norm_unit = _canonical_unit(sp.unit)
            if norm_unit.startswith("per_"):
                norm_unit = norm_unit.rstrip("s")
            sig = (
                _canon_metric(sp.metric_name, sp.metric_concept),
                sp.operator,
                sp.value,
                norm_unit,
            )
            if sig not in seen:
                seen.add(sig)
                specs.append(sp)

        if rule is not None:
            for sp in list(rule.thresholds) + list(rule.durations):
                _add_spec(sp)

        if not specs and node is not None:
            rb = RuleBuilder()
            for child in index.linked_child_nodes(node):
                if child.node_type == NodeType.CLINICAL_METRIC:
                    _add_spec(rb._spec_from_metric_node(child, orig_text=text))

        # Payment frequency limits (e.g. "1 per 12 months") take priority over bare durations
        norm_txt = _replace_number_words(text)
        freq_spans: list[str] = []
        for fm in _FREQ_RE.finditer(norm_txt):
            freq_spans.append(fm.group(0).lower())
            raw_c = fm.group("count").lower()
            c_val = {"once": "1", "twice": "2"}.get(raw_c, raw_c)
            p_val = fm.group("period") or "1"
            u_val = fm.group("unit").lower().rstrip("s")
            _add_spec(
                ThresholdSpec(
                    metric_name="service_frequency",
                    metric_concept="service_frequency",
                    operator="<=",
                    value=c_val,
                    unit=f"per_{p_val}_{u_val}",
                    raw_expression=fm.group(0),
                )
            )

        for age_m in _AGE_INLINE_RE.finditer(norm_txt):
            phrase = age_m.group(0).lower()
            op = ">="
            if "under" in phrase or "< " in phrase or "less than" in phrase:
                op = "<"
            elif "<=" in phrase:
                op = "<="
            elif "older than" in phrase or "over " in phrase or ("greater than" in phrase and "equal" not in phrase):
                op = ">"
            _add_spec(
                ThresholdSpec(
                    metric_name="age",
                    metric_concept="age",
                    operator=op,  # type: ignore[arg-type]
                    value=age_m.group("val"),
                    unit=age_m.group("unit"),
                    raw_expression=age_m.group(0),
                    is_age=True,
                )
            )

        for t in _extract_thresholds(text):
            c_metric = _canon_metric(t.metric_concept or t.raw_text, t.metric_concept)
            if c_metric == "age" and any(s.is_age for s in specs):
                continue
            op_val = "=" if t.operator == "exact" else (t.operator if t.operator != "not_specified" else ">=")
            _add_spec(
                ThresholdSpec(
                    metric_name=t.metric_concept or "threshold",
                    metric_concept=c_metric,
                    operator=op_val,  # type: ignore[arg-type]
                    value=t.raw_value,
                    unit=t.unit or NOT_SPECIFIED,
                    raw_expression=t.raw_text,
                )
            )

        for d in _extract_durations(text):
            if d.is_age or d.metric_concept == "age" or any(s.is_age for s in specs):
                continue
            if any(d.raw_text.lower() in fs or d.raw_text.lower().rstrip("s") in fs for fs in freq_spans):
                continue
            op_d = ">=" if d.operator in {"exact", "not_specified"} else d.operator
            _add_spec(
                ThresholdSpec(
                    metric_name="duration",
                    metric_concept="duration",
                    operator=op_d,  # type: ignore[arg-type]
                    value=d.raw_value,
                    unit=d.unit or NOT_SPECIFIED,
                    raw_expression=d.raw_text,
                    is_duration=True,
                )
            )

        return specs

    def _compare_metrics(
        self,
        specs_a: list[ThresholdSpec],
        specs_b: list[ThresholdSpec],
    ) -> tuple[list[MetricComparisonDetail], list[DifferenceCategory], list[str], Optional[str]]:
        details: list[MetricComparisonDetail] = []
        cats: list[DifferenceCategory] = []
        diffs: list[str] = []
        uncertainty: Optional[str] = None

        matched_b: set[int] = set()
        for sa in specs_a:
            ca = _canon_metric(sa.metric_name, sa.metric_concept)
            for idx_b, sb in enumerate(specs_b):
                if idx_b in matched_b:
                    continue
                cb = _canon_metric(sb.metric_name, sb.metric_concept)
                if ca != cb:
                    # Strictly refuse to compare distinct metrics even if units match
                    continue
                matched_b.add(idx_b)

                if sa.is_age or sb.is_age or ca == "age":
                    cat = DifferenceCategory.ELIGIBILITY_DIFFERENCE
                elif sa.is_duration and sb.is_duration:
                    cat = DifferenceCategory.DURATION_DIFFERENCE
                elif ca == "service_frequency":
                    cat = DifferenceCategory.PAYMENT_DIFFERENCE
                else:
                    cat = DifferenceCategory.THRESHOLD_DIFFERENCE

                val_a, _ = _parse_numeric_and_unit(sa.value)
                val_b, _ = _parse_numeric_and_unit(sb.value)
                c_u_a = _canonical_unit(sa.unit)
                c_u_b = _canonical_unit(sb.unit)
                if c_u_a.startswith("per_"):
                    c_u_a = c_u_a.rstrip("s")
                if c_u_b.startswith("per_"):
                    c_u_b = c_u_b.rstrip("s")

                if val_a is None or val_b is None:
                    details.append(
                        MetricComparisonDetail(
                            metric_name=sa.metric_name,
                            metric_concept=ca,
                            is_duration=sa.is_duration,
                            is_age=sa.is_age,
                            operator_a=sa.operator,
                            value_a=sa.value,
                            unit_a=sa.unit,
                            operator_b=sb.operator,
                            value_b=sb.value,
                            unit_b=sb.unit,
                            same_metric=True,
                            units_compatible=False,
                            numerically_equivalent=None,
                            difference_description=f"Non-numeric threshold on metric '{sa.metric_name}'.",
                        )
                    )
                    uncertainty = f"Non-numeric threshold on '{sa.metric_name}' prevents deterministic comparison."
                    continue

                if c_u_a == c_u_b:
                    conv_b = val_b
                    err = None
                elif c_u_a == NOT_SPECIFIED or c_u_b == NOT_SPECIFIED:
                    conv_b = None
                    err = f"Unit present on only one side for '{sa.metric_name}' ({sa.unit} vs {sb.unit})."
                else:
                    conv_b, _, err = _convert_if_supported(
                        val_b, c_u_b, c_u_a, metric_concept=ca
                    )

                if err is not None or conv_b is None:
                    details.append(
                        MetricComparisonDetail(
                            metric_name=sa.metric_name,
                            metric_concept=ca,
                            is_duration=sa.is_duration,
                            is_age=sa.is_age,
                            operator_a=sa.operator,
                            value_a=sa.value,
                            unit_a=sa.unit,
                            operator_b=sb.operator,
                            value_b=sb.value,
                            unit_b=sb.unit,
                            same_metric=True,
                            units_compatible=False,
                            numerically_equivalent=None,
                            difference_description=err,
                        )
                    )
                    cats.append(cat)
                    diffs.append(err)
                    uncertainty = err
                    continue

                same_val = abs(val_a - conv_b) <= 1e-9 and sa.max_value == sb.max_value
                same_op = sa.operator == sb.operator
                if same_val and same_op:
                    details.append(
                        MetricComparisonDetail(
                            metric_name=sa.metric_name,
                            metric_concept=ca,
                            is_duration=sa.is_duration,
                            is_age=sa.is_age,
                            operator_a=sa.operator,
                            value_a=sa.value,
                            max_value_a=sa.max_value,
                            unit_a=sa.unit,
                            operator_b=sb.operator,
                            value_b=sb.value,
                            max_value_b=sb.max_value,
                            unit_b=sb.unit,
                            same_metric=True,
                            units_compatible=True,
                            numerically_equivalent=True,
                        )
                    )
                else:
                    desc = (
                        f"{sa.metric_name}: Policy A ({sa.raw_expression}) vs "
                        f"Policy B ({sb.raw_expression})."
                    )
                    details.append(
                        MetricComparisonDetail(
                            metric_name=sa.metric_name,
                            metric_concept=ca,
                            is_duration=sa.is_duration,
                            is_age=sa.is_age,
                            operator_a=sa.operator,
                            value_a=sa.value,
                            max_value_a=sa.max_value,
                            unit_a=sa.unit,
                            operator_b=sb.operator,
                            value_b=sb.value,
                            max_value_b=sb.max_value,
                            unit_b=sb.unit,
                            same_metric=True,
                            units_compatible=True,
                            numerically_equivalent=False,
                            difference_description=desc,
                        )
                    )
                    cats.append(cat)
                    diffs.append(desc)

        # Report metrics present in only one policy if unmatched same-type metric didn't pair
        unmatched_a = [
            sa for sa in specs_a
            if not any(
                d.metric_concept == _canon_metric(sa.metric_name, sa.metric_concept)
                for d in details
            )
        ]
        unmatched_b = [
            sb for idx_b, sb in enumerate(specs_b) if idx_b not in matched_b
        ]
        if unmatched_a or unmatched_b:
            for sp in unmatched_a + unmatched_b:
                c_sp = _canon_metric(sp.metric_name, sp.metric_concept)
                if sp.is_duration:
                    cats.append(DifferenceCategory.DURATION_DIFFERENCE)
                elif sp.is_age:
                    cats.append(DifferenceCategory.ELIGIBILITY_DIFFERENCE)
                elif c_sp == "service_frequency":
                    cats.append(DifferenceCategory.PAYMENT_DIFFERENCE)
                else:
                    cats.append(DifferenceCategory.THRESHOLD_DIFFERENCE)
            diffs.append(
                "One policy specifies quantitative/clinical metric requirement(s) omitted in the other: "
                f"A={[s.raw_expression for s in unmatched_a] or ['none']} vs B={[s.raw_expression for s in unmatched_b] or ['none']}."
            )

        return details, cats, diffs, uncertainty

    @staticmethod
    def _detect_populations(text: str) -> list[str]:
        return [name for name, pat in _POPULATION_MARKERS.items() if pat.search(text)]

    @staticmethod
    def _extract_exceptions(text: str) -> list[str]:
        return [m.group(0).strip(" .,:;") for m in _EXCEPTION_RE.finditer(text)]

    @staticmethod
    def _detect_strength(
        text: str, prov: Optional[StatementEvidenceProvenance]
    ) -> str:
        if prov is not None and prov.requirement_level != RequirementStrength.NOT_SPECIFIED:
            if prov.requirement_level == RequirementStrength.MANDATORY:
                return "mandatory"
            if prov.requirement_level in {
                RequirementStrength.RECOMMENDED,
                RequirementStrength.CONDITIONAL,
            }:
                return prov.requirement_level.value
        if _PERMISSIVE_WORDS_RE.search(text):
            return "permissive"
        if _MANDATORY_WORDS_RE.search(text):
            return "mandatory"
        return "unspecified"

    @staticmethod
    def _select_primary_category(
        categories: list[DifferenceCategory],
        pair: ComparableStatementPair,
        node_a: Optional[GraphNode],
        node_b: Optional[GraphNode],
        differences: list[str],
        missing_or_uncertain: list[str],
    ) -> DifferenceCategory:
        if missing_or_uncertain and not categories:
            return DifferenceCategory.UNRESOLVED_DIFFERENCE

        priority = [
            DifferenceCategory.EXCLUSION_DIFFERENCE,
            DifferenceCategory.AUTHORIZATION_DIFFERENCE,
            DifferenceCategory.COVERAGE_DIFFERENCE,
            DifferenceCategory.DURATION_DIFFERENCE,
            DifferenceCategory.THRESHOLD_DIFFERENCE,
            DifferenceCategory.ELIGIBILITY_DIFFERENCE,
            DifferenceCategory.PAYMENT_DIFFERENCE,
            DifferenceCategory.DOCUMENTATION_DIFFERENCE,
            DifferenceCategory.CLINICAL_REQUIREMENT_DIFFERENCE,
            DifferenceCategory.SEMANTIC_DIFFERENCE,
        ]
        for cat in priority:
            if cat in categories:
                return cat

        if pair.match_result is not None and pair.match_result.classification in {
            MatchClassification.EXACT_MATCH,
            MatchClassification.SEMANTICALLY_EQUIVALENT,
        } and not differences:
            return DifferenceCategory.NO_MATERIAL_DIFFERENCE

        if differences:
            if (
                node_a is not None
                and node_a.node_type == NodeType.ELIGIBILITY_CRITERION
            ) or "eligibility" in pair.category_a.lower():
                return DifferenceCategory.ELIGIBILITY_DIFFERENCE
            return DifferenceCategory.SEMANTIC_DIFFERENCE

        return DifferenceCategory.NO_MATERIAL_DIFFERENCE

    @staticmethod
    def _graph_concepts(
        node: Optional[GraphNode],
        target_type: NodeType,
        index: GraphRuleIndex,
    ) -> set[str]:
        if node is None:
            return set()
        results: set[str] = set()
        for child in index.linked_child_nodes(node):
            if child.node_type == target_type:
                results.add(
                    child.concept_id
                    or (child.normalized_name or child.display_name).strip().lower()
                )
        return results

    @staticmethod
    def _unmatched_pair_comparable(ua: Any, ub: Any) -> bool:
        """Identify compatible policy pairs that Module 4 excluded (e.g. NOT_EQUIVALENT)."""
        cat_a = (ua.category or "").lower()
        cat_b = (ub.category or "").lower()
        cov_set = {"coverage_condition", "medical_necessity", "exclusion"}
        auth_set = {"authorization_condition", "authorization_documentation"}
        clin_set = {"clinical_criterion", "clinical_threshold", "eligibility_criterion"}
        same_domain = (
            (cat_a == cat_b)
            or (cat_a in cov_set and cat_b in cov_set)
            or (cat_a in auth_set and cat_b in auth_set)
            or (cat_a in clin_set and cat_b in clin_set)
        )
        if not same_domain:
            return False
        stop = {"is", "are", "the", "a", "an", "for", "of", "to", "in", "by", "or", "and", "not", "be", "must", "may", "after"}
        ta = {t for t in re.findall(r"[a-z0-9]+", ua.normalized_statement.lower()) if t not in stop}
        tb = {t for t in re.findall(r"[a-z0-9]+", ub.normalized_statement.lower()) if t not in stop}
        if not ta or not tb:
            return False
        jaccard = len(ta & tb) / len(ta | tb)
        if cat_a == cat_b == "authorization_documentation":
            return jaccard >= 0.10
        return jaccard >= 0.25

    @staticmethod
    def _pair_key(
        pid_a: str, sid_a: str, txt_a: str, pid_b: str, sid_b: str, txt_b: str
    ) -> tuple[str, str, str, str]:
        left = (pid_a, f"{sid_a}:{txt_a.strip().lower()}")
        right = (pid_b, f"{sid_b}:{txt_b.strip().lower()}")
        ordered = sorted([left, right])
        return (ordered[0][0], ordered[0][1], ordered[1][0], ordered[1][1])
