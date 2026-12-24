"""Deterministic and LLM-assisted discrepancy & contradiction checker for Module 2."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from schemas.policy_schema import AmbiguitySeverity, RequirementStrength
from verification.verification_schema import (
    ContradictionResult,
    DiscrepancyType,
    EvidenceMatchResult,
)

_NUMBER_WORDS: dict[str, str] = {
    "zero": "0",
    "one": "1",
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
    "thirteen": "13",
    "fourteen": "14",
    "fifteen": "15",
    "sixteen": "16",
    "seventeen": "17",
    "eighteen": "18",
    "nineteen": "19",
    "twenty": "20",
    "thirty": "30",
    "forty": "40",
    "fifty": "50",
    "sixty": "60",
    "ninety": "90",
}

_DURATION_PATTERN = re.compile(
    r"(?P<op>>=|<=|>|<|at\s+least|more\s+than|greater\s+than|less\s+than|fewer\s+than|up\s+to|minimum\s+of|maximum\s+of)?\s*"
    r"(?P<val>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>days?|weeks?|months?|years?)\b"
    r"(?P<after>(?:\s+of\s+age|\s+old)?)",
    flags=re.IGNORECASE,
)

_AGE_PREFIX_PATTERN = re.compile(r"\b(?:age|aged|older\s+than|younger\s+than)\s*$", re.IGNORECASE)

_THRESHOLD_PATTERN = re.compile(
    r"(?P<op>>=|<=|>|<|=|at\s+least|more\s+than|greater\s+than|less\s+than|up\s+to)\s*"
    r"(?P<val>\d+(?:\.\d+)?(?:/\d+)?)\s*"
    r"(?P<unit>%|kg/m2|kg/m\^2|mg/dl|mmhg|points?|vas|years?|months?|weeks?|days?)?",
    flags=re.IGNORECASE,
)

_NEGATIVE_COVERAGE_RE = re.compile(
    r"\b(?:not\s+covered|never\s+covered|non-?covered|excluded|not\s+medically\s+necessary|not\s+reimbursable)\b",
    flags=re.IGNORECASE,
)
_POSITIVE_COVERAGE_RE = re.compile(
    r"\b(?:is\s+covered|are\s+covered|conditionally\s+covered|may\s+be\s+covered|considered\s+medically\s+necessary|is\s+reimbursable)\b",
    flags=re.IGNORECASE,
)

_NEGATIVE_AUTH_RE = re.compile(
    r"\b(?:prior\s+authorization\s+is\s+not\s+required|no\s+prior\s+authorization\s+(?:is\s+)?required|authorization\s+is\s+waived|prior\s+authorization\s+is\s+waived|not\s+required)\b",
    flags=re.IGNORECASE,
)
_POSITIVE_AUTH_RE = re.compile(
    r"\b(?:prior\s+authorization\s+is\s+required|requires?\s+prior\s+authorization|authorization\s+is\s+mandatory)\b",
    flags=re.IGNORECASE,
)

_MANDATORY_RE = re.compile(
    r"\b(?:must|shall|is\s+required|are\s+required|mandatory|required\s+to)\b",
    flags=re.IGNORECASE,
)
_PERMISSIVE_OR_RECOMMENDED_RE = re.compile(
    r"\b(?:may\s+be\s+considered|may\s+consider|should|recommended|suggested|optional|may(?!\s+not\b))\b",
    flags=re.IGNORECASE,
)

_DEFINITIVE_COVERAGE_RE = re.compile(
    r"\b(?:is\s+covered|are\s+covered)\b",
    flags=re.IGNORECASE,
)
_PERMISSIVE_COVERAGE_RE = re.compile(
    r"\b(?:may\s+be\s+covered|may\s+be\s+considered)\b",
    flags=re.IGNORECASE,
)
_CONDITIONAL_COVERAGE_RE = re.compile(
    r"\b(?:conditionally\s+covered)\b",
    flags=re.IGNORECASE,
)

_EXCEPTION_CLAUSE_RE = re.compile(
    r"\b(?:unless|except(?:\s+for|\s+when)?|waived\s+for|exempt\s+from)\s+(?P<clause>[^.;]+)",
    flags=re.IGNORECASE,
)
_CONDITIONAL_CLAUSE_RE = re.compile(
    r"\b(?:only\s+if|only\s+when|when\s+clinically\s+indicated|provided\s+that|subject\s+to|if\s+and\s+only\s+if|when|if)\s+(?P<clause>[^.;]+)",
    flags=re.IGNORECASE,
)
_STRICT_CONDITIONAL_MARKERS_RE = re.compile(
    r"\b(?:only\s+if|only\s+when|when\s+clinically\s+indicated|provided\s+that|subject\s+to|if\s+and\s+only\s+if|conditionally\s+covered)\b",
    flags=re.IGNORECASE,
)

_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "a",
        "an",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "must",
        "shall",
        "should",
        "may",
        "can",
        "will",
        "for",
        "of",
        "at",
        "in",
        "on",
        "to",
        "with",
        "by",
        "from",
        "or",
        "and",
        "as",
        "that",
        "this",
        "these",
        "those",
        "when",
        "if",
        "unless",
        "except",
        "only",
        "than",
        "least",
        "more",
        "less",
        "fewer",
        "greater",
        "up",
        "minimum",
        "maximum",
        "score",
        "level",
        "value",
        "reading",
        "measurement",
        "baseline",
        "documented",
        "have",
        "has",
        "had",
        "completed",
        "persisted",
        "persist",
        "required",
        "covered",
        "considered",
        "member",
        "patient",
        "patients",
        "presents",
        "presenting",
    }
)

# Canonical medical concept groupings for accurate metric comparison.
_METRIC_CONCEPT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("bmi", re.compile(r"\b(?:bmi|body\s+mass\s+index)\b", re.IGNORECASE)),
    (
        "oxygen_saturation",
        re.compile(r"\b(?:oxygen\s+saturation|spo2|o2\s+sat(?:uration)?|pulse\s+oximetry)\b", re.IGNORECASE),
    ),
    (
        "pain_score",
        re.compile(r"\b(?:pain\s+severity|pain\s+score|visual\s+analog\s+scale|vas)\b", re.IGNORECASE),
    ),
    ("motor_strength", re.compile(r"\b(?:motor\s+strength|muscle\s+strength)\b", re.IGNORECASE)),
    ("lvef", re.compile(r"\b(?:ejection\s+fraction|lvef)\b", re.IGNORECASE)),
    ("hba1c", re.compile(r"\b(?:hba1c|a1c|hemoglobin\s+a1c|glycated\s+hemoglobin)\b", re.IGNORECASE)),
    ("blood_pressure", re.compile(r"\b(?:blood\s+pressure|systolic|diastolic|sbp|dbp)\b", re.IGNORECASE)),
    ("hemoglobin", re.compile(r"\b(?:hemoglobin|hgb)\b", re.IGNORECASE)),
    ("creatinine", re.compile(r"\b(?:creatinine|egfr)\b", re.IGNORECASE)),
    (
        "conservative_treatment",
        re.compile(
            r"\b(?:conservative\s+(?:treatment|therapy|care|management)|physical\s+therapy)\b",
            re.IGNORECASE,
        ),
    ),
    ("symptom_duration", re.compile(r"\b(?:symptom\s+duration|symptoms?)\b", re.IGNORECASE)),
    ("age", re.compile(r"\b(?:age|aged|years\s+of\s+age|years\s+old)\b", re.IGNORECASE)),
]


@dataclass(frozen=True)
class _ParsedQuantity:
    operator: str
    value: float
    raw_value: str
    unit: str
    raw_text: str
    is_age: bool
    metric_concept: Optional[str]
    context_tokens: frozenset[str]


def _replace_number_words(text: str) -> str:
    """Convert English number words ('six weeks') into digits ('6 weeks') for comparison."""
    pattern = re.compile(
        r"\b(" + "|".join(_NUMBER_WORDS.keys()) + r")\b",
        flags=re.IGNORECASE,
    )
    return pattern.sub(lambda m: _NUMBER_WORDS[m.group(1).lower()], text)


def _normalize_operator(op: Optional[str]) -> str:
    if not op:
        return "exact"
    low = re.sub(r"\s+", " ", op.strip().lower())
    if low in (">=", "at least", "minimum of"):
        return ">="
    if low in (">", "more than", "greater than"):
        return ">"
    if low in ("<=", "up to", "maximum of"):
        return "<="
    if low in ("<", "less than", "fewer than"):
        return "<"
    if low == "=":
        return "="
    return low


def _canonical_unit(unit: str) -> str:
    u = unit.strip().lower()
    if u.endswith("s") and u not in ("vas", "points"):
        u = u[:-1]
    if u == "point":
        u = "points"
    return u


def _operators_conflict(op1: str, op2: str) -> bool:
    lower_bounds = {">=", ">"}
    upper_bounds = {"<=", "<"}
    return (op1 in lower_bounds and op2 in upper_bounds) or (
        op1 in upper_bounds and op2 in lower_bounds
    )


def _tokenize_content(text: str) -> frozenset[str]:
    tokens = re.findall(r"[a-zA-Z0-9]+", text.lower())
    cleaned: set[str] = set()
    for tok in tokens:
        if tok in _STOPWORDS or tok.isdigit() or len(tok) <= 1:
            continue
        # Light suffix normalization for condition/exception matching.
        if tok.endswith("ing") and len(tok) > 5:
            tok = tok[:-3]
        elif tok.endswith("ed") and len(tok) > 4:
            tok = tok[:-2]
        elif tok.endswith("s") and len(tok) > 4 and not tok.endswith("ss"):
            tok = tok[:-1]
        cleaned.add(tok)
    return frozenset(cleaned)


def _extract_local_clause(text: str, start: int, end: int) -> str:
    """Return the local clause surrounding a matched quantity."""
    left_bound = max(
        text.rfind(".", 0, start),
        text.rfind(";", 0, start),
        text.rfind(",", 0, start),
        text.rfind("\n", 0, start),
    )
    clause_start = max(left_bound + 1, start - 70)
    right_candidates = [
        pos
        for pos in (
            text.find(".", end),
            text.find(";", end),
            text.find(",", end),
            text.find("\n", end),
        )
        if pos != -1
    ]
    clause_end = min(min(right_candidates) if right_candidates else len(text), end + 50)
    return text[clause_start:clause_end].strip()


def _identify_metric_concept(local_clause: str, is_age: bool = False) -> Optional[str]:
    if is_age:
        return "age"
    for concept, pattern in _METRIC_CONCEPT_PATTERNS:
        if pattern.search(local_clause):
            return concept
    return None


def _metrics_relation(c: _ParsedQuantity, e: _ParsedQuantity) -> str:
    """Determine how two extracted quantities relate clinically: 'match', 'mismatch', or 'uncertain'."""
    if c.metric_concept and e.metric_concept:
        if c.metric_concept == e.metric_concept:
            return "match"
        return "mismatch"

    if c.metric_concept or e.metric_concept:
        # One has an identified clinical concept and the other does not:
        # allow match only if they share substantive context tokens.
        if c.context_tokens & e.context_tokens:
            return "match"
        return "uncertain"

    if c.context_tokens and e.context_tokens:
        if c.context_tokens & e.context_tokens:
            return "match"
        return "uncertain"

    return "uncertain"


def _extract_durations(text: str) -> list[_ParsedQuantity]:
    normalized = _replace_number_words(text)
    items: list[_ParsedQuantity] = []
    for match in _DURATION_PATTERN.finditer(normalized):
        unit = _canonical_unit(match.group("unit"))
        after = (match.group("after") or "").strip().lower()
        prefix = normalized[max(0, match.start() - 25) : match.start()]
        is_age = bool(after) or (unit == "year" and bool(_AGE_PREFIX_PATTERN.search(prefix)))
        local_clause = _extract_local_clause(normalized, match.start(), match.end())
        concept = _identify_metric_concept(local_clause, is_age=is_age)
        items.append(
            _ParsedQuantity(
                operator=_normalize_operator(match.group("op")),
                value=float(match.group("val")),
                raw_value=match.group("val"),
                unit=unit,
                raw_text=match.group(0).strip(),
                is_age=is_age,
                metric_concept=concept,
                context_tokens=_tokenize_content(local_clause),
            )
        )
    return items


def _extract_thresholds(text: str) -> list[_ParsedQuantity]:
    normalized = _replace_number_words(text)
    items: list[_ParsedQuantity] = []
    for match in _THRESHOLD_PATTERN.finditer(normalized):
        raw_val = match.group("val")
        unit = _canonical_unit(match.group("unit") or "")
        if unit in ("day", "week", "month", "year"):
            # Handled specifically by duration/age extractor.
            continue
        if "/" in raw_val:
            num, den = raw_val.split("/", 1)
            val = float(num) / float(den) if float(den) != 0 else float(num)
        else:
            val = float(raw_val)
        local_clause = _extract_local_clause(normalized, match.start(), match.end())
        concept = _identify_metric_concept(local_clause, is_age=False)
        items.append(
            _ParsedQuantity(
                operator=_normalize_operator(match.group("op")),
                value=val,
                raw_value=raw_val,
                unit=unit,
                raw_text=match.group(0).strip(),
                is_age=False,
                metric_concept=concept,
                context_tokens=_tokenize_content(local_clause),
            )
        )
    return items


def _polarity(text: str, neg_re: re.Pattern[str], pos_re: re.Pattern[str]) -> Optional[str]:
    neg_matches = list(neg_re.finditer(text))
    masked = neg_re.sub(" ", text)
    pos_matches = list(pos_re.finditer(masked))
    if neg_matches and not pos_matches:
        return "negative"
    if pos_matches and not neg_matches:
        return "positive"
    return None


def _clause_preserved_in_text(clause_text: str, target_text: str) -> bool:
    """Return True if the substantive clinical tokens of `clause_text` are preserved in `target_text`."""
    clause_tokens = _tokenize_content(clause_text)
    if not clause_tokens:
        return True
    target_tokens = _tokenize_content(target_text)
    overlap = clause_tokens & target_tokens
    if len(clause_tokens) == 1:
        return len(overlap) == 1
    if len(clause_tokens) == 2:
        return len(overlap) == 2
    # Require majority of substantive tokens to be preserved.
    return (len(overlap) / len(clause_tokens)) >= 0.6


class ContradictionChecker:
    """Identifies metric-aware numerical, duration, negation, strength, and conditional discrepancies."""

    def check(
        self,
        statement_id: str,
        statement_text: str,
        evidence_matches: list[EvidenceMatchResult],
        requirement_level: RequirementStrength = RequirementStrength.NOT_SPECIFIED,
        llm_discrepancies: Optional[list[ContradictionResult]] = None,
    ) -> list[ContradictionResult]:
        """Run deterministic discrepancy checks and merge with LLM-detected discrepancies."""
        findings: list[ContradictionResult] = []
        verified_quotes = [m.original_quote for m in evidence_matches if m.verified_in_source]

        if verified_quotes:
            combined_evidence = " ".join(verified_quotes)
            findings.extend(
                self._check_durations_and_ages(statement_id, statement_text, combined_evidence)
            )
            findings.extend(
                self._check_thresholds(statement_id, statement_text, combined_evidence)
            )
            findings.extend(
                self._check_negation_and_coverage(statement_id, statement_text, combined_evidence)
            )
            findings.extend(
                self._check_requirement_strength(
                    statement_id, statement_text, combined_evidence, requirement_level
                )
            )
            findings.extend(
                self._check_omitted_conditions_and_exceptions(
                    statement_id, statement_text, combined_evidence
                )
            )

        if llm_discrepancies:
            findings.extend(llm_discrepancies)

        return self._deduplicate(findings)

    def _check_durations_and_ages(
        self,
        statement_id: str,
        statement_text: str,
        evidence_text: str,
    ) -> list[ContradictionResult]:
        results: list[ContradictionResult] = []
        claim_items = _extract_durations(statement_text)
        ev_items = _extract_durations(evidence_text)

        for c in claim_items:
            same_dim = [e for e in ev_items if e.unit == c.unit and e.is_age == c.is_age]
            if not same_dim:
                continue

            metric_matched = [e for e in same_dim if _metrics_relation(c, e) == "match"]
            if metric_matched:
                exact_compatible = any(
                    abs(e.value - c.value) < 1e-9 and not _operators_conflict(c.operator, e.operator)
                    for e in metric_matched
                )
                if exact_compatible:
                    continue
                ev_ref = metric_matched[0]
                disc_type = (
                    DiscrepancyType.AGE_LIMIT_MISMATCH
                    if c.is_age
                    else DiscrepancyType.DURATION_MISMATCH
                )
                results.append(
                    ContradictionResult(
                        statement_id=statement_id,
                        discrepancy_type=disc_type,
                        extracted_value=c.raw_text,
                        evidence_value=ev_ref.raw_text,
                        explanation=(
                            f"{'Age limit' if c.is_age else 'Duration'} mismatch: extracted "
                            f"'{c.raw_text}' conflicts with evidence '{ev_ref.raw_text}'."
                        ),
                        severity=AmbiguitySeverity.HIGH,
                        is_genuine_contradiction=True,
                    )
                )
                continue

            # If values are equal/compatible and no conflicting known concept exists, avoid false positives
            # on generic duration statements; if concepts mismatch or are uncertain, flag for review.
            if any(_metrics_relation(c, e) == "mismatch" for e in same_dim):
                ev_ref = same_dim[0]
                results.append(
                    ContradictionResult(
                        statement_id=statement_id,
                        discrepancy_type=DiscrepancyType.OTHER,
                        extracted_value=f"{c.metric_concept or 'unknown'}: {c.raw_text}",
                        evidence_value=f"{ev_ref.metric_concept or 'unknown'}: {ev_ref.raw_text}",
                        explanation=(
                            f"Duration metric could not be matched between extracted concept "
                            f"'{c.metric_concept}' and evidence concept '{ev_ref.metric_concept}'; "
                            f"flagged for manual review rather than declaring a contradiction."
                        ),
                        severity=AmbiguitySeverity.MEDIUM,
                        is_genuine_contradiction=False,
                    )
                )
                continue

            # Uncertain concept (neither clearly matched nor clearly mismatched):
            # compare only if values clearly differ within the same age/duration dimension, else flag uncertainty.
            exact_compatible = any(
                abs(e.value - c.value) < 1e-9 and not _operators_conflict(c.operator, e.operator)
                for e in same_dim
            )
            if not exact_compatible:
                ev_ref = same_dim[0]
                disc_type = (
                    DiscrepancyType.AGE_LIMIT_MISMATCH
                    if c.is_age
                    else DiscrepancyType.DURATION_MISMATCH
                )
                results.append(
                    ContradictionResult(
                        statement_id=statement_id,
                        discrepancy_type=disc_type,
                        extracted_value=c.raw_text,
                        evidence_value=ev_ref.raw_text,
                        explanation=(
                            f"{'Age limit' if c.is_age else 'Duration'} mismatch: extracted "
                            f"'{c.raw_text}' conflicts with evidence '{ev_ref.raw_text}'."
                        ),
                        severity=AmbiguitySeverity.HIGH,
                        is_genuine_contradiction=True,
                    )
                )
        return results

    def _check_thresholds(
        self,
        statement_id: str,
        statement_text: str,
        evidence_text: str,
    ) -> list[ContradictionResult]:
        results: list[ContradictionResult] = []
        claim_items = _extract_thresholds(statement_text)
        ev_items = _extract_thresholds(evidence_text)

        for c in claim_items:
            # Never compare thresholds with conflicting explicit units (e.g., kg/m2 vs %).
            unit_compatible = [
                e for e in ev_items if e.unit == c.unit or not c.unit or not e.unit
            ]
            if not unit_compatible:
                if ev_items:
                    results.append(
                        ContradictionResult(
                            statement_id=statement_id,
                            discrepancy_type=DiscrepancyType.OTHER,
                            extracted_value=c.raw_text,
                            evidence_value=ev_items[0].raw_text,
                            explanation=(
                                f"Threshold unit/metric for '{c.raw_text}' could not be matched to "
                                f"evidence '{ev_items[0].raw_text}'; flagged for manual review."
                            ),
                            severity=AmbiguitySeverity.MEDIUM,
                            is_genuine_contradiction=False,
                        )
                    )
                continue

            # Filter strictly by clinical metric / concept similarity first.
            metric_matched = [
                e
                for e in unit_compatible
                if _metrics_relation(c, e) == "match"
                and (e.unit == c.unit or not c.unit or not e.unit)
            ]
            if metric_matched:
                compatible = any(
                    abs(e.value - c.value) < 1e-9 and not _operators_conflict(c.operator, e.operator)
                    for e in metric_matched
                )
                if compatible:
                    continue

                ev_ref = metric_matched[0]
                disc_type = (
                    DiscrepancyType.THRESHOLD_MISMATCH
                    if c.unit or c.operator != "exact"
                    else DiscrepancyType.NUMERICAL_MISMATCH
                )
                metric_label = c.metric_concept or "threshold"
                results.append(
                    ContradictionResult(
                        statement_id=statement_id,
                        discrepancy_type=disc_type,
                        extracted_value=f"{metric_label}: {c.raw_text}",
                        evidence_value=f"{ev_ref.metric_concept or metric_label}: {ev_ref.raw_text}",
                        explanation=(
                            f"Quantitative threshold mismatch for {metric_label}: extracted "
                            f"'{c.raw_text}' differs from evidence '{ev_ref.raw_text}'."
                        ),
                        severity=AmbiguitySeverity.HIGH,
                        is_genuine_contradiction=True,
                    )
                )
                continue

            # Unrelated clinical metrics or unconfident metric match:
            # NEVER report as a numerical contradiction; flag uncertainty for manual review.
            ev_ref = unit_compatible[0]
            results.append(
                ContradictionResult(
                    statement_id=statement_id,
                    discrepancy_type=DiscrepancyType.OTHER,
                    extracted_value=f"{c.metric_concept or 'unmatched_metric'}: {c.raw_text}",
                    evidence_value=f"{ev_ref.metric_concept or 'unmatched_metric'}: {ev_ref.raw_text}",
                    explanation=(
                        f"Clinical metric for threshold '{c.raw_text}' ({c.metric_concept or 'unidentified'}) "
                        f"could not be confidently matched to evidence '{ev_ref.raw_text}' "
                        f"({ev_ref.metric_concept or 'unidentified'}); flagged for manual review "
                        f"without declaring a numerical contradiction."
                    ),
                    severity=AmbiguitySeverity.MEDIUM,
                    is_genuine_contradiction=False,
                )
            )
        return results

    def _check_negation_and_coverage(
        self,
        statement_id: str,
        statement_text: str,
        evidence_text: str,
    ) -> list[ContradictionResult]:
        results: list[ContradictionResult] = []

        claim_cov = _polarity(statement_text, _NEGATIVE_COVERAGE_RE, _POSITIVE_COVERAGE_RE)
        ev_cov = _polarity(evidence_text, _NEGATIVE_COVERAGE_RE, _POSITIVE_COVERAGE_RE)
        if claim_cov and ev_cov and claim_cov != ev_cov:
            results.append(
                ContradictionResult(
                    statement_id=statement_id,
                    discrepancy_type=DiscrepancyType.CONFLICTING_COVERAGE,
                    extracted_value=claim_cov,
                    evidence_value=ev_cov,
                    explanation=(
                        f"Coverage polarity conflict: extracted statement conveys {claim_cov} "
                        f"coverage, whereas evidence conveys {ev_cov} coverage."
                    ),
                    severity=AmbiguitySeverity.HIGH,
                    is_genuine_contradiction=True,
                )
            )

        claim_auth = _polarity(statement_text, _NEGATIVE_AUTH_RE, _POSITIVE_AUTH_RE)
        ev_auth = _polarity(evidence_text, _NEGATIVE_AUTH_RE, _POSITIVE_AUTH_RE)
        if claim_auth and ev_auth and claim_auth != ev_auth:
            results.append(
                ContradictionResult(
                    statement_id=statement_id,
                    discrepancy_type=DiscrepancyType.NEGATION_MISMATCH,
                    extracted_value=claim_auth,
                    evidence_value=ev_auth,
                    explanation=(
                        f"Authorization negation mismatch: extracted statement conveys {claim_auth} "
                        f"requirement, whereas evidence conveys {ev_auth} requirement."
                    ),
                    severity=AmbiguitySeverity.HIGH,
                    is_genuine_contradiction=True,
                )
            )

        return results

    def _check_requirement_strength(
        self,
        statement_id: str,
        statement_text: str,
        evidence_text: str,
        requirement_level: RequirementStrength,
    ) -> list[ContradictionResult]:
        results: list[ContradictionResult] = []
        masked_claim = _NEGATIVE_AUTH_RE.sub(" ", statement_text)
        masked_ev = _NEGATIVE_AUTH_RE.sub(" ", evidence_text)

        # 1. Coverage certainty/strength: "is covered" vs "may be covered" / "may be considered".
        claim_def_cov = bool(_DEFINITIVE_COVERAGE_RE.search(masked_claim)) and not bool(
            _CONDITIONAL_COVERAGE_RE.search(masked_claim)
        ) and not bool(_PERMISSIVE_COVERAGE_RE.search(masked_claim))
        ev_perm_cov = bool(_PERMISSIVE_COVERAGE_RE.search(masked_ev)) and not bool(
            _DEFINITIVE_COVERAGE_RE.search(masked_ev)
        )
        if claim_def_cov and ev_perm_cov:
            results.append(
                ContradictionResult(
                    statement_id=statement_id,
                    discrepancy_type=DiscrepancyType.REQUIREMENT_STRENGTH_MISMATCH,
                    extracted_value="definitive_coverage",
                    evidence_value="permissive_coverage",
                    explanation=(
                        "Extracted statement asserts definitive coverage ('is covered'), whereas "
                        "the evidence uses permissive/discretionary language ('may be covered' / "
                        "'may be considered')."
                    ),
                    severity=AmbiguitySeverity.MEDIUM,
                    is_genuine_contradiction=False,
                )
            )

        # 2. Deontic strength: mandatory ("must"/"required") vs permissive/recommended ("may"/"should"/"recommended").
        claim_mandatory = (
            bool(_MANDATORY_RE.search(masked_claim))
            or requirement_level == RequirementStrength.MANDATORY
        )
        claim_permissive = bool(_PERMISSIVE_OR_RECOMMENDED_RE.search(masked_claim)) or (
            requirement_level == RequirementStrength.RECOMMENDED
        )

        ev_mandatory = bool(_MANDATORY_RE.search(masked_ev))
        ev_permissive = bool(_PERMISSIVE_OR_RECOMMENDED_RE.search(masked_ev))

        if claim_mandatory and not claim_permissive and ev_permissive and not ev_mandatory:
            results.append(
                ContradictionResult(
                    statement_id=statement_id,
                    discrepancy_type=DiscrepancyType.REQUIREMENT_STRENGTH_MISMATCH,
                    extracted_value="mandatory",
                    evidence_value="permissive_or_recommended",
                    explanation=(
                        "Extracted statement presents a mandatory requirement, whereas the "
                        "evidence uses permissive or recommended language."
                    ),
                    severity=AmbiguitySeverity.MEDIUM,
                    is_genuine_contradiction=False,
                )
            )
        elif claim_permissive and not claim_mandatory and ev_mandatory and not ev_permissive:
            results.append(
                ContradictionResult(
                    statement_id=statement_id,
                    discrepancy_type=DiscrepancyType.REQUIREMENT_STRENGTH_MISMATCH,
                    extracted_value="permissive_or_recommended",
                    evidence_value="mandatory",
                    explanation=(
                        "Extracted statement weakens a mandatory policy requirement into "
                        "permissive or recommended language."
                    ),
                    severity=AmbiguitySeverity.MEDIUM,
                    is_genuine_contradiction=False,
                )
            )
        return results

    def _check_omitted_conditions_and_exceptions(
        self,
        statement_id: str,
        statement_text: str,
        evidence_text: str,
    ) -> list[ContradictionResult]:
        results: list[ContradictionResult] = []

        # 1. Verify exception clauses in evidence are actually preserved in claim (not just any qualifier).
        for match in _EXCEPTION_CLAUSE_RE.finditer(evidence_text):
            ev_clause = match.group("clause").strip()
            if not _clause_preserved_in_text(ev_clause, statement_text):
                claim_exc = _EXCEPTION_CLAUSE_RE.search(statement_text)
                claim_cond = _CONDITIONAL_CLAUSE_RE.search(statement_text)
                claim_val = (
                    claim_exc.group(0).strip()
                    if claim_exc
                    else (claim_cond.group(0).strip() if claim_cond else "unconditional")
                )
                results.append(
                    ContradictionResult(
                        statement_id=statement_id,
                        discrepancy_type=DiscrepancyType.OMITTED_EXCEPTION,
                        extracted_value=claim_val,
                        evidence_value=match.group(0).strip(),
                        explanation=(
                            f"Evidence exception ('{match.group(0).strip()}') is omitted or "
                            f"replaced by an unrelated qualifier in the extracted statement."
                        ),
                        severity=AmbiguitySeverity.MEDIUM,
                        is_genuine_contradiction=False,
                    )
                )
                break

        # 2. Verify conditional coverage/requirement clauses in evidence are preserved in claim.
        ev_is_conditionally_covered = bool(_CONDITIONAL_COVERAGE_RE.search(evidence_text))
        claim_has_conditional = bool(_CONDITIONAL_COVERAGE_RE.search(statement_text)) or bool(
            _CONDITIONAL_CLAUSE_RE.search(statement_text)
        )
        if ev_is_conditionally_covered and not claim_has_conditional:
            results.append(
                ContradictionResult(
                    statement_id=statement_id,
                    discrepancy_type=DiscrepancyType.CONDITIONAL_MISINTERPRETATION,
                    extracted_value="unconditional",
                    evidence_value="conditionally covered",
                    explanation=(
                        "Evidence specifies conditional coverage ('conditionally covered'), "
                        "whereas the extracted statement omits conditional framing."
                    ),
                    severity=AmbiguitySeverity.MEDIUM,
                    is_genuine_contradiction=False,
                )
            )

        for match in _CONDITIONAL_CLAUSE_RE.finditer(evidence_text):
            ev_clause = match.group("clause").strip()
            full_cond = match.group(0).strip()
            # Only require preservation for explicit conditional markers or substantive clauses.
            if not _clause_preserved_in_text(ev_clause, statement_text):
                claim_cond = _CONDITIONAL_CLAUSE_RE.search(statement_text)
                claim_val = claim_cond.group(0).strip() if claim_cond else "unconditional"
                disc_type = (
                    DiscrepancyType.MISSING_CONDITION
                    if claim_val == "unconditional"
                    else DiscrepancyType.CONDITIONAL_MISINTERPRETATION
                )
                results.append(
                    ContradictionResult(
                        statement_id=statement_id,
                        discrepancy_type=disc_type,
                        extracted_value=claim_val,
                        evidence_value=full_cond,
                        explanation=(
                            f"Evidence condition ('{full_cond}') is not preserved in the extracted "
                            f"statement (found '{claim_val}')."
                        ),
                        severity=AmbiguitySeverity.MEDIUM,
                        is_genuine_contradiction=False,
                    )
                )
                break

        # 3. Check if claim introduces a restrictive conditional/exception absent from evidence.
        if not _STRICT_CONDITIONAL_MARKERS_RE.search(evidence_text) and not _CONDITIONAL_CLAUSE_RE.search(
            evidence_text
        ):
            claim_cond = _CONDITIONAL_CLAUSE_RE.search(statement_text)
            if claim_cond and not _clause_preserved_in_text(claim_cond.group("clause"), evidence_text):
                results.append(
                    ContradictionResult(
                        statement_id=statement_id,
                        discrepancy_type=DiscrepancyType.CONDITIONAL_MISINTERPRETATION,
                        extracted_value=claim_cond.group(0).strip(),
                        evidence_value="not_specified",
                        explanation=(
                            f"Extracted statement includes qualifier ('{claim_cond.group(0).strip()}') "
                            f"that is not supported by the cited evidence."
                        ),
                        severity=AmbiguitySeverity.MEDIUM,
                        is_genuine_contradiction=False,
                    )
                )

        return results

    @staticmethod
    def _deduplicate(items: list[ContradictionResult]) -> list[ContradictionResult]:
        seen: set[tuple[DiscrepancyType, str, str]] = set()
        deduped: list[ContradictionResult] = []
        for item in items:
            key = (
                item.discrepancy_type,
                item.extracted_value.lower(),
                item.evidence_value.lower(),
            )
            if key not in seen:
                seen.add(key)
                deduped.append(item)
        return deduped
