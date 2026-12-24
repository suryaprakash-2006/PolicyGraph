"""Clinical concept matching consuming Module 3 normalized terminology."""

from __future__ import annotations

import re

from normalization.normalization_schema import CertaintyStatus, NormalizedStatement
from semantic_matching.matching_schema import ClinicalConceptMatchResult

_ANATOMICAL_SITES: tuple[str, ...] = (
    "lumbar",
    "cervical",
    "thoracic",
    "sacral",
    "brain",
    "cranial",
    "cardiac",
    "coronary",
    "knee",
    "hip",
    "shoulder",
    "ankle",
    "wrist",
    "elbow",
    "abdominal",
    "pelvic",
    "chest",
    "pulmonary",
    "hepatic",
    "renal",
)

# Concepts that look lexically similar or share a modality/disease family but are clinically distinct.
_INCOMPATIBLE_CONCEPT_PAIRS: tuple[tuple[str, str], ...] = (
    ("PGS:PROC:MRI", "PGS:PROC:MRA"),
    ("PGS:PROC:CT", "PGS:PROC:CTA"),
    ("PGS:PROC:MRI", "PGS:PROC:CT"),
    ("PGS:PROC:MRA", "PGS:PROC:CTA"),
    ("PGS:COND:HYPERTENSION", "PGS:COND:HYPOTENSION"),
    ("PGS:COND:T1DM", "PGS:COND:T2DM"),
    ("PGS:COND:LUMBAR_RADICULOPATHY", "PGS:COND:CERVICAL_RADICULOPATHY"),
    ("PGS:COND:CKD", "PGS:COND:AKI"),
    ("PGS:MEAS:SBP", "PGS:MEAS:DBP"),
    ("PGS:COND:MYOCARDIAL_INFARCTION", "PGS:COND:ACUTE_MYOCARDIAL_INFARCTION"),
)

_NON_CONCEPT_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "a",
        "an",
        "is",
        "are",
        "be",
        "must",
        "shall",
        "may",
        "should",
        "covered",
        "considered",
        "required",
        "recommended",
        "not",
        "never",
        "after",
        "following",
        "before",
        "prior",
        "when",
        "if",
        "unless",
        "except",
        "only",
        "for",
        "of",
        "with",
        "and",
        "or",
        "in",
        "on",
        "to",
        "at",
        "by",
        "member",
        "patient",
        "clinically",
        "indicated",
        "documented",
        "weeks",
        "week",
        "months",
        "month",
        "days",
        "day",
        "years",
        "year",
    }
)


def _extract_anatomical_sites(text: str) -> set[str]:
    tokens = set(re.findall(r"[a-zA-Z]+", text.lower()))
    return tokens & set(_ANATOMICAL_SITES)


def _substantive_tokens(text: str) -> set[str]:
    tokens = re.findall(r"[a-zA-Z]{3,}", text.lower())
    return {t for t in tokens if t not in _NON_CONCEPT_STOPWORDS}


class ClinicalConceptMatcher:
    """Compares Module 3 normalized medical concepts, codes, and uncertainty flags."""

    def match(
        self,
        stmt_a: NormalizedStatement,
        stmt_b: NormalizedStatement,
    ) -> ClinicalConceptMatchResult:
        """Compare normalized clinical concepts between two statements."""
        uncertain_terms: list[str] = []
        for stmt in (stmt_a, stmt_b):
            for m in stmt.term_mappings:
                if m.certainty_status == CertaintyStatus.UNCERTAIN or m.requires_manual_review:
                    if m.original_term not in uncertain_terms:
                        uncertain_terms.append(m.original_term)
        has_uncertain = (
            bool(uncertain_terms)
            or stmt_a.certainty_status == CertaintyStatus.UNCERTAIN
            or stmt_b.certainty_status == CertaintyStatus.UNCERTAIN
        )

        # Build resolved concept_id -> canonical_term + category maps (excluding uncertain terms).
        concepts_a: dict[str, tuple[str, str]] = {}
        concepts_b: dict[str, tuple[str, str]] = {}

        for m in stmt_a.term_mappings:
            if m.concept_id and m.certainty_status != CertaintyStatus.UNCERTAIN:
                concepts_a[m.concept_id] = (m.normalized_term, m.category)
        for cid in stmt_a.concept_ids:
            concepts_a.setdefault(cid, (cid, "clinical_concept"))

        for m in stmt_b.term_mappings:
            if m.concept_id and m.certainty_status != CertaintyStatus.UNCERTAIN:
                concepts_b[m.concept_id] = (m.normalized_term, m.category)
        for cid in stmt_b.concept_ids:
            concepts_b.setdefault(cid, (cid, "clinical_concept"))

        codes_a = {c.upper() for c in stmt_a.code_hints}
        codes_b = {c.upper() for c in stmt_b.code_hints}

        ids_a = set(concepts_a.keys()) | {f"CODE:{c}" for c in codes_a}
        ids_b = set(concepts_b.keys()) | {f"CODE:{c}" for c in codes_b}

        shared_ids = sorted(ids_a & ids_b)
        only_a = sorted(ids_a - ids_b)
        only_b = sorted(ids_b - ids_a)

        shared_canonical = [
            concepts_a[cid][0] if cid in concepts_a else cid
            for cid in shared_ids
        ]

        # Check incompatible concept pairs and disjoint same-category concepts.
        conflicting_pairs: list[str] = []
        raw_concepts_a = set(concepts_a.keys())
        raw_concepts_b = set(concepts_b.keys())

        for left, right in _INCOMPATIBLE_CONCEPT_PAIRS:
            if (left in raw_concepts_a and right in raw_concepts_b and left not in raw_concepts_b) or (
                right in raw_concepts_a and left in raw_concepts_b and right not in raw_concepts_b
            ):
                label_a = concepts_a.get(left, concepts_a.get(right, (left, "")))[0]
                label_b = concepts_b.get(right, concepts_b.get(left, (right, "")))[0]
                conflicting_pairs.append(f"{label_a} vs {label_b}")

        # Also catch disjoint concepts within the same clinical category (e.g., two different diagnoses).
        cats_a: dict[str, set[str]] = {}
        cats_b: dict[str, set[str]] = {}
        for cid, (_, cat) in concepts_a.items():
            cats_a.setdefault(cat, set()).add(cid)
        for cid, (_, cat) in concepts_b.items():
            cats_b.setdefault(cat, set()).add(cid)

        for cat in set(cats_a.keys()) & set(cats_b.keys()):
            if cat in ("clinical_concept", "not_specified"):
                continue
            if not (cats_a[cat] & cats_b[cat]):
                names_a = ", ".join(concepts_a[c][0] for c in sorted(cats_a[cat]))
                names_b = ", ".join(concepts_b[c][0] for c in sorted(cats_b[cat]))
                pair_str = f"{names_a} vs {names_b}"
                if pair_str not in conflicting_pairs:
                    conflicting_pairs.append(pair_str)

        # Check anatomical site conflicts (e.g., Lumbar MRI vs Cervical MRI).
        sites_a = _extract_anatomical_sites(stmt_a.normalized_statement)
        sites_b = _extract_anatomical_sites(stmt_b.normalized_statement)
        if sites_a and sites_b and not (sites_a & sites_b):
            conflicting_pairs.append(
                f"anatomical site {'/'.join(sorted(sites_a))} vs {'/'.join(sorted(sites_b))}"
            )

        has_conflicts = bool(conflicting_pairs)

        # Compute concept agreement score.
        if ids_a or ids_b:
            union_size = len(ids_a | ids_b)
            raw_score = len(shared_ids) / union_size if union_size > 0 else 0.0
        else:
            tok_a = _substantive_tokens(stmt_a.normalized_statement)
            tok_b = _substantive_tokens(stmt_b.normalized_statement)
            union_tok = tok_a | tok_b
            raw_score = (len(tok_a & tok_b) / len(union_tok)) * 0.8 if union_tok else 0.0

        if has_conflicts:
            agreement_score = 0.0 if not shared_ids else round(min(0.35, raw_score * 0.4), 4)
        elif has_uncertain:
            agreement_score = round(min(0.5, raw_score), 4)
        else:
            agreement_score = round(max(0.0, min(1.0, raw_score)), 4)

        original_terms_a = [m.original_term for m in stmt_a.term_mappings]
        original_terms_b = [m.original_term for m in stmt_b.term_mappings]

        if has_uncertain:
            explanation = (
                f"Uncertain/ambiguous terminology detected ({', '.join(uncertain_terms)}); "
                f"requires manual review before matching."
            )
        elif has_conflicts:
            explanation = (
                f"Clinically distinct or conflicting concepts detected: "
                f"{'; '.join(conflicting_pairs)}."
            )
        elif shared_ids:
            explanation = f"Shared clinical concepts: {', '.join(shared_canonical)}."
        else:
            explanation = "No shared canonical concept identifiers; evaluated via lexical tokens."

        return ClinicalConceptMatchResult(
            concept_agreement_score=agreement_score,
            shared_concept_ids=shared_ids,
            shared_canonical_terms=shared_canonical,
            policy_a_only_concepts=only_a,
            policy_b_only_concepts=only_b,
            has_conflicting_concepts=has_conflicts,
            conflicting_concept_pairs=conflicting_pairs,
            has_uncertain_terminology=has_uncertain,
            uncertain_terms=uncertain_terms,
            original_terms_a=original_terms_a,
            original_terms_b=original_terms_b,
            explanation=explanation,
        )
