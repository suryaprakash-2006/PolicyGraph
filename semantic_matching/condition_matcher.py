"""Clinical condition, threshold, duration, negation, and strength comparison for Module 4."""

from __future__ import annotations

import re

from normalization.normalization_schema import NormalizedStatement
from schemas.policy_schema import RequirementStrength
from semantic_matching.matching_schema import ConditionComparisonResult
from verification.contradiction_checker import (
    _CONDITIONAL_CLAUSE_RE,
    _DEFINITIVE_COVERAGE_RE,
    _EXCEPTION_CLAUSE_RE,
    _MANDATORY_RE,
    _NEGATIVE_AUTH_RE,
    _NEGATIVE_COVERAGE_RE,
    _PERMISSIVE_COVERAGE_RE,
    _PERMISSIVE_OR_RECOMMENDED_RE,
    _POSITIVE_AUTH_RE,
    _POSITIVE_COVERAGE_RE,
    _extract_durations,
    _extract_thresholds,
    _metrics_relation,
    _operators_conflict,
    _polarity,
    _tokenize_content,
)

# Normalize common non-medical policy phrasing variants when comparing conditions.
_POLICY_PHRASE_SYNONYMS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"\b(?:non-?surgical\s+(?:management|treatment|therapy|care)|"
            r"non-?operative\s+(?:management|treatment|therapy|care)|"
            r"conservative\s+(?:management|treatment|therapy|care))\b",
            flags=re.IGNORECASE,
        ),
        "conservative_management",
    ),
    (re.compile(r"\bfollowing\b", flags=re.IGNORECASE), "after"),
    (re.compile(r"\bwhen\s+medically\s+necessary\b", flags=re.IGNORECASE), "when clinically indicated"),
)


def _canonicalize_policy_phrases(text: str) -> str:
    out = text
    for pattern, repl in _POLICY_PHRASE_SYNONYMS:
        out = pattern.sub(repl, out)
    return out


def _tokens_match(clause_a: str, clause_b: str) -> bool:
    tok_a = _tokenize_content(_canonicalize_policy_phrases(clause_a))
    tok_b = _tokenize_content(_canonicalize_policy_phrases(clause_b))
    if not tok_a and not tok_b:
        return True
    if not tok_a or not tok_b:
        return False
    overlap = len(tok_a & tok_b)
    union = len(tok_a | tok_b)
    return (overlap / union) >= 0.55


class ConditionMatcher:
    """Compares clinical requirements, thresholds, durations, negation, and exceptions."""

    def compare(
        self,
        stmt_a: NormalizedStatement,
        stmt_b: NormalizedStatement,
    ) -> ConditionComparisonResult:
        """Compare clinical requirements and conditions between two normalized statements."""
        text_a = stmt_a.normalized_statement
        text_b = stmt_b.normalized_statement
        canon_a = _canonicalize_policy_phrases(text_a)
        canon_b = _canonicalize_policy_phrases(text_b)

        matching_conditions: list[str] = []
        identified_differences: list[str] = []
        threshold_diffs: list[str] = []
        duration_diffs: list[str] = []
        age_diffs: list[str] = []

        negation_mismatch = False
        strength_mismatch = False
        cond_or_exc_mismatch = False
        auth_or_excl_mismatch = False

        # 1. Negation and coverage/authorization polarity comparison
        cov_a = _polarity(text_a, _NEGATIVE_COVERAGE_RE, _POSITIVE_COVERAGE_RE)
        cov_b = _polarity(text_b, _NEGATIVE_COVERAGE_RE, _POSITIVE_COVERAGE_RE)
        if cov_a and cov_b and cov_a != cov_b:
            negation_mismatch = True
            identified_differences.append(
                f"Coverage polarity conflict: '{cov_a}' vs '{cov_b}'."
            )

        auth_a = _polarity(text_a, _NEGATIVE_AUTH_RE, _POSITIVE_AUTH_RE)
        auth_b = _polarity(text_b, _NEGATIVE_AUTH_RE, _POSITIVE_AUTH_RE)
        if auth_a and auth_b and auth_a != auth_b:
            negation_mismatch = True
            identified_differences.append(
                f"Authorization polarity conflict: '{auth_a}' vs '{auth_b}'."
            )

        # Fallback negation check using Module 3 preserved negation markers
        neg_a = set(stmt_a.preserved_features.negation_markers)
        neg_b = set(stmt_b.preserved_features.negation_markers)
        if (bool(neg_a) != bool(neg_b)) and not negation_mismatch:
            negation_mismatch = True
            identified_differences.append(
                f"Negation mismatch: {sorted(neg_a) or ['none']} vs {sorted(neg_b) or ['none']}."
            )

        # 2. Exclusion vs coverage category conflict
        if (stmt_a.category == "exclusion") != (stmt_b.category == "exclusion"):
            if stmt_a.category != "not_specified" and stmt_b.category != "not_specified":
                auth_or_excl_mismatch = True
                identified_differences.append(
                    f"Statement category conflict: '{stmt_a.category}' vs '{stmt_b.category}'."
                )

        # 3. Duration and age limit comparisons
        dur_a = _extract_durations(canon_a)
        dur_b = _extract_durations(canon_b)
        if dur_a or dur_b:
            if bool(dur_a) != bool(dur_b):
                item = (dur_a or dur_b)[0]
                msg = (
                    f"{'Age limit' if item.is_age else 'Duration'} specified in only one policy: "
                    f"'{item.raw_text}'."
                )
                if item.is_age:
                    age_diffs.append(msg)
                else:
                    duration_diffs.append(msg)
                identified_differences.append(msg)
            else:
                for da in dur_a:
                    same_dim = [db for db in dur_b if db.unit == da.unit and db.is_age == da.is_age]
                    if not same_dim:
                        msg = (
                            f"{'Age' if da.is_age else 'Duration'} unit mismatch for '{da.raw_text}'."
                        )
                        (age_diffs if da.is_age else duration_diffs).append(msg)
                        identified_differences.append(msg)
                        continue
                    compatible = any(
                        abs(db.value - da.value) < 1e-9
                        and not _operators_conflict(da.operator, db.operator)
                        for db in same_dim
                    )
                    if compatible:
                        matching_conditions.append(
                            f"{'Age requirement' if da.is_age else 'Duration requirement'}: {da.raw_text}"
                        )
                    else:
                        msg = (
                            f"{'Age limit' if da.is_age else 'Duration'} mismatch: "
                            f"'{da.raw_text}' vs '{same_dim[0].raw_text}'."
                        )
                        (age_diffs if da.is_age else duration_diffs).append(msg)
                        identified_differences.append(msg)

        # 4. Metric-aware numerical thresholds
        th_a = _extract_thresholds(canon_a)
        th_b = _extract_thresholds(canon_b)
        if th_a or th_b:
            if bool(th_a) != bool(th_b):
                item = (th_a or th_b)[0]
                msg = f"Clinical threshold specified in only one policy: '{item.raw_text}'."
                threshold_diffs.append(msg)
                identified_differences.append(msg)
            else:
                for ta in th_a:
                    matched = [
                        tb
                        for tb in th_b
                        if _metrics_relation(ta, tb) == "match"
                        and (ta.unit == tb.unit or not ta.unit or not tb.unit)
                    ]
                    if not matched:
                        msg = (
                            f"Threshold metric mismatch or unaligned unit for '{ta.raw_text}' "
                            f"vs '{th_b[0].raw_text}'."
                        )
                        threshold_diffs.append(msg)
                        identified_differences.append(msg)
                        continue
                    compatible = any(
                        abs(tb.value - ta.value) < 1e-9
                        and not _operators_conflict(ta.operator, tb.operator)
                        for tb in matched
                    )
                    if compatible:
                        matching_conditions.append(
                            f"Threshold ({ta.metric_concept or 'clinical'}): {ta.raw_text}"
                        )
                    else:
                        msg = (
                            f"Threshold mismatch for {ta.metric_concept or 'clinical metric'}: "
                            f"'{ta.raw_text}' vs '{matched[0].raw_text}'."
                        )
                        threshold_diffs.append(msg)
                        identified_differences.append(msg)

        # 5. Mandatory vs permissive language / requirement strength
        masked_a = _NEGATIVE_AUTH_RE.sub(" ", text_a)
        masked_b = _NEGATIVE_AUTH_RE.sub(" ", text_b)

        def_cov_a = bool(_DEFINITIVE_COVERAGE_RE.search(masked_a)) and not bool(
            _PERMISSIVE_COVERAGE_RE.search(masked_a)
        )
        perm_cov_a = bool(_PERMISSIVE_COVERAGE_RE.search(masked_a))
        def_cov_b = bool(_DEFINITIVE_COVERAGE_RE.search(masked_b)) and not bool(
            _PERMISSIVE_COVERAGE_RE.search(masked_b)
        )
        perm_cov_b = bool(_PERMISSIVE_COVERAGE_RE.search(masked_b))

        if (def_cov_a and perm_cov_b) or (def_cov_b and perm_cov_a):
            strength_mismatch = True
            identified_differences.append(
                "Coverage strength mismatch: definitive coverage ('is covered') vs "
                "permissive consideration/coverage ('may be considered' / 'may be covered')."
            )

        mand_a = bool(_MANDATORY_RE.search(masked_a)) or (
            stmt_a.requirement_level == RequirementStrength.MANDATORY
        )
        perm_a = bool(_PERMISSIVE_OR_RECOMMENDED_RE.search(masked_a)) or (
            stmt_a.requirement_level == RequirementStrength.RECOMMENDED
        )
        mand_b = bool(_MANDATORY_RE.search(masked_b)) or (
            stmt_b.requirement_level == RequirementStrength.MANDATORY
        )
        perm_b = bool(_PERMISSIVE_OR_RECOMMENDED_RE.search(masked_b)) or (
            stmt_b.requirement_level == RequirementStrength.RECOMMENDED
        )
        if ((mand_a and not perm_a) and (perm_b and not mand_b)) or (
            (mand_b and not perm_b) and (perm_a and not mand_a)
        ):
            strength_mismatch = True
            identified_differences.append(
                "Requirement strength mismatch: mandatory requirement vs permissive/recommended language."
            )

        # 6. Conditional clauses and exceptions
        conds_a = [m.group("clause").strip() for m in _CONDITIONAL_CLAUSE_RE.finditer(canon_a)]
        conds_b = [m.group("clause").strip() for m in _CONDITIONAL_CLAUSE_RE.finditer(canon_b)]
        if conds_a or conds_b:
            if bool(conds_a) != bool(conds_b):
                cond_or_exc_mismatch = True
                clause = (conds_a or conds_b)[0]
                identified_differences.append(
                    f"Conditional requirement present in only one policy: '{clause}'."
                )
            else:
                for ca in conds_a:
                    if any(_tokens_match(ca, cb) for cb in conds_b):
                        matching_conditions.append(f"Condition: {ca}")
                    else:
                        cond_or_exc_mismatch = True
                        identified_differences.append(
                            f"Conditional requirement differs: '{ca}' vs '{conds_b[0]}'."
                        )

        excs_a = [m.group("clause").strip() for m in _EXCEPTION_CLAUSE_RE.finditer(canon_a)]
        excs_b = [m.group("clause").strip() for m in _EXCEPTION_CLAUSE_RE.finditer(canon_b)]
        if excs_a or excs_b:
            if bool(excs_a) != bool(excs_b):
                cond_or_exc_mismatch = True
                clause = (excs_a or excs_b)[0]
                identified_differences.append(
                    f"Exception clause present in only one policy: '{clause}'."
                )
            else:
                for ea in excs_a:
                    if any(_tokens_match(ea, eb) for eb in excs_b):
                        matching_conditions.append(f"Exception: {ea}")
                    else:
                        cond_or_exc_mismatch = True
                        identified_differences.append(
                            f"Exception differs: '{ea}' vs '{excs_b[0]}'."
                        )

        # Check conservative management / clinical action consistency even without "when/if" markers
        if "conservative_management" in canon_a and "conservative_management" in canon_b:
            matching_conditions.append("Conservative/non-surgical management requirement")

        has_material_conflict = negation_mismatch or auth_or_excl_mismatch
        has_partial_mismatch = (
            bool(threshold_diffs)
            or bool(duration_diffs)
            or bool(age_diffs)
            or strength_mismatch
            or cond_or_exc_mismatch
        )

        # Compute requirement & condition agreement scores cleanly.
        req_penalty = 0.0
        if negation_mismatch:
            req_penalty += 0.85
        if auth_or_excl_mismatch:
            req_penalty += 0.70
        if strength_mismatch:
            req_penalty += 0.30
        if duration_diffs or age_diffs or threshold_diffs:
            req_penalty += 0.35

        # Also verify action/predicate overlap when no structured mismatch occurred.
        action_overlap = _tokens_match(canon_a, canon_b)
        if not action_overlap and not has_material_conflict and not has_partial_mismatch:
            req_penalty += 0.35

        requirement_score = round(max(0.0, min(1.0, 1.0 - req_penalty)), 4)

        cond_penalty = 0.0
        if cond_or_exc_mismatch:
            cond_penalty += 0.45
        if duration_diffs or age_diffs or threshold_diffs:
            cond_penalty += 0.35
        if negation_mismatch:
            cond_penalty += 0.50
        condition_score = round(max(0.0, min(1.0, 1.0 - cond_penalty)), 4)

        return ConditionComparisonResult(
            requirement_agreement_score=requirement_score,
            condition_agreement_score=condition_score,
            matching_conditions=self._dedupe(matching_conditions),
            identified_differences=self._dedupe(identified_differences),
            threshold_differences=self._dedupe(threshold_diffs),
            duration_differences=self._dedupe(duration_diffs),
            age_differences=self._dedupe(age_diffs),
            negation_mismatch=negation_mismatch,
            requirement_strength_mismatch=strength_mismatch,
            condition_or_exception_mismatch=cond_or_exc_mismatch,
            authorization_or_exclusion_mismatch=auth_or_excl_mismatch,
            has_material_conflict=has_material_conflict,
            has_partial_mismatch=has_partial_mismatch,
        )

    @staticmethod
    def _dedupe(items: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for item in items:
            if item not in seen:
                seen.add(item)
                out.append(item)
        return out
