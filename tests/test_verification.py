"""End-to-end tests for Module 2 ContradictionChecker, VerificationClassifier, and EvidenceVerifier."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from extraction.policy_extractor import ExtractorConfig, PolicyExtractor
from schemas.policy_schema import (
    CoverageInformation,
    CoverageStatus,
    Evidence,
    EvidencedCondition,
    ExtractedPolicy,
    PolicyDocumentInput,
    PolicyInputMetadata,
    PolicyMetadata,
    PolicySectionChunk,
    RequirementStrength,
    StatementOrigin,
)
try:
    from tests.test_policy_extractor import _build_sample_extraction_payload
except ImportError:  # When running `unittest discover -s tests` without tests/__init__.py
    from test_policy_extractor import _build_sample_extraction_payload
from verification import (
    ContradictionChecker,
    DiscrepancyType,
    EvidenceMatchResult,
    EvidenceVerifier,
    VerificationClassifier,
    VerificationReporter,
    VerificationStatus,
)
from verification.verification_schema import SemanticVerificationResult


class FakeSequentialGroqClient:
    """Mock Groq client returning responses in order (or cycling a fixed response)."""

    def __init__(self, responses: list[str], default_response: str | None = None) -> None:
        self._responses = list(responses)
        self._default = default_response
        self.calls: list[dict[str, object]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: object) -> SimpleNamespace:
        self.calls.append(kwargs)
        if self._responses:
            content = self._responses.pop(0)
        elif self._default is not None:
            content = self._default
        else:
            raise AssertionError("No mock Groq responses left.")
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )


class TestContradictionCheckerAndClassifier(unittest.TestCase):
    def setUp(self) -> None:
        self.checker = ContradictionChecker()
        self.classifier = VerificationClassifier()

    @staticmethod
    def _exact_match(quote: str) -> list[EvidenceMatchResult]:
        return [
            EvidenceMatchResult(
                evidence_id="EV-1",
                original_quote=quote,
                match_type="exact",
                verified_in_source=True,
                char_start=0,
                char_end=len(quote),
                page_number=1,
                section="Criteria",
            )
        ]

    def test_numerical_threshold_mismatch_detected(self) -> None:
        quote = "Baseline pain severity score must be >= 6 on a 10-point VAS."
        findings = self.checker.check(
            statement_id="THRESH-1",
            statement_text="Baseline pain severity score must be >= 8 on a 10-point VAS.",
            evidence_matches=self._exact_match(quote),
        )
        self.assertTrue(
            any(f.discrepancy_type == DiscrepancyType.THRESHOLD_MISMATCH for f in findings)
        )
        self.assertTrue(all(f.is_genuine_contradiction for f in findings))

    def test_treatment_duration_mismatch_and_number_word_equivalence(self) -> None:
        quote_3wk = "MRI may be considered after three weeks of conservative treatment."
        mismatch = self.checker.check(
            statement_id="DUR-1",
            statement_text="MRI is covered after at least six weeks of conservative treatment.",
            evidence_matches=self._exact_match(quote_3wk),
        )
        self.assertTrue(
            any(
                f.discrepancy_type == DiscrepancyType.DURATION_MISMATCH
                and f.is_genuine_contradiction
                for f in mismatch
            )
        )

        # Number-word equivalence: "six weeks" == "6 weeks" must NOT trigger a duration mismatch.
        quote_6wk = "MRI may be covered after six weeks of conservative treatment when clinically indicated."
        no_mismatch = self.checker.check(
            statement_id="DUR-2",
            statement_text="MRI is covered after 6 weeks of conservative treatment when clinically indicated.",
            evidence_matches=self._exact_match(quote_6wk),
        )
        self.assertFalse(
            any(f.discrepancy_type == DiscrepancyType.DURATION_MISMATCH for f in no_mismatch)
        )

    def test_negation_mismatch_detected(self) -> None:
        quote = "Prior authorization is not required for emergency lumbar MRI."
        findings = self.checker.check(
            statement_id="AUTH-1",
            statement_text="Prior authorization is required for emergency lumbar MRI.",
            evidence_matches=self._exact_match(quote),
        )
        self.assertTrue(
            any(
                f.discrepancy_type == DiscrepancyType.NEGATION_MISMATCH
                and f.is_genuine_contradiction
                for f in findings
            )
        )

    def test_conditional_requirement_and_omitted_exception_detected_as_partial(self) -> None:
        quote = "Prior authorization is required unless the patient presents with cauda equina syndrome."
        findings = self.checker.check(
            statement_id="AUTH-2",
            statement_text="Prior authorization is required for all MRI scans.",
            evidence_matches=self._exact_match(quote),
        )
        self.assertTrue(
            any(f.discrepancy_type == DiscrepancyType.OMITTED_EXCEPTION for f in findings)
        )
        self.assertFalse(findings[0].is_genuine_contradiction)

        decision = self.classifier.classify(
            evidence_matches=self._exact_match(quote),
            semantic_result=SemanticVerificationResult(
                statement_id="AUTH-2",
                verification_status=VerificationStatus.SUPPORTED,
                explanation="Supported core requirement.",
            ),
            contradictions=findings,
            statement_origin=StatementOrigin.EXPLICIT,
        )
        # Disagreement between semantic SUPPORTED and omitted exception -> PARTIALLY_SUPPORTED + manual review
        self.assertEqual(decision.verification_status, VerificationStatus.PARTIALLY_SUPPORTED)
        self.assertTrue(decision.requires_manual_review)

    def test_inferred_statement_never_promoted_to_supported(self) -> None:
        quote = "Clinicians should consider plain radiographs."
        semantic_supported = SemanticVerificationResult(
            statement_id="COV-INF",
            verification_status=VerificationStatus.SUPPORTED,
            explanation="Matches quote.",
        )
        decision = self.classifier.classify(
            evidence_matches=self._exact_match(quote),
            semantic_result=semantic_supported,
            contradictions=[],
            statement_origin=StatementOrigin.INFERRED,
        )
        self.assertNotEqual(decision.verification_status, VerificationStatus.SUPPORTED)
        self.assertEqual(decision.verification_status, VerificationStatus.INSUFFICIENT)
        self.assertTrue(decision.requires_manual_review)


class TestEvidenceVerifierEndToEnd(unittest.TestCase):
    def setUp(self) -> None:
        self.config = ExtractorConfig(
            api_key="test-key",
            model="llama-3.3-70b-versatile",
            temperature=0.0,
            max_retries=2,
            backoff_base_seconds=0.0,
        )

    def test_synthetic_payer_a_and_payer_b_examples(self) -> None:
        # Synthetic Example 1: Payer A -> SUPPORTED
        payer_a_text = (
            "[Page 1 | Section: Coverage]\n"
            "MRI may be covered after six weeks of conservative treatment when clinically indicated."
        )
        payer_a_policy = ExtractedPolicy(
            metadata=PolicyMetadata(
                policy_id="SYNTH-A",
                payer_name="Synthetic Payer A",
                procedure_name="MRI",
            ),
            coverage=CoverageInformation(
                status=CoverageStatus.CONDITIONAL,
                conditions=[
                    EvidencedCondition(
                        condition_id="SYNTH-A-1",
                        statement="MRI may be covered after six weeks of conservative treatment when clinically indicated.",
                        requirement_level=RequirementStrength.CONDITIONAL,
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[
                            Evidence(
                                text="MRI may be covered after six weeks of conservative treatment when clinically indicated.",
                                page_number=1,
                                section="Coverage",
                            )
                        ],
                    )
                ],
            ),
        )
        payer_a_llm = json.dumps(
            {
                "verification_status": "SUPPORTED",
                "explanation": "Evidence explicitly supports conditional coverage after six weeks when clinically indicated.",
                "supporting_points": ["6 weeks conservative treatment", "when clinically indicated"],
                "requires_manual_review": False,
                "statement_origin_assessment": "explicit",
                "confidence_score": 0.94,
            }
        )
        verifier_a = EvidenceVerifier(
            config=self.config,
            client=FakeSequentialGroqClient([payer_a_llm]),
        )
        report_a = verifier_a.verify_policy(payer_a_policy, payer_a_text)

        self.assertEqual(report_a.summary.supported_count, 1)
        self.assertEqual(report_a.results[0].verification_status, VerificationStatus.SUPPORTED)
        self.assertFalse(report_a.results[0].requires_manual_review)

        # Synthetic Example 2: Payer B -> CONTRADICTED with duration mismatch
        payer_b_text = (
            "[Page 1 | Section: Coverage]\n"
            "MRI may be considered after three weeks of conservative treatment."
        )
        payer_b_policy = ExtractedPolicy(
            metadata=PolicyMetadata(
                policy_id="SYNTH-B",
                payer_name="Synthetic Payer B",
                procedure_name="MRI",
            ),
            coverage=CoverageInformation(
                status=CoverageStatus.CONDITIONAL,
                conditions=[
                    EvidencedCondition(
                        condition_id="SYNTH-B-1",
                        statement="MRI is covered after six weeks of conservative treatment.",
                        requirement_level=RequirementStrength.CONDITIONAL,
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[
                            Evidence(
                                text="MRI may be considered after three weeks of conservative treatment.",
                                page_number=1,
                                section="Coverage",
                            )
                        ],
                    )
                ],
            ),
        )
        payer_b_llm = json.dumps(
            {
                "verification_status": "CONTRADICTED",
                "explanation": "Claim states six weeks, whereas Payer B evidence states three weeks.",
                "conflicting_points": ["6 weeks vs 3 weeks conservative treatment"],
                "discrepancies": [
                    {
                        "discrepancy_type": "duration_mismatch",
                        "extracted_value": "6 weeks",
                        "evidence_value": "3 weeks",
                        "explanation": "Duration mismatch between extracted 6 weeks and evidence 3 weeks.",
                        "severity": "high",
                        "is_genuine_contradiction": True,
                    }
                ],
                "requires_manual_review": True,
                "statement_origin_assessment": "explicit",
                "confidence_score": 0.96,
            }
        )
        verifier_b = EvidenceVerifier(
            config=self.config,
            client=FakeSequentialGroqClient([payer_b_llm]),
        )
        report_b = verifier_b.verify_policy(payer_b_policy, payer_b_text)

        self.assertEqual(report_b.summary.contradicted_count, 1)
        self.assertEqual(report_b.results[0].verification_status, VerificationStatus.CONTRADICTED)
        self.assertTrue(report_b.results[0].requires_manual_review)
        self.assertTrue(
            any(
                c.discrepancy_type == DiscrepancyType.DURATION_MISMATCH
                for c in report_b.results[0].contradictions
            )
        )

    def test_module1_to_module2_integration_compatibility(self) -> None:
        sample_path = PROJECT_ROOT / "data" / "sample_policy.txt"
        sample_text = sample_path.read_text(encoding="utf-8")
        doc_input = PolicyDocumentInput(
            metadata=PolicyInputMetadata(source_document_name="apex_lumbar_mri_policy_2026.pdf"),
            raw_text=sample_text,
        )

        # 1. Run Module 1 (mocked Groq)
        m1_payload = _build_sample_extraction_payload()
        m1_extractor = PolicyExtractor(
            config=self.config,
            client=FakeSequentialGroqClient([json.dumps(m1_payload)]),
        )
        extracted_policy = m1_extractor.extract(doc_input)

        # 2. Run Module 2 on Module 1's ExtractedPolicy output
        m2_default_resp = json.dumps(
            {
                "verification_status": "SUPPORTED",
                "explanation": "Evidence matches extracted policy item.",
                "supporting_points": ["Verbatim policy clause supports claim"],
                "requires_manual_review": False,
                "statement_origin_assessment": "explicit",
                "confidence_score": 0.9,
            }
        )
        verifier = EvidenceVerifier(
            config=self.config,
            client=FakeSequentialGroqClient([], default_response=m2_default_resp),
        )
        report = verifier.verify_policy(extracted_policy, doc_input)

        self.assertEqual(report.policy_id, "CG-IMG-2026-014")
        self.assertEqual(report.payer_name, "Apex Commercial Health Plan")
        self.assertGreater(report.summary.total_statements, 0)
        self.assertGreater(report.summary.exact_evidence_matches, 0)
        self.assertEqual(report.summary.unmatched_evidence_quotes, 0)
        self.assertTrue(
            any("Medicare" in w for w in report.policy_level_warnings)
        )

        # Ensure report serializes cleanly to JSON for downstream modules/dashboards.
        report_json = VerificationReporter.to_json(report)
        parsed = json.loads(report_json)
        self.assertEqual(parsed["summary"]["total_statements"], report.summary.total_statements)
        self.assertEqual(parsed["results"][0]["confidence_is_calibrated"], False)

    def test_unrelated_clinical_measurements_with_same_unit_not_contradiction(self) -> None:
        checker = ContradictionChecker()
        classifier = VerificationClassifier()

        for claim, quote in [
            ("BMI must be >= 30%.", "Oxygen saturation must be >= 30%."),
            ("BMI must be >= 30.", "Oxygen saturation must be >= 30%."),
        ]:
            ev = [
                EvidenceMatchResult(
                    evidence_id="EV-1",
                    original_quote=quote,
                    match_type="exact",
                    verified_in_source=True,
                    char_start=0,
                    char_end=len(quote),
                )
            ]
            findings = checker.check("THRESH-BMI", claim, ev)
            self.assertFalse(
                any(
                    f.discrepancy_type
                    in (DiscrepancyType.THRESHOLD_MISMATCH, DiscrepancyType.NUMERICAL_MISMATCH)
                    for f in findings
                )
            )
            self.assertFalse(any(f.is_genuine_contradiction for f in findings))
            self.assertTrue(any(f.discrepancy_type == DiscrepancyType.OTHER for f in findings))

            decision = classifier.classify(
                evidence_matches=ev,
                semantic_result=SemanticVerificationResult(
                    statement_id="THRESH-BMI",
                    verification_status=VerificationStatus.INSUFFICIENT,
                    explanation="Unrelated clinical metrics.",
                    requires_manual_review=True,
                ),
                contradictions=findings,
                statement_origin=StatementOrigin.EXPLICIT,
            )
            self.assertEqual(decision.verification_status, VerificationStatus.INSUFFICIENT)
            self.assertTrue(decision.requires_manual_review)

    def test_same_clinical_measurement_different_thresholds_is_contradiction(self) -> None:
        checker = ContradictionChecker()
        quote = "Body mass index (BMI) must be >= 40 kg/m2."
        ev = [
            EvidenceMatchResult(
                evidence_id="EV-1",
                original_quote=quote,
                match_type="exact",
                verified_in_source=True,
                char_start=0,
                char_end=len(quote),
            )
        ]
        findings = checker.check("THRESH-BMI-2", "BMI must be >= 35 kg/m2.", ev)
        self.assertTrue(
            any(
                f.discrepancy_type == DiscrepancyType.THRESHOLD_MISMATCH
                and f.is_genuine_contradiction
                for f in findings
            )
        )

    def test_omitted_conditional_and_unrelated_qualifier_not_supported(self) -> None:
        checker = ContradictionChecker()
        classifier = VerificationClassifier()
        quote = "MRI is covered after six weeks when clinically indicated."
        ev = [
            EvidenceMatchResult(
                evidence_id="EV-1",
                original_quote=quote,
                match_type="exact",
                verified_in_source=True,
                char_start=0,
                char_end=len(quote),
            )
        ]

        # 1. Omitted conditional requirement
        omitted_findings = checker.check("COND-1", "MRI is covered after six weeks.", ev)
        self.assertTrue(
            any(f.discrepancy_type == DiscrepancyType.MISSING_CONDITION for f in omitted_findings)
        )
        dec_omitted = classifier.classify(
            evidence_matches=ev,
            semantic_result=SemanticVerificationResult(
                statement_id="COND-1",
                verification_status=VerificationStatus.SUPPORTED,
                explanation="Core duration matches.",
            ),
            contradictions=omitted_findings,
            statement_origin=StatementOrigin.EXPLICIT,
        )
        self.assertEqual(dec_omitted.verification_status, VerificationStatus.PARTIALLY_SUPPORTED)
        self.assertTrue(dec_omitted.requires_manual_review)

        # 2. Unrelated qualifier in extracted statement must NOT satisfy evidence condition
        unrelated_findings = checker.check(
            "COND-2",
            "MRI is covered after six weeks if requested on an outpatient basis.",
            ev,
        )
        self.assertTrue(
            any(
                f.discrepancy_type == DiscrepancyType.CONDITIONAL_MISINTERPRETATION
                and not f.is_genuine_contradiction
                for f in unrelated_findings
            )
        )
        dec_unrelated = classifier.classify(
            evidence_matches=ev,
            semantic_result=SemanticVerificationResult(
                statement_id="COND-2",
                verification_status=VerificationStatus.SUPPORTED,
                explanation="Qualifier present.",
            ),
            contradictions=unrelated_findings,
            statement_origin=StatementOrigin.EXPLICIT,
        )
        self.assertEqual(dec_unrelated.verification_status, VerificationStatus.PARTIALLY_SUPPORTED)
        self.assertTrue(dec_unrelated.requires_manual_review)

    def test_mandatory_vs_permissive_coverage_and_strength_variants(self) -> None:
        checker = ContradictionChecker()
        classifier = VerificationClassifier()

        cases = [
            (
                "STR-1",
                "MRI is covered after six weeks.",
                "MRI may be considered after six weeks.",
                RequirementStrength.NOT_SPECIFIED,
                DiscrepancyType.REQUIREMENT_STRENGTH_MISMATCH,
            ),
            (
                "STR-2",
                "Clinicians must obtain lumbar radiographs.",
                "Clinicians may obtain lumbar radiographs.",
                RequirementStrength.MANDATORY,
                DiscrepancyType.REQUIREMENT_STRENGTH_MISMATCH,
            ),
            (
                "STR-3",
                "Lumbar radiographs are required prior to MRI.",
                "Lumbar radiographs are recommended prior to MRI.",
                RequirementStrength.MANDATORY,
                DiscrepancyType.REQUIREMENT_STRENGTH_MISMATCH,
            ),
            (
                "STR-4",
                "MRI is covered after six weeks.",
                "MRI may be covered after six weeks.",
                RequirementStrength.NOT_SPECIFIED,
                DiscrepancyType.REQUIREMENT_STRENGTH_MISMATCH,
            ),
            (
                "STR-5",
                "Outpatient lumbar MRI is covered.",
                "Outpatient lumbar MRI is conditionally covered.",
                RequirementStrength.NOT_SPECIFIED,
                DiscrepancyType.CONDITIONAL_MISINTERPRETATION,
            ),
        ]

        for stmt_id, claim, quote, req_level, expected_disc in cases:
            ev = [
                EvidenceMatchResult(
                    evidence_id="EV-1",
                    original_quote=quote,
                    match_type="exact",
                    verified_in_source=True,
                    char_start=0,
                    char_end=len(quote),
                )
            ]
            findings = checker.check(stmt_id, claim, ev, requirement_level=req_level)
            self.assertTrue(
                any(
                    f.discrepancy_type == expected_disc and not f.is_genuine_contradiction
                    for f in findings
                ),
                msg=f"Failed case {stmt_id}: {findings}",
            )
            decision = classifier.classify(
                evidence_matches=ev,
                semantic_result=SemanticVerificationResult(
                    statement_id=stmt_id,
                    verification_status=VerificationStatus.SUPPORTED,
                    explanation="Same topic.",
                ),
                contradictions=findings,
                statement_origin=StatementOrigin.EXPLICIT,
            )
            self.assertNotEqual(decision.verification_status, VerificationStatus.SUPPORTED)
            self.assertEqual(decision.verification_status, VerificationStatus.PARTIALLY_SUPPORTED)
            self.assertTrue(decision.requires_manual_review)


if __name__ == "__main__":
    unittest.main()
