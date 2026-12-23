"""Unit tests for Module 2 EvidenceMatcher and EvidenceMatchResult invariants."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

from pydantic import ValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from schemas.policy_schema import Evidence, PolicyDocumentInput, PolicySectionChunk
from verification.evidence_matcher import EvidenceMatcher
from verification.verification_schema import EvidenceMatchResult


class TestEvidenceMatcher(unittest.TestCase):
    def setUp(self) -> None:
        self.matcher = EvidenceMatcher()

    def test_exact_evidence_quotation_match_preserves_positions_and_metadata(self) -> None:
        quote = "MRI may be covered after six weeks of conservative treatment when clinically indicated."
        doc = f"[Page 2 | Section: Coverage Criteria]\n{quote}\nAdditional policy notes."
        ev = Evidence(
            evidence_id="EV-001",
            text=quote,
            page_number=2,
            section="Coverage Criteria",
            source_document_name="payer_a.pdf",
        )

        result = self.matcher.match(ev, doc)

        self.assertEqual(result.match_type, "exact")
        self.assertTrue(result.verified_in_source)
        self.assertIsNotNone(result.char_start)
        self.assertIsNotNone(result.char_end)
        self.assertEqual(doc[result.char_start : result.char_end], quote)
        self.assertEqual(result.page_number, 2)
        self.assertEqual(result.section, "Coverage Criteria")
        self.assertEqual(result.source_document_name, "payer_a.pdf")
        self.assertFalse(result.is_duplicate)

    def test_exact_match_infers_page_and_section_from_header_when_missing(self) -> None:
        quote = "Prior authorization is waived for emergency evaluations."
        doc = PolicyDocumentInput(
            sections=[
                PolicySectionChunk(
                    section_heading="Prior Authorization Exceptions",
                    page_number=5,
                    text=quote,
                )
            ]
        )
        ev = Evidence(text=quote)

        result = self.matcher.match(ev, doc)

        self.assertEqual(result.match_type, "exact")
        self.assertEqual(result.page_number, 5)
        self.assertEqual(result.section, "Prior Authorization Exceptions")

    def test_normalized_whitespace_match_never_sets_exact_positions(self) -> None:
        doc = (
            "[Page 3 | Section: Clinical Criteria]\n"
            "Symptoms must   persist\nfor >= 6   weeks without improvement."
        )
        quote = "Symptoms must persist for >= 6 weeks without improvement."
        ev = Evidence(text=quote, page_number=3, section="Clinical Criteria")

        result = self.matcher.match(ev, doc)

        self.assertEqual(result.match_type, "normalized_whitespace")
        self.assertTrue(result.verified_in_source)
        self.assertIsNone(result.char_start)
        self.assertIsNone(result.char_end)
        self.assertEqual(result.original_quote, quote)
        self.assertEqual(result.page_number, 3)
        self.assertEqual(result.section, "Clinical Criteria")

    def test_unmatched_evidence_quotation_is_never_verified(self) -> None:
        doc = "[Page 1 | Section: Coverage]\nOutpatient MRI requires conservative therapy."
        ev = Evidence(
            text="Outpatient MRI is unconditionally covered without prior therapy.",
            page_number=1,
            section="Coverage",
        )

        result = self.matcher.match(ev, doc)

        self.assertEqual(result.match_type, "unmatched")
        self.assertFalse(result.verified_in_source)
        self.assertIsNone(result.char_start)
        self.assertIsNone(result.char_end)

    def test_duplicate_quotations_detected_in_document_and_batch(self) -> None:
        repeated = "Prior authorization is required."
        doc = (
            f"[Page 1 | Section: Summary]\n{repeated}\n"
            f"[Page 3 | Section: Auth]\n{repeated}"
        )
        ev1 = Evidence(evidence_id="EV-1", text=repeated, page_number=1, section="Summary")
        ev2 = Evidence(evidence_id="EV-2", text=repeated, page_number=3, section="Auth")

        results = self.matcher.match_evidence_list([ev1, ev2], doc)

        self.assertEqual(len(results), 2)
        self.assertTrue(results[0].is_duplicate)
        self.assertEqual(results[0].duplicate_count, 2)
        self.assertEqual(len(results[0].occurrence_positions), 2)

    def test_match_result_positional_invariants_enforced(self) -> None:
        with self.assertRaises(ValidationError):
            EvidenceMatchResult(
                original_quote="Test quote",
                match_type="normalized_whitespace",
                verified_in_source=True,
                char_start=0,
                char_end=10,
            )

        with self.assertRaises(ValidationError):
            EvidenceMatchResult(
                original_quote="Test quote",
                match_type="unmatched",
                verified_in_source=True,
            )


if __name__ == "__main__":
    unittest.main()
