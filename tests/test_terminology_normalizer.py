"""Unit and integration tests for Module 3 Medical Terminology Normalization."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from extraction.policy_extractor import ExtractorConfig, PolicyExtractor
from normalization import (
    CertaintyStatus,
    DictionaryTerminologyResource,
    NormalizationMethod,
    NormalizedPolicyResult,
    TerminologyEntry,
    TerminologyNormalizer,
)
from schemas.policy_schema import (
    CoverageInformation,
    CoverageStatus,
    Evidence,
    EvidencedCondition,
    ExtractedPolicy,
    PolicyDocumentInput,
    PolicyInputMetadata,
    PolicyMetadata,
    RequirementStrength,
    StatementOrigin,
)
from verification import EvidenceVerifier
from verification.verification_schema import (
    VerificationReport,
    VerificationResult,
    VerificationStatus,
    VerificationSummary,
)

try:
    from tests.test_policy_extractor import _build_sample_extraction_payload
except ImportError:  # When running `unittest discover -s tests` without tests/__init__.py
    from test_policy_extractor import _build_sample_extraction_payload


class _FakeGroqClient:
    def __init__(self, responses: list[str], default_response: str | None = None) -> None:
        self._responses = list(responses)
        self._default = default_response
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs: object) -> SimpleNamespace:
        content = self._responses.pop(0) if self._responses else self._default
        if content is None:
            raise AssertionError("No fake Groq response configured.")
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )


class TestTerminologyNormalizer(unittest.TestCase):
    def setUp(self) -> None:
        self.normalizer = TerminologyNormalizer()

    def test_medical_abbreviation_expansion(self) -> None:
        mi = self.normalizer.normalize_term("MI")
        htn = self.normalizer.normalize_term("HTN")
        mri = self.normalizer.normalize_term("MRI")

        self.assertEqual(mi.normalized_term, "Myocardial Infarction")
        self.assertEqual(mi.normalization_method, NormalizationMethod.ABBREVIATION_EXPANSION)
        self.assertEqual(mi.certainty_status, CertaintyStatus.HIGH)
        self.assertFalse(mi.requires_manual_review)
        self.assertIsNotNone(mi.concept_id)

        self.assertEqual(htn.normalized_term, "Hypertension")
        self.assertEqual(mri.normalized_term, "Magnetic Resonance Imaging")

    def test_medical_synonym_normalization(self) -> None:
        heart_attack = self.normalizer.normalize_term("Heart attack")
        high_bp = self.normalizer.normalize_term("High blood pressure")

        self.assertEqual(heart_attack.normalized_term, "Myocardial Infarction")
        self.assertEqual(heart_attack.normalization_method, NormalizationMethod.SYNONYM_MAPPING)
        self.assertEqual(high_bp.normalized_term, "Hypertension")
        self.assertEqual(high_bp.normalization_method, NormalizationMethod.SYNONYM_MAPPING)

    def test_equivalent_terminology_detection(self) -> None:
        stmt_a = self.normalizer.normalize_text(
            "History of heart attack and high blood pressure requires MRI."
        )
        stmt_b = self.normalizer.normalize_text(
            "History of MI and HTN requires Magnetic Resonance Imaging."
        )

        self.assertEqual(stmt_a.normalized_statement, stmt_b.normalized_statement)
        self.assertEqual(stmt_a.concept_ids, stmt_b.concept_ids)
        self.assertEqual(
            stmt_a.normalized_statement,
            "History of Myocardial Infarction and Hypertension requires Magnetic Resonance Imaging.",
        )

    def test_ambiguous_abbreviations_preserve_term_and_flag_review(self) -> None:
        for abbr in ("MS", "PT", "PE"):
            res = self.normalizer.normalize_text(f"Member has documented {abbr} prior to evaluation.")
            self.assertIn(abbr, res.normalized_statement)
            self.assertEqual(res.normalized_statement, res.original_statement)
            self.assertEqual(res.certainty_status, CertaintyStatus.UNCERTAIN)
            self.assertTrue(res.requires_manual_review)
            self.assertEqual(len(res.term_mappings), 1)
            mapping = res.term_mappings[0]
            self.assertEqual(mapping.original_term, abbr)
            self.assertEqual(mapping.normalized_term, abbr)
            self.assertIsNone(mapping.concept_id)
            self.assertEqual(mapping.normalization_method, NormalizationMethod.UNRESOLVED_AMBIGUOUS)
            self.assertGreaterEqual(len(mapping.candidate_meanings), 2)
            self.assertTrue(bool(mapping.review_reason))

        # Numeric unit "50 ms" (milliseconds) must NOT be misread as ambiguous medical "MS".
        ms_unit = self.normalizer.normalize_text("Latency threshold is <= 50 ms.")
        self.assertFalse(ms_unit.requires_manual_review)
        self.assertEqual(ms_unit.term_mappings, [])

    def test_similar_but_clinically_distinct_concepts_not_merged(self) -> None:
        pairs = [
            ("MRI", "MRA"),
            ("CT", "CTA"),
            ("T1DM", "T2DM"),
            ("Hypertension", "Hypotension"),
            ("Lumbar Radiculopathy", "Cervical Radiculopathy"),
            ("CKD", "AKI"),
            ("SBP", "DBP"),
        ]
        for term_a, term_b in pairs:
            res_a = self.normalizer.normalize_term(term_a)
            res_b = self.normalizer.normalize_term(term_b)
            self.assertNotEqual(res_a.normalized_term, res_b.normalized_term)
            self.assertNotEqual(res_a.concept_id, res_b.concept_id)

        # Modifier preservation: "Acute MI" keeps "Acute"
        acute_mi = self.normalizer.normalize_text("Acute MI requires urgent evaluation.")
        self.assertEqual(acute_mi.normalized_statement, "Acute Myocardial Infarction requires urgent evaluation.")

    def test_preserves_numerical_thresholds_and_operators(self) -> None:
        res = self.normalizer.normalize_text("BMI must be >= 30 and HbA1c <= 7.5% for >= 6 weeks.")
        self.assertEqual(
            res.normalized_statement,
            "Body Mass Index must be >= 30 and Hemoglobin A1c <= 7.5% for >= 6 weeks.",
        )
        self.assertTrue(res.preserved_features.semantics_preserved)
        self.assertEqual(res.preserved_features.requirement_modality, "mandatory")
        self.assertIn(">= 30", res.preserved_features.thresholds_and_numbers)
        self.assertIn("<= 7.5%", res.preserved_features.thresholds_and_numbers)
        self.assertIn(">= 6 weeks", res.preserved_features.thresholds_and_numbers)

    def test_preserves_negation(self) -> None:
        res = self.normalizer.normalize_text("MRI is not covered for asymptomatic screening.")
        self.assertEqual(
            res.normalized_statement,
            "Magnetic Resonance Imaging is not covered for asymptomatic screening.",
        )
        self.assertIn("not", res.preserved_features.negation_markers)
        self.assertTrue(res.preserved_features.semantics_preserved)

    def test_preserves_mandatory_and_permissive_language(self) -> None:
        mandatory = self.normalizer.normalize_text("BMI must be >= 30.")
        permissive = self.normalizer.normalize_text("MRI may be considered after six weeks.")

        self.assertEqual(mandatory.preserved_features.requirement_modality, "mandatory")
        self.assertIn("must", mandatory.normalized_statement)

        self.assertEqual(permissive.preserved_features.requirement_modality, "permissive")
        self.assertIn("may be considered", permissive.normalized_statement)
        self.assertEqual(
            permissive.normalized_statement,
            "Magnetic Resonance Imaging may be considered after six weeks.",
        )

    def test_preserves_conditions_and_exceptions(self) -> None:
        res = self.normalizer.normalize_text(
            "PA is required for MRI when clinically indicated unless the member presents to the ED."
        )
        self.assertEqual(
            res.normalized_statement,
            "Prior Authorization is required for Magnetic Resonance Imaging when clinically indicated "
            "unless the member presents to the Emergency Department.",
        )
        self.assertIn("when clinically indicated", res.preserved_features.conditional_markers)
        self.assertIn("unless", res.preserved_features.exception_markers)
        self.assertTrue(res.preserved_features.semantics_preserved)

    def test_external_json_resource_and_conflict_handling(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = Path(tmpdir) / "custom_terms.json"
            json_path.write_text(
                json.dumps(
                    {
                        "entries": [
                            {
                                "canonical_term": "Polysomnography",
                                "concept_id": "EXT:PSG",
                                "category": "procedure",
                                "abbreviations": ["PSG"],
                                "synonyms": ["sleep study"],
                            },
                            # Conflicting definition for HTN should force UNCERTAIN rather than guessing
                            {
                                "canonical_term": "Hypertonia",
                                "concept_id": "EXT:HYPERTONIA",
                                "category": "diagnosis",
                                "abbreviations": ["HTN"],
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            custom_normalizer = TerminologyNormalizer(external_json_paths=[json_path])
            psg = custom_normalizer.normalize_text("Sleep study or PSG ordered for OSA.")
            self.assertEqual(
                psg.normalized_statement,
                "Polysomnography or Polysomnography ordered for Obstructive Sleep Apnea.",
            )
            self.assertIn("EXT:PSG", psg.concept_ids)
            self.assertFalse(psg.requires_manual_review)

            htn_conflict = custom_normalizer.normalize_text("Diagnosis of HTN documented.")
            self.assertEqual(htn_conflict.normalized_statement, "Diagnosis of HTN documented.")
            self.assertTrue(htn_conflict.requires_manual_review)
            self.assertEqual(htn_conflict.certainty_status, CertaintyStatus.UNCERTAIN)

    def test_safety_blocks_custom_mapping_that_alters_negation(self) -> None:
        unsafe_resource = DictionaryTerminologyResource(
            name="unsafe_custom",
            entries=[
                TerminologyEntry(
                    canonical_term="Covered",
                    concept_id="BAD:1",
                    synonyms=("not covered",),
                )
            ],
        )
        norm = TerminologyNormalizer(resources=[unsafe_resource])
        res = norm.normalize_text("MRI is not covered.")
        self.assertIn("not covered", res.normalized_statement)
        self.assertTrue(res.requires_manual_review)

    def test_integration_with_module1_and_module2_schemas(self) -> None:
        sample_text = (PROJECT_ROOT / "data" / "sample_policy.txt").read_text(encoding="utf-8")
        doc_input = PolicyDocumentInput(
            metadata=PolicyInputMetadata(source_document_name="apex_lumbar_mri_policy_2026.pdf"),
            raw_text=sample_text,
        )
        cfg = ExtractorConfig(api_key="test-key", backoff_base_seconds=0.0)

        m1_extractor = PolicyExtractor(
            config=cfg,
            client=_FakeGroqClient([json.dumps(_build_sample_extraction_payload())]),
        )
        extracted_policy = m1_extractor.extract(doc_input)

        m2_resp = json.dumps(
            {
                "verification_status": "SUPPORTED",
                "explanation": "Matched verbatim policy text.",
                "requires_manual_review": False,
                "statement_origin_assessment": "explicit",
                "confidence_score": 0.92,
            }
        )
        verifier = EvidenceVerifier(
            config=cfg,
            client=_FakeGroqClient([], default_response=m2_resp),
        )
        verification_report = verifier.verify_policy(extracted_policy, doc_input)

        # Normalize using both Module 1 and Module 2 outputs
        original_proc = extracted_policy.metadata.procedure_name
        original_cond_stmt = extracted_policy.coverage.conditions[0].statement

        result = self.normalizer.normalize_policy(
            extracted_policy=extracted_policy,
            verification_report=verification_report,
        )

        self.assertIsInstance(result, NormalizedPolicyResult)
        # Original Module 1 data is never mutated/overwritten
        self.assertEqual(extracted_policy.metadata.procedure_name, original_proc)
        self.assertEqual(extracted_policy.coverage.conditions[0].statement, original_cond_stmt)

        # Normalized procedure and statements retain concept IDs, code hints, evidence, and Module 2 status
        self.assertEqual(result.normalized_procedure_name, "Lumbar Spine Magnetic Resonance Imaging")
        self.assertEqual(result.procedure_codes, ["72148", "72149", "72158"])
        self.assertGreater(result.summary.total_statements, 0)
        self.assertGreater(result.summary.abbreviations_expanded, 0)

        first_stmt = result.statements[0]
        self.assertIn("Prior Authorization", first_stmt.normalized_statement)
        self.assertGreater(len(first_stmt.evidence), 0)
        self.assertIsNotNone(first_stmt.verification_status)
        self.assertIsNotNone(first_stmt.verification_result)
        self.assertTrue(
            any("Magnetic Resonance Imaging" in s.normalized_statement for s in result.statements)
        )

        diag_stmts = [s for s in result.statements if s.category == "clinical_diagnosis"]
        self.assertEqual(diag_stmts[0].code_hints, ["M54.16", "M48.06"])

        # Round-trip JSON serialization for Module 4 consumption
        serialized = result.model_dump_json()
        reloaded = NormalizedPolicyResult.model_validate(json.loads(serialized))
        self.assertEqual(reloaded.policy_id, "CG-IMG-2026-014")
        self.assertIsNotNone(reloaded.verification_report)

    def test_all_eight_ambiguous_abbreviations_never_expanded(self) -> None:
        for abbr in ("MS", "PT", "PE", "RA", "CA", "DM", "BS", "CP"):
            term_res = self.normalizer.normalize_term(abbr)
            self.assertEqual(term_res.original_term, abbr)
            self.assertEqual(term_res.normalized_term, abbr)
            self.assertIsNone(term_res.concept_id)
            self.assertEqual(term_res.certainty_status, CertaintyStatus.UNCERTAIN)
            self.assertEqual(term_res.normalization_method, NormalizationMethod.UNRESOLVED_AMBIGUOUS)
            self.assertTrue(term_res.requires_manual_review)
            self.assertGreaterEqual(len(term_res.candidate_meanings), 2)
            self.assertTrue(bool(term_res.review_reason))

            stmt_res = self.normalizer.normalize_text(f"Documented {abbr} required before MRI.")
            self.assertIn(abbr, stmt_res.normalized_statement)
            self.assertEqual(stmt_res.certainty_status, CertaintyStatus.UNCERTAIN)
            self.assertTrue(stmt_res.requires_manual_review)
            # Unambiguous MRI in the same sentence still normalizes cleanly without guessing abbr.
            self.assertIn("Magnetic Resonance Imaging", stmt_res.normalized_statement)

    def test_alphanumeric_threshold_abbreviations_preserve_numeric_thresholds(self) -> None:
        spo2 = self.normalizer.normalize_text("SpO2 must be >= 90% and SaO2 >= 88%.")
        self.assertEqual(
            spo2.normalized_statement,
            "Oxygen Saturation must be >= 90% and Oxygen Saturation >= 88%.",
        )
        self.assertFalse(spo2.requires_manual_review)
        self.assertTrue(spo2.preserved_features.semantics_preserved)
        self.assertEqual(spo2.preserved_features.thresholds_and_numbers, [">= 90%", ">= 88%"])
        self.assertEqual(spo2.preserved_features.requirement_modality, "mandatory")

        hba1c = self.normalizer.normalize_text("T1DM requires HbA1c <= 7.5%.")
        self.assertEqual(
            hba1c.normalized_statement,
            "Type 1 Diabetes Mellitus requires Hemoglobin A1c <= 7.5%.",
        )
        self.assertFalse(hba1c.requires_manual_review)
        self.assertEqual(hba1c.preserved_features.thresholds_and_numbers, ["<= 7.5%"])

    def test_normalize_policy_strict_immutability_and_verification_status_propagation(self) -> None:
        ev = Evidence(
            evidence_id="EV-1",
            text="MRI is not covered for asymptomatic HTN screening.",
            page_number=2,
            section="Exclusions",
            source_document_name="policy.pdf",
        )
        policy = ExtractedPolicy(
            metadata=PolicyMetadata(
                policy_id="POL-IMM-1",
                payer_name="Payer X",
                procedure_name="MRI",
                source_document_name="policy.pdf",
            ),
            coverage=CoverageInformation(
                status=CoverageStatus.CONDITIONAL,
                conditions=[
                    EvidencedCondition(
                        condition_id="COV-1",
                        statement="MRI is covered for HTN.",
                        requirement_level=RequirementStrength.CONDITIONAL,
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev],
                    )
                ],
            ),
        )
        report = VerificationReport(
            policy_id="POL-IMM-1",
            payer_name="Payer X",
            procedure_name="MRI",
            source_document_name="policy.pdf",
            summary=VerificationSummary(total_statements=1, contradicted_count=1, manual_review_count=1),
            results=[
                VerificationResult(
                    statement_id="COV-1",
                    field_path="coverage.conditions[0]",
                    category="coverage_condition",
                    extracted_statement="MRI is covered for HTN.",
                    statement_origin=StatementOrigin.EXPLICIT,
                    verification_status=VerificationStatus.CONTRADICTED,
                    original_evidence_quotes=[ev.text],
                    page_numbers=[2],
                    sections=["Exclusions"],
                    requires_manual_review=True,
                    review_reasons=["Negation conflict with evidence."],
                )
            ],
        )

        policy_before = policy.model_dump_json()
        report_before = report.model_dump_json()

        normalized = self.normalizer.normalize_policy(policy, verification_report=report)

        # Mutate returned NormalizedPolicyResult copies to confirm inputs stay isolated
        normalized.extracted_policy.metadata.procedure_name = "MUTATED"
        assert normalized.verification_report is not None
        normalized.verification_report.results[0].review_reasons.append("MUTATED")

        self.assertEqual(policy.model_dump_json(), policy_before)
        self.assertEqual(report.model_dump_json(), report_before)

        stmt = normalized.statements[0]
        self.assertEqual(
            stmt.normalized_statement,
            "Magnetic Resonance Imaging is covered for Hypertension.",
        )
        self.assertEqual(stmt.evidence[0].text, ev.text)
        self.assertEqual(stmt.evidence[0].page_number, 2)
        self.assertEqual(stmt.verification_status, VerificationStatus.CONTRADICTED)
        self.assertTrue(stmt.requires_manual_review)
        self.assertIn("Negation conflict with evidence.", stmt.review_reasons)


if __name__ == "__main__":
    unittest.main()
