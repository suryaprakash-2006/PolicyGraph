"""End-to-end integration test across Modules 1–7 using only public interfaces.

Flow exercised deterministically with mocked external Groq API responses only:
PolicyDocumentInput -> Module 1 (PolicyExtractor)
                    -> Module 2 (EvidenceVerifier)
                    -> Module 3 (TerminologyNormalizer)
                    -> Module 4 (SemanticMatcher)
                    -> Module 5 (PolicyGraphBuilder)
                    -> Module 6 (PolicyRuleEngine)
                    -> Module 7 (PolicyContradictionDetector)
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from contradiction_detection import (
    ComparisonOutcome,
    DifferenceCategory,
    DifferenceDetectionReport,
    PolicyContradictionDetector,
    SeverityLevel,
)
from extraction import ExtractorConfig, PolicyExtractor
from normalization import NormalizedPolicyResult, TerminologyNormalizer
from policy_graph import PolicyGraphBuildResult, PolicyGraphBuilder
from rule_engine import CaseInformation, CaseMeasurement, EngineEvaluationReport, EvaluationStatus, PolicyRuleEngine
from schemas.policy_schema import (
    ExtractedPolicy,
    PayerJurisdiction,
    PolicyDocumentInput,
    PolicyInputMetadata,
    PolicySectionChunk,
)
from semantic_matching import PolicyMatchingReport, SemanticMatcher, SimilarityConfig
from verification import EvidenceVerifier, VerificationReport, VerificationStatus


def _completion(payload: dict[str, Any]) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(payload)))]
    )


class _MockExtractionGroqClient:
    """Mocks only Groq's completions API for Module 1 extraction."""

    def __init__(self, payloads: list[dict[str, Any]]) -> None:
        self._payloads = list(payloads)
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self._create)
        )

    def _create(self, **_kwargs: object) -> SimpleNamespace:
        if not self._payloads:
            raise AssertionError("No more mock extraction payloads available.")
        return _completion(self._payloads.pop(0))


class _MockVerificationGroqClient:
    """Mocks only Groq's completions API for Module 2 semantic verification."""

    def __init__(self, insufficient_substrings: tuple[str, ...] = ()) -> None:
        self._insufficient = insufficient_substrings
        self.chat = SimpleNamespace(
            completions=SimpleNamespace(create=self._create)
        )

    def _create(self, **kwargs: object) -> SimpleNamespace:
        messages = kwargs.get("messages") or []
        prompt_blob = "\n".join(str(m.get("content", "")) for m in messages)
        if any(tok.lower() in prompt_blob.lower() for tok in self._insufficient):
            return _completion(
                {
                    "verification_status": "INSUFFICIENT",
                    "explanation": "Evidence does not sufficiently substantiate the extracted claim.",
                    "supporting_points": [],
                    "missing_points": ["Missing verifiable clinical support in source quote."],
                    "conflicting_points": [],
                    "discrepancies": [],
                    "confidence_score": 0.25,
                    "requires_manual_review": True,
                }
            )
        return _completion(
            {
                "verification_status": "SUPPORTED",
                "explanation": "Matched verbatim source quotation directly supports the claim.",
                "supporting_points": ["Claim matches verified quotation in source text."],
                "missing_points": [],
                "conflicting_points": [],
                "discrepancies": [],
                "confidence_score": 0.95,
                "requires_manual_review": False,
            }
        )


def _run_end_to_end_pipeline(
    doc_a: PolicyDocumentInput,
    extracted_json_a: dict[str, Any],
    doc_b: PolicyDocumentInput,
    extracted_json_b: dict[str, Any],
    case_info: CaseInformation,
    insufficient_substrings: tuple[str, ...] = (),
) -> tuple[
    ExtractedPolicy,
    ExtractedPolicy,
    VerificationReport,
    VerificationReport,
    NormalizedPolicyResult,
    NormalizedPolicyResult,
    PolicyMatchingReport,
    PolicyGraphBuildResult,
    EngineEvaluationReport,
    DifferenceDetectionReport,
]:
    """Execute the real Modules 1–7 pipeline without mocking any internal module."""
    config = ExtractorConfig(api_key="test-mock-key-only", model="llama-3.3-70b-versatile")

    # Module 1: AI-Based Policy Extraction (Groq completions mocked)
    extractor_a = PolicyExtractor(
        config=config, client=_MockExtractionGroqClient([extracted_json_a])
    )
    extractor_b = PolicyExtractor(
        config=config, client=_MockExtractionGroqClient([extracted_json_b])
    )
    ext_a = extractor_a.extract(doc_a)
    ext_b = extractor_b.extract(doc_b)

    # Module 2: Evidence Verification (Groq completions mocked; EvidenceMatcher, ContradictionChecker, Classifier real)
    verifier = EvidenceVerifier(
        config=config,
        client=_MockVerificationGroqClient(insufficient_substrings=insufficient_substrings),
    )
    ver_a = verifier.verify_policy(ext_a, doc_a)
    ver_b = verifier.verify_policy(ext_b, doc_b)

    # Module 3: Medical Terminology Normalization
    normalizer = TerminologyNormalizer()
    norm_a = normalizer.normalize_policy(ext_a, verification_report=ver_a)
    norm_b = normalizer.normalize_policy(ext_b, verification_report=ver_b)

    # Module 4: Semantic Policy Matching (include_non_equivalent=True to surface conflicts for Module 7)
    matcher = SemanticMatcher(
        similarity_config=SimilarityConfig(use_fallback_only=True),
        normalizer=normalizer,
    )
    match_report = matcher.match_policies(norm_a, norm_b, include_non_equivalent=True)

    # Module 5: Policy Reasoning Graph
    graph_result = PolicyGraphBuilder().build_graph(
        normalized_policies=[norm_a, norm_b],
        matching_report=match_report,
        verification_reports=[ver_a, ver_b],
    )

    # Module 6: Deterministic Policy Rule Engine
    engine_report = PolicyRuleEngine().evaluate(graph_result, case_info)

    # Module 7: Contradiction Detection & Difference Classification
    contradiction_report = PolicyContradictionDetector().compare_policies(
        matching_reports=match_report,
        policy_graph=graph_result,
        rule_reports=engine_report,
    )

    return (
        ext_a,
        ext_b,
        ver_a,
        ver_b,
        norm_a,
        norm_b,
        match_report,
        graph_result,
        engine_report,
        contradiction_report,
    )


class TestFullPolicyPipelineIntegration(unittest.TestCase):
    """Tests full Modules 1–7 integration across all 10 required scenarios and provenance checks."""

    def test_multi_section_synthetic_policies_end_to_end_and_provenance(self) -> None:
        # Scenarios 3, 4, 5, 6, 7, 8, 9, 10 in two rich multi-page synthetic policy documents
        doc_a = PolicyDocumentInput(
            metadata=PolicyInputMetadata(
                policy_id="SYNTH-INT-ALPHA",
                payer_name="Synthetic Alpha Commercial Plan",
                payer_type=PayerJurisdiction.COMMERCIAL,
                policy_title="Synthetic Alpha Diagnostic Imaging Policy",
                procedure_name="Lumbar MRI",
                effective_date="2026-01-01",
                source_document_name="synthetic_alpha_policy.txt",
            ),
            sections=[
                PolicySectionChunk(
                    section_heading="Coverage Criteria",
                    page_number=1,
                    text=(
                        "Lumbar MRI is covered for lumbar radiculopathy.\n"
                        "Lumbar MRI is covered after 6 weeks of conservative treatment.\n"
                        "Experimental spinal brace is investigational."
                    ),
                ),
                PolicySectionChunk(
                    section_heading="Clinical Thresholds",
                    page_number=2,
                    text=(
                        "BMI >= 30 kg/m2 is required for bariatric surgery.\n"
                        "HbA1c <= 7.0% is required for elective clearance."
                    ),
                ),
                PolicySectionChunk(
                    section_heading="Authorization & Payment",
                    page_number=3,
                    text=(
                        "Prior authorization is required for Lumbar MRI.\n"
                        "Reimbursement requires CPT 72148."
                    ),
                ),
            ],
        )

        doc_b = PolicyDocumentInput(
            metadata=PolicyInputMetadata(
                policy_id="SYNTH-INT-BETA",
                payer_name="Synthetic Beta Commercial Plan",
                payer_type=PayerJurisdiction.COMMERCIAL,
                policy_title="Synthetic Beta Diagnostic Imaging Policy",
                procedure_name="Lumbar MRI",
                effective_date="2026-01-01",
                source_document_name="synthetic_beta_policy.txt",
            ),
            sections=[
                PolicySectionChunk(
                    section_heading="Coverage Criteria",
                    page_number=1,
                    text=(
                        "Lumbar MRI is covered after 8 weeks of conservative treatment.\n"
                        "Discography requires trauma history."
                    ),
                ),
                PolicySectionChunk(
                    section_heading="Exclusions",
                    page_number=2,
                    text="Lumbar MRI is excluded for lumbar radiculopathy.",
                ),
                PolicySectionChunk(
                    section_heading="Clinical Thresholds",
                    page_number=3,
                    text=(
                        "BMI >= 35 kg/m2 is required for bariatric surgery.\n"
                        "Oxygen saturation >= 88% is required for pulmonary assessment."
                    ),
                ),
                PolicySectionChunk(
                    section_heading="Authorization",
                    page_number=4,
                    text="Prior authorization is not required for Lumbar MRI.",
                ),
            ],
        )

        extracted_a = {
            "metadata": {
                "policy_id": "SYNTH-INT-ALPHA",
                "payer_name": "Synthetic Alpha Commercial Plan",
                "payer_type": "commercial",
                "policy_title": "Synthetic Alpha Diagnostic Imaging Policy",
                "procedure_name": "Lumbar MRI",
                "procedure_codes": ["72148"],
                "effective_date": "2026-01-01",
                "source_document_name": "synthetic_alpha_policy.txt",
            },
            "coverage": {
                "status": "conditional",
                "conditions": [
                    {
                        "condition_id": "A-COV-RAD",
                        "statement": "Lumbar MRI is covered for lumbar radiculopathy.",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-A1",
                                "text": "Lumbar MRI is covered for lumbar radiculopathy.",
                                "page_number": 1,
                                "section": "Coverage Criteria",
                                "source_document_name": "synthetic_alpha_policy.txt",
                            }
                        ],
                    },
                    {
                        "condition_id": "A-COV-DUR",
                        "statement": "Lumbar MRI is covered after 6 weeks of conservative treatment.",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-A2",
                                "text": "Lumbar MRI is covered after 6 weeks of conservative treatment.",
                                "page_number": 1,
                                "section": "Coverage Criteria",
                                "source_document_name": "synthetic_alpha_policy.txt",
                            }
                        ],
                    },
                    {
                        "condition_id": "A-NOEV",
                        "statement": "Experimental spinal brace requires special approval.",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [],  # Scenario 7: missing evidence!
                    },
                ],
            },
            "clinical_criteria": {
                "thresholds_and_measurements": [
                    {
                        "threshold_id": "A-THR-BMI",
                        "metric_name": "BMI",
                        "operator": ">=",
                        "value": "30",
                        "unit": "kg/m2",
                        "raw_expression": "BMI >= 30 kg/m2",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-A3",
                                "text": "BMI >= 30 kg/m2 is required for bariatric surgery.",
                                "page_number": 2,
                                "section": "Clinical Thresholds",
                                "source_document_name": "synthetic_alpha_policy.txt",
                            }
                        ],
                    },
                    {
                        "threshold_id": "A-THR-A1C",
                        "metric_name": "HbA1c",
                        "operator": "<=",
                        "value": "7.0",
                        "unit": "%",
                        "raw_expression": "HbA1c <= 7.0%",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-A4",
                                "text": "HbA1c <= 7.0% is required for elective clearance.",
                                "page_number": 2,
                                "section": "Clinical Thresholds",
                                "source_document_name": "synthetic_alpha_policy.txt",
                            }
                        ],
                    },
                ]
            },
            "authorization": {
                "required": "yes",
                "conditions": [
                    {
                        "condition_id": "A-AUTH-1",
                        "statement": "Prior authorization is required for Lumbar MRI.",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-A5",
                                "text": "Prior authorization is required for Lumbar MRI.",
                                "page_number": 3,
                                "section": "Authorization & Payment",
                                "source_document_name": "synthetic_alpha_policy.txt",
                            }
                        ],
                    }
                ],
            },
            "payment_conditions": [
                {
                    "payment_id": "A-PAY-1",
                    "category": "billing_requirement",
                    "description": "Reimbursement requires CPT 72148.",
                    "statement_origin": "explicit",
                    "evidence": [
                        {
                            "evidence_id": "EV-A6",
                            "text": "Reimbursement requires CPT 72148.",
                            "page_number": 3,
                            "section": "Authorization & Payment",
                            "source_document_name": "synthetic_alpha_policy.txt",
                        }
                    ],
                }
            ],
        }

        extracted_b = {
            "metadata": {
                "policy_id": "SYNTH-INT-BETA",
                "payer_name": "Synthetic Beta Commercial Plan",
                "payer_type": "commercial",
                "policy_title": "Synthetic Beta Diagnostic Imaging Policy",
                "procedure_name": "Lumbar MRI",
                "effective_date": "2026-01-01",
                "source_document_name": "synthetic_beta_policy.txt",
            },
            "coverage": {
                "status": "conditional",
                "conditions": [
                    {
                        "condition_id": "B-COV-DUR",
                        "statement": "Lumbar MRI is covered after 8 weeks of conservative treatment.",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-B1",
                                "text": "Lumbar MRI is covered after 8 weeks of conservative treatment.",
                                "page_number": 1,
                                "section": "Coverage Criteria",
                                "source_document_name": "synthetic_beta_policy.txt",
                            }
                        ],
                    },
                    {
                        "condition_id": "B-INSUFF",
                        "statement": "Discography is covered unconditionally without prior imaging.",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-B2",
                                "text": "Discography requires trauma history.",
                                "page_number": 1,
                                "section": "Coverage Criteria",
                                "source_document_name": "synthetic_beta_policy.txt",
                            }
                        ],
                    },
                ],
            },
            "exclusions": [
                {
                    "exclusion_id": "B-EXCL-RAD",
                    "category": "non_covered_situation",
                    "description": "Lumbar MRI is excluded for lumbar radiculopathy.",
                    "statement_origin": "explicit",
                    "evidence": [
                        {
                            "evidence_id": "EV-B3",
                            "text": "Lumbar MRI is excluded for lumbar radiculopathy.",
                            "page_number": 2,
                            "section": "Exclusions",
                            "source_document_name": "synthetic_beta_policy.txt",
                        }
                    ],
                }
            ],
            "clinical_criteria": {
                "thresholds_and_measurements": [
                    {
                        "threshold_id": "B-THR-BMI",
                        "metric_name": "BMI",
                        "operator": ">=",
                        "value": "35",
                        "unit": "kg/m2",
                        "raw_expression": "BMI >= 35 kg/m2",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-B4",
                                "text": "BMI >= 35 kg/m2 is required for bariatric surgery.",
                                "page_number": 3,
                                "section": "Clinical Thresholds",
                                "source_document_name": "synthetic_beta_policy.txt",
                            }
                        ],
                    },
                    {
                        "threshold_id": "B-THR-SPO2",
                        "metric_name": "Oxygen saturation",
                        "operator": ">=",
                        "value": "88",
                        "unit": "%",
                        "raw_expression": "Oxygen saturation >= 88%",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-B5",
                                "text": "Oxygen saturation >= 88% is required for pulmonary assessment.",
                                "page_number": 3,
                                "section": "Clinical Thresholds",
                                "source_document_name": "synthetic_beta_policy.txt",
                            }
                        ],
                    },
                ]
            },
            "authorization": {
                "required": "no",
                "conditions": [
                    {
                        "condition_id": "B-AUTH-1",
                        "statement": "Prior authorization is not required for Lumbar MRI.",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-B6",
                                "text": "Prior authorization is not required for Lumbar MRI.",
                                "page_number": 4,
                                "section": "Authorization",
                                "source_document_name": "synthetic_beta_policy.txt",
                            }
                        ],
                    }
                ],
            },
        }

        case_info = CaseInformation(
            case_id="CASE-INT-001",
            age=48,
            clinical_conditions=["lumbar radiculopathy"],
            procedures=["Lumbar MRI"],
            treatment_durations={"conservative treatment": "6 weeks"},
            measurements={
                "BMI": CaseMeasurement(value=32.0, unit="kg/m2", metric_concept="bmi"),
                "HbA1c": CaseMeasurement(value=6.8, unit="%", metric_concept="hba1c"),
                "Oxygen saturation": CaseMeasurement(value=95.0, unit="%", metric_concept="oxygen_saturation"),
            },
            prior_authorization_obtained=True,
            billing_codes=["72148"],
            attributes={"checked_exclusions": True},
        )

        (
            ext_a,
            ext_b,
            ver_a,
            ver_b,
            _norm_a,
            _norm_b,
            match_report,
            graph_res,
            engine_report,
            contradiction_report,
        ) = _run_end_to_end_pipeline(
            doc_a,
            extracted_a,
            doc_b,
            extracted_b,
            case_info,
            insufficient_substrings=("Discography is covered unconditionally",),
        )

        # Module 1 automatic missing_evidence detection preserved
        self.assertTrue(ext_a.requires_manual_review)
        # Module 5 graph valid
        self.assertTrue(graph_res.validation.is_valid)
        # Module 6 evaluated both policies
        self.assertEqual(set(engine_report.policy_ids), {"SYNTH-INT-ALPHA", "SYNTH-INT-BETA"})
        # Module 7 validation valid
        self.assertTrue(contradiction_report.validation.is_valid)

        # Check Scenario 5 (Coverage vs Exclusion) & Scenario 6 (Authorization Required vs Not Required)
        confirmed = contradiction_report.confirmed_contradictions
        confirmed_cats = {f.difference_category for f in confirmed}
        self.assertIn(DifferenceCategory.EXCLUSION_DIFFERENCE, confirmed_cats)
        self.assertIn(DifferenceCategory.AUTHORIZATION_DIFFERENCE, confirmed_cats)

        # Step 5: Verify full end-to-end provenance preservation on confirmed exclusion contradiction
        cov_excl_finding = next(
            f for f in confirmed if f.difference_category == DifferenceCategory.EXCLUSION_DIFFERENCE
        )
        self.assertEqual(cov_excl_finding.severity, SeverityLevel.CRITICAL)
        self.assertEqual(set(cov_excl_finding.source_policy_ids), {"SYNTH-INT-ALPHA", "SYNTH-INT-BETA"})
        self.assertEqual(cov_excl_finding.original_statement_a, "Lumbar MRI is covered for lumbar radiculopathy.")
        self.assertEqual(cov_excl_finding.original_statement_b, "Lumbar MRI is excluded for lumbar radiculopathy.")
        self.assertIn("Magnetic Resonance Imaging", cov_excl_finding.normalized_statement_a)
        self.assertIn("Magnetic Resonance Imaging", cov_excl_finding.normalized_statement_b)
        self.assertGreaterEqual(len(cov_excl_finding.supporting_evidence), 2)
        quotes = {ev.quote for ev in cov_excl_finding.supporting_evidence}
        self.assertIn("Lumbar MRI is covered for lumbar radiculopathy.", quotes)
        self.assertIn("Lumbar MRI is excluded for lumbar radiculopathy.", quotes)
        pages = {ev.page_number for ev in cov_excl_finding.supporting_evidence}
        sections = {ev.section for ev in cov_excl_finding.supporting_evidence}
        self.assertIn(1, pages)
        self.assertIn(2, pages)
        self.assertIn("Coverage Criteria", sections)
        self.assertIn("Exclusions", sections)
        self.assertEqual(cov_excl_finding.verification_status_a, VerificationStatus.SUPPORTED)
        self.assertEqual(cov_excl_finding.verification_status_b, VerificationStatus.SUPPORTED)
        ctx = cov_excl_finding.comparison_context
        self.assertIsNotNone(ctx.matching_id)
        self.assertIsNotNone(ctx.matching_classification)
        self.assertTrue(ctx.graph_node_ids_a)
        self.assertTrue(ctx.graph_node_ids_b)
        self.assertTrue(ctx.rule_ids_a)
        self.assertTrue(ctx.rule_ids_b)
        self.assertTrue(ctx.rule_evaluation_statuses)

        # Scenario 3 (BMI 30 vs 35) and Scenario 4 (6 vs 8 weeks) -> MATERIAL_DIFFERENCE, not contradiction
        mat_cats = {f.difference_category for f in contradiction_report.material_differences}
        self.assertIn(DifferenceCategory.THRESHOLD_DIFFERENCE, mat_cats)
        self.assertIn(DifferenceCategory.DURATION_DIFFERENCE, mat_cats)

        # Scenario 9: Unrelated clinical metrics sharing '%' (HbA1c vs Oxygen saturation) never compared
        for finding in contradiction_report.findings:
            for mc in finding.metric_comparisons:
                self.assertFalse(
                    mc.same_metric and mc.metric_concept in {"hba1c", "oxygen_saturation"}
                    and mc.numerically_equivalent is True
                )

        # Scenario 10: Unmatched statement ("Reimbursement requires CPT 72148.") preserved
        unmatched_texts = {u.original_statement for u in contradiction_report.unmatched_statements}
        self.assertIn("Reimbursement requires CPT 72148.", unmatched_texts)

        # Scenario 7 & 8: Missing evidence & insufficient verification flagged INSUFFICIENT in Module 2 and blocked in Module 6
        a_noev_ver = next(r for r in ver_a.results if r.statement_id == "A-NOEV")
        b_insuff_ver = next(r for r in ver_b.results if r.statement_id == "B-INSUFF")
        self.assertEqual(a_noev_ver.verification_status, VerificationStatus.INSUFFICIENT)
        self.assertEqual(b_insuff_ver.verification_status, VerificationStatus.INSUFFICIENT)

        # Module 6 blocks INSUFFICIENT statement from ever receiving SATISFIED status
        beta_rules = {
            r.original_statement: r
            for pr in engine_report.policy_reports
            if pr.policy_id == "SYNTH-INT-BETA"
            for r in pr.results
        }
        self.assertNotEqual(
            beta_rules["Discography is covered unconditionally without prior imaging."].evaluation_status,
            EvaluationStatus.SATISFIED,
        )

    def test_scenarios_1_2_7_8_identical_equivalent_missing_evidence_and_insufficient_verification(self) -> None:
        # Scenarios 1 & 2: Identical + Equivalent Terminology end-to-end
        doc1 = PolicyDocumentInput(
            metadata=PolicyInputMetadata(
                policy_id="SYNTH-EQ-A",
                payer_name="Synthetic Eq A",
                procedure_name="MRI",
                source_document_name="eq_a.txt",
            ),
            sections=[
                PolicySectionChunk(
                    section_heading="Criteria",
                    page_number=1,
                    text=(
                        "Physical therapy is required prior to elective spinal surgery.\n"
                        "MRI is covered for HTN history."
                    ),
                )
            ],
        )
        doc2 = PolicyDocumentInput(
            metadata=PolicyInputMetadata(
                policy_id="SYNTH-EQ-B",
                payer_name="Synthetic Eq B",
                procedure_name="MRI",
                source_document_name="eq_b.txt",
            ),
            sections=[
                PolicySectionChunk(
                    section_heading="Criteria",
                    page_number=1,
                    text=(
                        "Physical therapy is required prior to elective spinal surgery.\n"
                        "Magnetic Resonance Imaging is covered for high blood pressure history."
                    ),
                )
            ],
        )
        ext1 = {
            "metadata": {
                "policy_id": "SYNTH-EQ-A",
                "payer_name": "Synthetic Eq A",
                "procedure_name": "MRI",
                "source_document_name": "eq_a.txt",
            },
            "coverage": {
                "status": "conditional",
                "conditions": [
                    {
                        "condition_id": "EQA-1",
                        "statement": "Physical therapy is required prior to elective spinal surgery.",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-EQA1",
                                "text": "Physical therapy is required prior to elective spinal surgery.",
                                "page_number": 1,
                                "section": "Criteria",
                                "source_document_name": "eq_a.txt",
                            }
                        ],
                    },
                    {
                        "condition_id": "EQA-2",
                        "statement": "MRI is covered for HTN history.",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-EQA2",
                                "text": "MRI is covered for HTN history.",
                                "page_number": 1,
                                "section": "Criteria",
                                "source_document_name": "eq_a.txt",
                            }
                        ],
                    },
                ],
            },
        }
        ext2 = {
            "metadata": {
                "policy_id": "SYNTH-EQ-B",
                "payer_name": "Synthetic Eq B",
                "procedure_name": "MRI",
                "source_document_name": "eq_b.txt",
            },
            "coverage": {
                "status": "conditional",
                "conditions": [
                    {
                        "condition_id": "EQB-1",
                        "statement": "Physical therapy is required prior to elective spinal surgery.",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-EQB1",
                                "text": "Physical therapy is required prior to elective spinal surgery.",
                                "page_number": 1,
                                "section": "Criteria",
                                "source_document_name": "eq_b.txt",
                            }
                        ],
                    },
                    {
                        "condition_id": "EQB-2",
                        "statement": "Magnetic Resonance Imaging is covered for high blood pressure history.",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-EQB2",
                                "text": "Magnetic Resonance Imaging is covered for high blood pressure history.",
                                "page_number": 1,
                                "section": "Criteria",
                                "source_document_name": "eq_b.txt",
                            }
                        ],
                    },
                ],
            },
        }
        *_, eq_report = _run_end_to_end_pipeline(
            doc1,
            ext1,
            doc2,
            ext2,
            CaseInformation(
                clinical_conditions=["Hypertension"],
                procedures=["MRI"],
                previous_treatments=["Physical therapy"],
            ),
        )
        self.assertEqual(eq_report.summary.confirmed_contradiction_count, 0)
        self.assertGreaterEqual(eq_report.summary.non_material_difference_count, 2)
        self.assertTrue(
            all(
                f.difference_category == DifferenceCategory.NO_MATERIAL_DIFFERENCE
                and f.severity == SeverityLevel.LOW
                for f in eq_report.non_material_differences
            )
        )

        # Scenarios 7 & 8: Conflicting statements with missing evidence & INSUFFICIENT verification
        # must NEVER produce CONFIRMED_CONTRADICTION in Module 7.
        doc_noev = PolicyDocumentInput(
            metadata=PolicyInputMetadata(
                policy_id="SYNTH-MISS-A",
                payer_name="Synthetic Miss A",
                procedure_name="MRI",
                source_document_name="miss_a.txt",
            ),
            sections=[
                PolicySectionChunk(
                    section_heading="Policy",
                    page_number=1,
                    text="Cervical MRI coverage is mentioned.",
                )
            ],
        )
        doc_ins = PolicyDocumentInput(
            metadata=PolicyInputMetadata(
                policy_id="SYNTH-INS-B",
                payer_name="Synthetic Ins B",
                procedure_name="MRI",
                source_document_name="ins_b.txt",
            ),
            sections=[
                PolicySectionChunk(
                    section_heading="Policy",
                    page_number=1,
                    text="Cervical MRI requires clinical assessment.",
                )
            ],
        )
        ext_miss = {
            "metadata": {
                "policy_id": "SYNTH-MISS-A",
                "payer_name": "Synthetic Miss A",
                "procedure_name": "MRI",
                "source_document_name": "miss_a.txt",
            },
            "coverage": {
                "status": "covered",
                "conditions": [
                    {
                        "condition_id": "MA-1",
                        "statement": "Cervical MRI is covered for neck pain.",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [],  # Missing evidence
                    }
                ],
            },
        }
        ext_ins = {
            "metadata": {
                "policy_id": "SYNTH-INS-B",
                "payer_name": "Synthetic Ins B",
                "procedure_name": "MRI",
                "source_document_name": "ins_b.txt",
            },
            "coverage": {
                "status": "not_covered",
                "conditions": [
                    {
                        "condition_id": "IB-1",
                        "statement": "Cervical MRI is not covered for neck pain.",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "evidence_id": "EV-IB1",
                                "text": "Cervical MRI requires clinical assessment.",
                                "page_number": 1,
                                "section": "Policy",
                                "source_document_name": "ins_b.txt",
                            }
                        ],
                    }
                ],
            },
        }
        *_, blocked_report = _run_end_to_end_pipeline(
            doc_noev,
            ext_miss,
            doc_ins,
            ext_ins,
            CaseInformation(clinical_conditions=["neck pain"], procedures=["Cervical MRI"]),
            insufficient_substrings=("Cervical MRI is not covered for neck pain",),
        )
        self.assertEqual(blocked_report.summary.confirmed_contradiction_count, 0)
        self.assertGreaterEqual(blocked_report.summary.insufficient_information_count, 1)
        f_blocked = blocked_report.findings[0]
        self.assertEqual(f_blocked.comparison_outcome, ComparisonOutcome.INSUFFICIENT_INFORMATION)
        self.assertEqual(f_blocked.severity, SeverityLevel.UNDETERMINED)
        self.assertTrue(f_blocked.requires_manual_review)


if __name__ == "__main__":
    unittest.main()
