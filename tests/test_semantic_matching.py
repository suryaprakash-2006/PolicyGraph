"""Comprehensive unit and integration tests for Module 4 Semantic Policy Matching."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from extraction.policy_extractor import ExtractorConfig, PolicyExtractor
from normalization import TerminologyNormalizer
from schemas.policy_schema import (
    CoverageInformation,
    CoverageStatus,
    Evidence,
    EvidencedCondition,
    Exclusion,
    ExtractedPolicy,
    PolicyDocumentInput,
    PolicyInputMetadata,
    PolicyMetadata,
    RequirementStrength,
    StatementOrigin,
)
from semantic_matching import (
    ConfidenceConfig,
    MatchClassification,
    PolicyMatchingReport,
    SemanticMatcher,
    SimilarityCalculator,
    SimilarityConfig,
)
from verification import EvidenceVerifier
from verification.verification_schema import VerificationStatus

try:
    from tests.test_policy_extractor import _build_sample_extraction_payload
except ImportError:  # When running `unittest discover -s tests` without tests/__init__.py
    from test_policy_extractor import _build_sample_extraction_payload


class _FakeSentenceEncoder:
    """Deterministic mock SentenceTransformer encoder for testing batch embedding & caching."""

    def __init__(self) -> None:
        self.encode_calls: list[list[str]] = []

    def encode(
        self,
        sentences: list[str],
        *,
        normalize_embeddings: bool = True,
        show_progress_bar: bool = False,
    ) -> np.ndarray:
        self.encode_calls.append(list(sentences))
        vectors: list[np.ndarray] = []
        for s in sentences:
            low = s.lower()
            # Project key clinical concepts and domains onto deterministic basis axes.
            vec = np.array(
                [
                    1.0 if ("magnetic resonance imaging" in low or "mri" in low) else 0.0,
                    1.0 if ("conservative" in low or "non-surgical" in low) else 0.0,
                    1.0 if ("six weeks" in low or "6 weeks" in low or "twelve weeks" in low or "12 weeks" in low) else 0.0,
                    1.0 if ("covered" in low or "considered" in low) else 0.0,
                    1.0 if ("myocardial infarction" in low or "heart attack" in low) else 0.0,
                    1.0 if ("hypertension" in low or "high blood pressure" in low) else 0.0,
                    1.0 if ("body mass index" in low or "bmi" in low) else 0.0,
                    1.0 if ("prior authorization" in low or "pa" in low) else 0.0,
                    1.0 if ("diabetes" in low) else 0.0,
                    0.5,
                ],
                dtype=np.float32,
            )
            if normalize_embeddings:
                norm = float(np.linalg.norm(vec))
                if norm > 0:
                    vec = vec / norm
            vectors.append(vec)
        return np.vstack(vectors)


class _FakeGroqClient:
    def __init__(self, responses: list[str], default_response: str | None = None) -> None:
        self._responses = list(responses)
        self._default = default_response
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: object) -> SimpleNamespace:
        content = self._responses.pop(0) if self._responses else self._default
        if content is None:
            raise AssertionError("No fake Groq response left.")
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )


class TestSimilarityCalculator(unittest.TestCase):
    def test_mocked_encoder_batch_and_empty_inputs(self) -> None:
        encoder = _FakeSentenceEncoder()
        calc = SimilarityCalculator(encoder=encoder)

        empty_res = calc.compute_similarity("", "MRI is covered.")
        self.assertFalse(empty_res.is_valid)
        self.assertEqual(empty_res.score, 0.0)

        mat, method = calc.compute_similarity_matrix(
            ["MRI is covered after six weeks.", ""],
            ["Magnetic Resonance Imaging is covered following six weeks."],
        )
        self.assertEqual(method, "sentence_transformer")
        self.assertEqual(mat.shape, (2, 1))
        self.assertGreater(float(mat[0, 0]), 0.85)
        self.assertEqual(float(mat[1, 0]), 0.0)
        # Single batch call for non-empty items
        self.assertEqual(len(encoder.encode_calls), 1)

    def test_deterministic_fallback_handles_similarity_offline(self) -> None:
        calc = SimilarityCalculator(
            config=SimilarityConfig(model_name="all-MiniLM-L6-v2", use_fallback_only=True)
        )
        res = calc.compute_similarity(
            "Magnetic Resonance Imaging is covered after six weeks.",
            "Magnetic Resonance Imaging is covered after six weeks.",
        )
        self.assertTrue(res.is_valid)
        self.assertEqual(res.method, "deterministic_fallback")
        self.assertAlmostEqual(res.score, 1.0, places=5)


class TestSemanticMatcherStatements(unittest.TestCase):
    def setUp(self) -> None:
        self.normalizer = TerminologyNormalizer()
        self.encoder = _FakeSentenceEncoder()
        self.matcher = SemanticMatcher(
            encoder=self.encoder,
            normalizer=self.normalizer,
        )
        # Also create fallback matcher to verify offline deterministic path works end-to-end
        self.fallback_matcher = SemanticMatcher(
            similarity_config=SimilarityConfig(use_fallback_only=True),
            normalizer=self.normalizer,
        )

    def _compare(self, text_a: str, text_b: str, use_fallback: bool = False):
        sa = self.normalizer.normalize_text(text_a, statement_id="A-1")
        sb = self.normalizer.normalize_text(text_b, statement_id="B-1")
        m = self.fallback_matcher if use_fallback else self.matcher
        return m.compare_statements(sa, sb)

    def test_1_identical_policy_statements(self) -> None:
        res = self._compare(
            "MRI is covered after six weeks of conservative treatment.",
            "MRI is covered after six weeks of conservative treatment.",
        )
        self.assertEqual(res.classification, MatchClassification.EXACT_MATCH)
        self.assertGreaterEqual(res.overall_confidence_score, 0.85)
        self.assertFalse(res.requires_manual_review)

    def test_2_semantically_equivalent_different_wording(self) -> None:
        res = self._compare(
            "MRI is covered after six weeks of conservative treatment.",
            "Magnetic Resonance Imaging is covered following six weeks of non-surgical management.",
        )
        self.assertEqual(res.classification, MatchClassification.SEMANTICALLY_EQUIVALENT)
        self.assertFalse(res.requires_manual_review)
        self.assertIn("PGS:PROC:MRI", res.concept_match.shared_concept_ids)

        # Verify deterministic fallback also yields SEMANTICALLY_EQUIVALENT
        res_fb = self._compare(
            "MRI is covered after six weeks of conservative treatment.",
            "Magnetic Resonance Imaging is covered following six weeks of non-surgical management.",
            use_fallback=True,
        )
        self.assertEqual(res_fb.classification, MatchClassification.SEMANTICALLY_EQUIVALENT)

    def test_3_equivalent_medical_synonyms(self) -> None:
        res = self._compare(
            "History of heart attack and high blood pressure requires MRI.",
            "History of MI and HTN requires Magnetic Resonance Imaging.",
        )
        self.assertIn(
            res.classification,
            (MatchClassification.EXACT_MATCH, MatchClassification.SEMANTICALLY_EQUIVALENT),
        )
        self.assertIn("PGS:COND:MYOCARDIAL_INFARCTION", res.concept_match.shared_concept_ids)
        self.assertIn("PGS:COND:HYPERTENSION", res.concept_match.shared_concept_ids)
        self.assertIn("PGS:PROC:MRI", res.concept_match.shared_concept_ids)

    def test_4_different_medical_procedures_with_similar_wording(self) -> None:
        res_mod = self._compare(
            "Lumbar MRI is covered after six weeks of conservative treatment.",
            "Lumbar MRA is covered after six weeks of conservative treatment.",
        )
        self.assertEqual(res_mod.classification, MatchClassification.NOT_EQUIVALENT)
        self.assertTrue(res_mod.concept_match.has_conflicting_concepts)

        res_site = self._compare(
            "Lumbar Spine MRI is covered after six weeks.",
            "Cervical Spine MRI is covered after six weeks.",
        )
        self.assertEqual(res_site.classification, MatchClassification.NOT_EQUIVALENT)
        self.assertTrue(res_site.concept_match.has_conflicting_concepts)

    def test_5_different_clinical_conditions(self) -> None:
        t1_vs_t2 = self._compare(
            "Type 1 Diabetes Mellitus requires insulin therapy.",
            "Type 2 Diabetes Mellitus requires insulin therapy.",
        )
        self.assertEqual(t1_vs_t2.classification, MatchClassification.NOT_EQUIVALENT)
        self.assertTrue(t1_vs_t2.concept_match.has_conflicting_concepts)

        htn_vs_hypo = self._compare(
            "Hypertension requires blood pressure monitoring.",
            "Hypotension requires blood pressure monitoring.",
        )
        self.assertEqual(htn_vs_hypo.classification, MatchClassification.NOT_EQUIVALENT)
        self.assertTrue(htn_vs_hypo.concept_match.has_conflicting_concepts)

    def test_6_different_numerical_thresholds(self) -> None:
        res = self._compare(
            "BMI must be >= 35 kg/m2 for bariatric surgery coverage.",
            "Body Mass Index must be >= 40 kg/m2 for bariatric surgery coverage.",
        )
        self.assertEqual(res.classification, MatchClassification.PARTIALLY_EQUIVALENT)
        self.assertGreater(len(res.requirement_comparison.threshold_differences), 0)

    def test_7_different_duration_requirements(self) -> None:
        res = self._compare(
            "MRI is covered after six weeks of conservative treatment.",
            "MRI is covered after twelve weeks of conservative treatment.",
        )
        self.assertEqual(res.classification, MatchClassification.PARTIALLY_EQUIVALENT)
        self.assertGreater(len(res.requirement_comparison.duration_differences), 0)

    def test_8_mandatory_vs_permissive_coverage(self) -> None:
        res = self._compare(
            "MRI is covered after six weeks.",
            "MRI may be considered after six weeks.",
        )
        self.assertEqual(res.classification, MatchClassification.PARTIALLY_EQUIVALENT)
        self.assertTrue(res.requirement_comparison.requirement_strength_mismatch)
        self.assertTrue(res.requires_manual_review)

    def test_9_negation_differences(self) -> None:
        res = self._compare(
            "MRI is covered for asymptomatic screening.",
            "MRI is not covered for asymptomatic screening.",
        )
        self.assertEqual(res.classification, MatchClassification.NOT_EQUIVALENT)
        self.assertTrue(res.requirement_comparison.negation_mismatch)

    def test_10_missing_clinical_conditions(self) -> None:
        res = self._compare(
            "MRI is covered after six weeks when clinically indicated.",
            "MRI is covered after six weeks.",
        )
        self.assertEqual(res.classification, MatchClassification.PARTIALLY_EQUIVALENT)
        self.assertTrue(res.requirement_comparison.condition_or_exception_mismatch)
        self.assertTrue(res.requires_manual_review)

    def test_11_different_exceptions(self) -> None:
        res = self._compare(
            "PA is required for MRI unless acute trauma.",
            "Prior Authorization is required for MRI unless cauda equina syndrome.",
        )
        self.assertEqual(res.classification, MatchClassification.PARTIALLY_EQUIVALENT)
        self.assertTrue(res.requirement_comparison.condition_or_exception_mismatch)
        self.assertTrue(res.requires_manual_review)

    def test_12_ambiguous_medical_abbreviations(self) -> None:
        res = self._compare(
            "Documented MS is required prior to MRI.",
            "Documented Multiple Sclerosis is required prior to MRI.",
        )
        self.assertEqual(res.classification, MatchClassification.REQUIRES_MANUAL_REVIEW)
        self.assertTrue(res.concept_match.has_uncertain_terminology)
        self.assertIn("MS", res.concept_match.uncertain_terms)
        self.assertTrue(res.requires_manual_review)

    def test_13_missing_or_insufficient_evidence(self) -> None:
        sa = self.normalizer.normalize_text("MRI is covered for back pain.", statement_id="A-1")
        sb = self.normalizer.normalize_text("MRI is covered for back pain.", statement_id="B-1")
        sa = sa.model_copy(update={"verification_status": VerificationStatus.INSUFFICIENT})
        sb = sb.model_copy(update={"verification_status": VerificationStatus.SUPPORTED})

        res = self.matcher.compare_statements(sa, sb)
        self.assertEqual(res.classification, MatchClassification.INSUFFICIENT_INFORMATION)
        self.assertTrue(res.requires_manual_review)

    def test_14_low_semantic_similarity_unrelated_statements(self) -> None:
        res = self._compare(
            "Member copayment applies to outpatient physical therapy visits.",
            "Insulin pump therapy requires HbA1c <= 8.0%.",
            use_fallback=True,
        )
        self.assertEqual(res.classification, MatchClassification.NOT_EQUIVALENT)
        self.assertLess(res.semantic_similarity_score, 0.35)


class TestSemanticMatcherPoliciesAndIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self.normalizer = TerminologyNormalizer()
        self.matcher = SemanticMatcher(
            similarity_config=SimilarityConfig(use_fallback_only=True),
            normalizer=self.normalizer,
        )

    @staticmethod
    def _make_policy(policy_id: str, payer: str, statements: list[tuple[str, str]]) -> ExtractedPolicy:
        ev = Evidence(text="Policy supporting evidence.", page_number=1, section="Coverage")
        conditions = []
        exclusions = []
        for idx, (cat, text) in enumerate(statements, start=1):
            if cat == "exclusion":
                exclusions.append(
                    Exclusion(
                        exclusion_id=f"{policy_id}-EX-{idx}",
                        category="non_covered_situation",
                        description=text,
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev],
                    )
                )
            else:
                conditions.append(
                    EvidencedCondition(
                        condition_id=f"{policy_id}-C-{idx}",
                        statement=text,
                        requirement_level=RequirementStrength.CONDITIONAL,
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev],
                    )
                )
        return ExtractedPolicy(
            metadata=PolicyMetadata(
                policy_id=policy_id,
                payer_name=payer,
                procedure_name="Lumbar MRI",
                source_document_name=f"{policy_id}.pdf",
            ),
            coverage=CoverageInformation(status=CoverageStatus.CONDITIONAL, conditions=conditions),
            exclusions=exclusions,
        )

    def test_15_and_16_and_17_one_to_many_unmatched_and_no_duplicates(self) -> None:
        pol_a = self._make_policy(
            "POL-A",
            "Payer A",
            [
                ("coverage", "MRI is covered after six weeks of conservative treatment."),
                ("coverage", "BMI must be >= 35 kg/m2 for bariatric surgery."),
            ],
        )
        pol_b = self._make_policy(
            "POL-B",
            "Payer B",
            [
                ("coverage", "Magnetic Resonance Imaging is covered following six weeks of non-surgical management."),
                ("coverage", "Magnetic Resonance Imaging is covered after twelve weeks of conservative treatment."),
                ("exclusion", "Cosmetic blepharoplasty is excluded from coverage."),
            ],
        )

        # 1. One-to-many allows POL-A-C-1 to match both MRI statements in Policy B
        report_many = self.matcher.match_policies(pol_a, pol_b, allow_one_to_many=True)
        mri_matches = [m for m in report_many.matches if m.statement_a_id == "POL-A-C-1"]
        self.assertEqual(len(mri_matches), 2)
        # Unmatched statements properly identified
        self.assertTrue(any(u.statement_id == "POL-A-C-2" for u in report_many.unmatched_policy_a))
        self.assertTrue(any(u.statement_id == "POL-B-EX-3" for u in report_many.unmatched_policy_b))
        # No duplicate pairs
        pair_keys = [(m.statement_a_id, m.statement_b_id) for m in report_many.matches]
        self.assertEqual(len(pair_keys), len(set(pair_keys)))

        # 2. One-to-one picks only best match per statement
        report_one = self.matcher.match_policies(pol_a, pol_b, allow_one_to_many=False)
        mri_one = [m for m in report_one.matches if m.statement_a_id == "POL-A-C-1"]
        self.assertEqual(len(mri_one), 1)
        self.assertEqual(mri_one[0].classification, MatchClassification.SEMANTICALLY_EQUIVALENT)

    def test_18_input_immutability(self) -> None:
        pol_a = self._make_policy(
            "IMM-A", "Payer A", [("coverage", "MRI is covered after six weeks of conservative treatment.")]
        )
        pol_b = self._make_policy(
            "IMM-B", "Payer B", [("coverage", "MRI is covered after six weeks of conservative treatment.")]
        )
        norm_a = self.normalizer.normalize_policy(pol_a)
        norm_b = self.normalizer.normalize_policy(pol_b)

        snap_a = norm_a.model_dump_json()
        snap_b = norm_b.model_dump_json()

        report = self.matcher.match_policies(norm_a, norm_b)
        report.matches[0].provenance_a.evidence.clear()

        self.assertEqual(norm_a.model_dump_json(), snap_a)
        self.assertEqual(norm_b.model_dump_json(), snap_b)

    def test_19_module1_module2_module3_integration(self) -> None:
        sample_text = (PROJECT_ROOT / "data" / "sample_policy.txt").read_text(encoding="utf-8")
        doc_a = PolicyDocumentInput(
            metadata=PolicyInputMetadata(source_document_name="apex_lumbar_mri_policy_2026.pdf"),
            raw_text=sample_text,
        )
        cfg = ExtractorConfig(api_key="test-key", backoff_base_seconds=0.0)

        m1_payload_a = _build_sample_extraction_payload()
        ext_a = PolicyExtractor(
            config=cfg,
            client=_FakeGroqClient([json.dumps(m1_payload_a)]),
        ).extract(doc_a)

        m2_resp = json.dumps(
            {
                "verification_status": "SUPPORTED",
                "explanation": "Evidence directly supports statement.",
                "requires_manual_review": False,
                "statement_origin_assessment": "explicit",
                "confidence_score": 0.93,
            }
        )
        ver_a = EvidenceVerifier(
            config=cfg,
            client=_FakeGroqClient([], default_response=m2_resp),
        ).verify_policy(ext_a, doc_a)

        norm_a = self.normalizer.normalize_policy(ext_a, verification_report=ver_a)

        pol_b = self._make_policy(
            "COMP-B",
            "Benchmark Payer B",
            [
                (
                    "coverage",
                    "Radiographs should be obtained prior to Magnetic Resonance Imaging when mechanical instability is suspected.",
                ),
                (
                    "coverage",
                    "Symptoms must persist >= 6 weeks without clinically meaningful improvement.",
                ),
            ],
        )
        norm_b = self.normalizer.normalize_policy(pol_b)

        report = self.matcher.match_policies(norm_a, norm_b)
        self.assertIsInstance(report, PolicyMatchingReport)
        self.assertEqual(report.policy_a_id, "CG-IMG-2026-014")
        self.assertEqual(report.policy_b_id, "COMP-B")
        self.assertGreater(report.summary.total_matches_reported, 0)

        # Ensure Module 1 Evidence and Module 2 VerificationStatus are preserved in match provenance
        matched_with_ev = [m for m in report.matches if len(m.provenance_a.evidence) > 0]
        self.assertGreater(len(matched_with_ev), 0)
        self.assertEqual(matched_with_ev[0].provenance_a.verification_status, VerificationStatus.SUPPORTED)

        # JSON serialization round-trip
        reloaded = PolicyMatchingReport.model_validate(json.loads(report.model_dump_json()))
        self.assertEqual(reloaded.summary.total_matches_reported, report.summary.total_matches_reported)

    def test_20_batch_policy_comparison(self) -> None:
        p1 = self._make_policy("P1", "Payer 1", [("coverage", "MRI is covered after six weeks.")])
        p2 = self._make_policy("P2", "Payer 2", [("coverage", "MRI is covered after six weeks.")])
        p3 = self._make_policy("P3", "Payer 3", [("coverage", "MRI is covered after twelve weeks.")])

        reports = self.matcher.match_policy_batch([(p1, p2), (p1, p3)])
        self.assertEqual(len(reports), 2)
        self.assertEqual(reports[0].matches[0].classification, MatchClassification.EXACT_MATCH)
        self.assertEqual(reports[1].matches[0].classification, MatchClassification.PARTIALLY_EQUIVALENT)

    def test_21_adversarial_perfect_similarity_cannot_override_safety(self) -> None:
        class _ConstantHighEncoder:
            def encode(
                self,
                sentences: list[str],
                *,
                normalize_embeddings: bool = True,
                show_progress_bar: bool = False,
            ) -> np.ndarray:
                # Emit identical unit vectors -> cosine similarity == 1.0 for every pair
                vec = np.ones((len(sentences), 8), dtype=np.float32)
                vec /= np.linalg.norm(vec, axis=1, keepdims=True)
                return vec

        adv_matcher = SemanticMatcher(
            encoder=_ConstantHighEncoder(),
            normalizer=self.normalizer,
        )

        safety_cases = [
            (
                "Lumbar MRI is covered.",
                "Lumbar MRA is covered.",
                MatchClassification.NOT_EQUIVALENT,
            ),
            (
                "BMI must be >= 35 kg/m2.",
                "BMI must be >= 40 kg/m2.",
                MatchClassification.PARTIALLY_EQUIVALENT,
            ),
            (
                "MRI is covered after six weeks.",
                "MRI is covered after twelve weeks.",
                MatchClassification.PARTIALLY_EQUIVALENT,
            ),
            (
                "MRI is covered for screening.",
                "MRI is not covered for screening.",
                MatchClassification.NOT_EQUIVALENT,
            ),
            (
                "MRI is covered after six weeks.",
                "MRI may be considered after six weeks.",
                MatchClassification.PARTIALLY_EQUIVALENT,
            ),
            (
                "MRI is covered after six weeks when clinically indicated.",
                "MRI is covered after six weeks.",
                MatchClassification.PARTIALLY_EQUIVALENT,
            ),
            (
                "PA is required unless acute trauma.",
                "PA is required unless cauda equina syndrome.",
                MatchClassification.PARTIALLY_EQUIVALENT,
            ),
        ]

        for a, b, expected_cls in safety_cases:
            sa = self.normalizer.normalize_text(a, statement_id="SA")
            sb = self.normalizer.normalize_text(b, statement_id="SB")
            res = adv_matcher.compare_statements(sa, sb)
            self.assertAlmostEqual(res.semantic_similarity_score, 1.0, places=5)
            self.assertEqual(res.classification, expected_cls)

    def test_22_confidence_config_validation_and_caps(self) -> None:
        with self.assertRaises(ValueError):
            ConfidenceConfig(weight_similarity=-0.1, weight_concept=0.35)
        with self.assertRaises(ValueError):
            ConfidenceConfig(weight_similarity=0.5, weight_concept=0.5)
        with self.assertRaises(ValueError):
            ConfidenceConfig(low_confidence_threshold=1.5)

    def test_23_real_sentence_transformer_caching_and_method_distinction(self) -> None:
        c1 = SimilarityCalculator(
            SimilarityConfig(model_name="all-MiniLM-L6-v2", local_files_only=True)
        )
        c2 = SimilarityCalculator(
            SimilarityConfig(model_name="all-MiniLM-L6-v2", local_files_only=True)
        )
        enc1 = c1._get_encoder()
        enc2 = c2._get_encoder()
        res = c1.compute_similarity(
            "MRI is covered after six weeks of conservative treatment.",
            "Magnetic Resonance Imaging is covered following six weeks of non-surgical management.",
        )
        if enc1 is not None:
            self.assertIs(enc1, enc2)
            self.assertEqual(res.method, "sentence_transformer")
            self.assertGreater(res.score, 0.7)
        else:
            self.assertEqual(res.method, "deterministic_fallback")


if __name__ == "__main__":
    unittest.main()
