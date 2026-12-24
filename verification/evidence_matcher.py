"""Evidence quotation matcher for PolicyGraph Sentinel Module 2."""

from __future__ import annotations

import re
from collections import Counter
from typing import Optional

from schemas.policy_schema import NOT_SPECIFIED, Evidence, PolicyDocumentInput
from verification.verification_schema import EvidenceMatchResult

_HEADER_PATTERN = re.compile(
    r"\[(?:Page\s+(?P<page>\d+)|Pages\s+[^|\]]+|Page\s+not_specified)\s*\|\s*Section:\s*(?P<section>[^\]]+)\]"
)


def _normalize_whitespace(text: str) -> str:
    """Collapse consecutive whitespace characters to single spaces."""
    return re.sub(r"\s+", " ", text).strip()


def _find_all_exact(haystack: str, needle: str) -> list[int]:
    """Return all 0-based exact start offsets of `needle` inside `haystack`."""
    if not needle:
        return []
    positions: list[int] = []
    start = 0
    while True:
        idx = haystack.find(needle, start)
        if idx == -1:
            break
        positions.append(idx)
        start = idx + 1
    return positions


def _count_normalized_occurrences(normalized_haystack: str, normalized_needle: str) -> int:
    """Count non-overlapping occurrences in normalized-whitespace text."""
    if not normalized_needle:
        return 0
    count = 0
    start = 0
    step = max(len(normalized_needle), 1)
    while True:
        idx = normalized_haystack.find(normalized_needle, start)
        if idx == -1:
            break
        count += 1
        start = idx + step
    return count


def _infer_header_context(
    formatted_source: str,
    char_start: Optional[int],
) -> tuple[Optional[int], Optional[str]]:
    """Find the closest preceding `[Page N | Section: ...]` header before `char_start`."""
    if char_start is None:
        return None, None
    prefix = formatted_source[:char_start]
    matches = list(_HEADER_PATTERN.finditer(prefix))
    if not matches:
        return None, None
    last = matches[-1]
    page_raw = last.group("page")
    page_num = int(page_raw) if page_raw is not None else None
    section = last.group("section").strip() or None
    return page_num, section


class EvidenceMatcher:
    """Locates extracted evidence quotations in original policy text with strict positional guarantees."""

    @staticmethod
    def normalize_document(original_document: PolicyDocumentInput | str) -> PolicyDocumentInput:
        """Accept either a `PolicyDocumentInput` or raw text string."""
        if isinstance(original_document, str):
            return PolicyDocumentInput(raw_text=original_document)
        return original_document

    def match(
        self,
        evidence: Evidence | str,
        original_document: PolicyDocumentInput | str,
        cross_statement_counts: Optional[Counter[str]] = None,
    ) -> EvidenceMatchResult:
        """Match a single evidence quotation against the original policy document."""
        doc_input = self.normalize_document(original_document)
        formatted_source = doc_input.to_formatted_text()
        raw_source = doc_input.raw_text or formatted_source
        normalized_source = _normalize_whitespace(formatted_source)

        if isinstance(evidence, str):
            quote = evidence.strip()
            evidence_id = None
            page_number = None
            section = NOT_SPECIFIED
            source_doc = doc_input.metadata.source_document_name or NOT_SPECIFIED
        else:
            quote = evidence.text
            evidence_id = evidence.evidence_id
            page_number = evidence.page_number
            section = evidence.section
            source_doc = (
                evidence.source_document_name
                if evidence.source_document_name != NOT_SPECIFIED
                else (doc_input.metadata.source_document_name or NOT_SPECIFIED)
            )

        norm_quote = _normalize_whitespace(quote)
        exact_positions = _find_all_exact(formatted_source, quote)

        if exact_positions:
            char_start = exact_positions[0]
            char_end = char_start + len(quote)
            inferred_page, inferred_section = _infer_header_context(formatted_source, char_start)
            if page_number is None and inferred_page is not None:
                page_number = inferred_page
            if section == NOT_SPECIFIED and inferred_section is not None:
                section = inferred_section

            doc_occ_count = len(exact_positions)
            cross_count = cross_statement_counts.get(norm_quote, 1) if cross_statement_counts else 1
            total_dup = max(doc_occ_count, cross_count)
            return EvidenceMatchResult(
                evidence_id=evidence_id,
                original_quote=quote,
                match_type="exact",
                verified_in_source=True,
                char_start=char_start,
                char_end=char_end,
                page_number=page_number,
                section=section,
                source_document_name=source_doc,
                is_duplicate=total_dup > 1,
                duplicate_count=total_dup,
                occurrence_positions=exact_positions,
            )

        # Exact match in separate raw_text when formatted_source came from sections:
        # exact content match, but char offsets in formatted_source are unknown -> keep None.
        if raw_source != formatted_source:
            raw_positions = _find_all_exact(raw_source, quote)
            if raw_positions:
                doc_occ_count = len(raw_positions)
                cross_count = (
                    cross_statement_counts.get(norm_quote, 1) if cross_statement_counts else 1
                )
                total_dup = max(doc_occ_count, cross_count)
                return EvidenceMatchResult(
                    evidence_id=evidence_id,
                    original_quote=quote,
                    match_type="exact",
                    verified_in_source=True,
                    char_start=None,
                    char_end=None,
                    page_number=page_number,
                    section=section,
                    source_document_name=source_doc,
                    is_duplicate=total_dup > 1,
                    duplicate_count=total_dup,
                    occurrence_positions=[],
                )

        # Normalized-whitespace fallback: never assign char_start/char_end.
        if norm_quote and norm_quote in normalized_source:
            norm_occ = _count_normalized_occurrences(normalized_source, norm_quote)
            cross_count = cross_statement_counts.get(norm_quote, 1) if cross_statement_counts else 1
            total_dup = max(norm_occ, cross_count)
            return EvidenceMatchResult(
                evidence_id=evidence_id,
                original_quote=quote,
                match_type="normalized_whitespace",
                verified_in_source=True,
                char_start=None,
                char_end=None,
                page_number=page_number,
                section=section,
                source_document_name=source_doc,
                is_duplicate=total_dup > 1,
                duplicate_count=total_dup,
                occurrence_positions=[],
            )

        # Unmatched quotation: must never be marked verified.
        return EvidenceMatchResult(
            evidence_id=evidence_id,
            original_quote=quote,
            match_type="unmatched",
            verified_in_source=False,
            char_start=None,
            char_end=None,
            page_number=page_number,
            section=section,
            source_document_name=source_doc,
            is_duplicate=False,
            duplicate_count=1,
            occurrence_positions=[],
        )

    def match_evidence_list(
        self,
        evidence_items: list[Evidence | str],
        original_document: PolicyDocumentInput | str,
        cross_statement_counts: Optional[Counter[str]] = None,
    ) -> list[EvidenceMatchResult]:
        """Match a list of evidence items, tracking duplicate quotes."""
        counts = cross_statement_counts
        if counts is None:
            counts = Counter(
                _normalize_whitespace(item if isinstance(item, str) else item.text)
                for item in evidence_items
            )
        return [
            self.match(
                evidence=item,
                original_document=original_document,
                cross_statement_counts=counts,
            )
            for item in evidence_items
        ]
