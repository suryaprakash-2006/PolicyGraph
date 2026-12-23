"""Unit tests for PolicyExtractor using mocked Groq API responses."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import groq
import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import main as cli_main
from extraction.policy_extractor import (
    ExtractorConfig,
    PolicyConfigurationError,
    PolicyExtractor,
    PolicyLLMAPIError,
    PolicyValidationError,
)
from schemas.policy_schema import (
    NOT_SPECIFIED,
    AuthorizationRequiredStatus,
    CoverageStatus,
    PayerJurisdiction,
    PolicyDocumentInput,
    PolicyInputMetadata,
    PolicySectionChunk,
    RequirementStrength,
    ReviewFlagReason,
    StatementOrigin,
)


def _make_completion(content: str) -> SimpleNamespace:
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def _make_httpx_response(status_code: int, url: str = "https://api.groq.com/openai/v1/chat/completions") -> httpx.Response:
    request = httpx.Request("POST", url)
    return httpx.Response(status_code=status_code, request=request)


def _make_httpx_request(url: str = "https://api.groq.com/openai/v1/chat/completions") -> httpx.Request:
    return httpx.Request("POST", url)


class FakeCompletions:
    def __init__(self, outcomes: list[object]) -> None:
        self._outcomes = list(outcomes)
        self.calls: list[dict[str, object]] = []

    def create(self, **kwargs: object) -> object:
        self.calls.append(kwargs)
        if not self._outcomes:
            raise AssertionError("No more fake outcomes configured.")
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return _make_completion(str(outcome))


class FakeGroqClient:
    def __init__(self, outcomes: list[object]) -> None:
        self.completions = FakeCompletions(outcomes)
        self.chat = SimpleNamespace(completions=self.completions)


SAMPLE_POLICY_PATH = PROJECT_ROOT / "data" / "sample_policy.txt"


def _build_sample_extraction_payload() -> dict[str, object]:
    """Build a realistic structured response matching verbatim quotes in data/sample_policy.txt."""
    return {
        "metadata": {
            "policy_id": "CG-IMG-2026-014",
            "payer_name": "Apex Commercial Health Plan",
            "payer_type": "commercial",
            "policy_title": "Clinical Coverage Guideline for Outpatient Lumbar Spine Magnetic Resonance Imaging (MRI)",
            "procedure_name": "Lumbar Spine MRI",
            "procedure_codes": ["72148", "72149", "72158"],
            "policy_version": "v3.2",
            "effective_date": "2026-01-01",
            "source_document_name": "apex_lumbar_mri_policy_2026.pdf",
            "medicare_reference_only": True,
            "evidence": [
                {
                    "text": "Policy ID: CG-IMG-2026-014",
                    "page_number": 1,
                    "section": "Policy Header and Identification",
                    "source_document_name": "apex_lumbar_mri_policy_2026.pdf",
                }
            ],
        },
        "coverage": {
            "status": "conditional",
            "summary": "Conditionally covered when medical necessity criteria and prior authorization requirements are met.",
            "conditions": [
                {
                    "statement": "Covered only when all clinical eligibility criteria and prior authorization requirements are satisfied.",
                    "requirement_level": "mandatory",
                    "statement_origin": "explicit",
                    "evidence": [
                        {
                            "text": "Outpatient lumbar spine MRI is considered medically necessary and conditionally covered only when all clinical eligibility criteria and prior authorization requirements in this policy are satisfied.",
                            "page_number": 1,
                            "section": "Coverage Determination",
                        }
                    ],
                },
                {
                    "statement": "Obtaining plain lumbar radiographs prior to MRI when mechanical instability is suspected is recommended, not mandatory.",
                    "requirement_level": "recommended",
                    "statement_origin": "explicit",
                    "evidence": [
                        {
                            "text": "Ordering clinicians should obtain plain lumbar radiographs prior to MRI when mechanical instability is suspected, although radiographs are not strictly required for coverage.",
                            "page_number": 2,
                            "section": "Clinical Criteria and Medical Necessity",
                        }
                    ],
                },
            ],
            "medical_necessity_requirements": [
                {
                    "statement": "Symptoms must persist >= 6 weeks and conservative therapy must be completed.",
                    "requirement_level": "mandatory",
                    "statement_origin": "explicit",
                    "evidence": [
                        {
                            "text": "To establish medical necessity for non-urgent outpatient lumbar spine MRI, the member must meet all of the following criteria:",
                            "page_number": 2,
                            "section": "Clinical Criteria and Medical Necessity",
                        }
                    ],
                }
            ],
            "evidence": [],
        },
        "clinical_criteria": {
            "required_symptoms": [
                {
                    "description": "Persistent low back pain with radicular symptoms or neurogenic claudication",
                    "code_hints": [],
                    "requirement_level": "mandatory",
                    "statement_origin": "explicit",
                    "time_limit": ">= 6 weeks",
                    "evidence": [
                        {
                            "text": "1. Required Symptoms: Persistent low back pain with radicular symptoms (radiating leg pain, numbness, or motor weakness) or neurogenic claudication.",
                            "page_number": 2,
                            "section": "Clinical Criteria and Medical Necessity",
                        }
                    ],
                }
            ],
            "required_diagnoses": [
                {
                    "description": "Suspected lumbar radiculopathy, spinal stenosis, or suspected cauda equina syndrome",
                    "code_hints": ["M54.16", "M48.06"],
                    "requirement_level": "mandatory",
                    "statement_origin": "explicit",
                    "time_limit": "not_specified",
                    "evidence": [
                        {
                            "text": "3. Required Diagnoses: Documented clinical diagnosis of suspected lumbar radiculopathy (ICD-10 M54.16), spinal stenosis (ICD-10 M48.06), or suspected cauda equina syndrome.",
                            "page_number": 2,
                            "section": "Clinical Criteria and Medical Necessity",
                        }
                    ],
                }
            ],
            "symptom_duration": ">= 6 weeks",
            "symptom_duration_evidence": [
                {
                    "text": "2. Symptom Duration: Symptoms must have persisted for >= 6 weeks without clinically meaningful improvement.",
                    "page_number": 2,
                    "section": "Clinical Criteria and Medical Necessity",
                }
            ],
            "previous_treatments_required": [
                {
                    "description": "At least two conservative therapies for >= 6 weeks (structured physical therapy, prescribed anti-inflammatory/analgesic medication, or activity modification) unless red-flag symptoms are present.",
                    "code_hints": [],
                    "requirement_level": "mandatory",
                    "statement_origin": "explicit",
                    "time_limit": ">= 6 weeks",
                    "evidence": [
                        {
                            "text": "4. Previous Treatments Required: The member must have completed >= 6 weeks of conservative therapy, including at least two of the following: structured physical therapy, prescribed anti-inflammatory or analgesic medication, or activity modification, unless red-flag symptoms are present.",
                            "page_number": 2,
                            "section": "Clinical Criteria and Medical Necessity",
                        }
                    ],
                }
            ],
            "thresholds_and_measurements": [
                {
                    "metric_name": "pain_vas_score",
                    "operator": ">=",
                    "value": "6",
                    "unit": "10-point VAS",
                    "raw_expression": ">= 6 on a 10-point Visual Analog Scale (VAS)",
                    "requirement_level": "mandatory",
                    "statement_origin": "explicit",
                    "evidence": [
                        {
                            "text": "Baseline pain severity score must be >= 6 on a 10-point Visual Analog Scale (VAS), OR objective motor strength deficit <= 4/5 on physical examination.",
                            "page_number": 2,
                            "section": "Clinical Criteria and Medical Necessity",
                        }
                    ],
                }
            ],
            "other_eligibility_requirements": [],
        },
        "authorization": {
            "required": "yes",
            "conditions": [
                {
                    "statement": "Prior authorization is required for all elective and non-urgent outpatient lumbar spine MRI requests prior to scheduling.",
                    "requirement_level": "mandatory",
                    "statement_origin": "explicit",
                    "evidence": [
                        {
                            "text": "Prior authorization is required for all elective and non-urgent outpatient lumbar spine MRI requests prior to scheduling the imaging study.",
                            "page_number": 3,
                            "section": "Prior Authorization Requirements",
                        }
                    ],
                }
            ],
            "documentation_requirements": [
                {
                    "statement": "Clinical office notes dated within the past 30 days documenting neurological examination findings.",
                    "requirement_level": "mandatory",
                    "statement_origin": "explicit",
                    "evidence": [
                        {
                            "text": "- Clinical office notes dated within the past 30 days documenting neurological examination findings.",
                            "page_number": 3,
                            "section": "Prior Authorization Requirements",
                        }
                    ],
                }
            ],
            "exceptions": [
                {
                    "statement": "Waived for emergency department evaluations or acute red-flag presentations.",
                    "requirement_level": "conditional",
                    "statement_origin": "explicit",
                    "evidence": [
                        {
                            "text": "- Prior authorization is waived for emergency department evaluations or documented acute red-flag presentations (cauda equina syndrome, progressive motor deficit, suspected spinal infection, or acute spinal trauma).",
                            "page_number": 3,
                            "section": "Prior Authorization Requirements",
                        }
                    ],
                }
            ],
            "turnaround_or_validity": "5 business days (standard); 72 hours (expedited)",
            "evidence": [],
        },
        "exclusions": [
            {
                "category": "non_covered_situation",
                "description": "Screening lumbar spine MRI in asymptomatic individuals is excluded.",
                "exceptions": [],
                "statement_origin": "explicit",
                "evidence": [
                    {
                        "text": "- Screening lumbar spine MRI in asymptomatic individuals.",
                        "page_number": 4,
                        "section": "Exclusions and Limitations",
                    }
                ],
            }
        ],
        "payment_conditions": [
            {
                "category": "frequency_limit",
                "description": "Limited to 1 outpatient lumbar spine MRI per anatomical region per 12-month period unless surgical follow-up exception applies.",
                "billing_codes": ["72148", "72149", "72158"],
                "frequency_limit": "1 per anatomical region per 12-month period",
                "requirement_level": "mandatory",
                "statement_origin": "explicit",
                "evidence": [
                    {
                        "text": "Reimbursement is limited to 1 outpatient lumbar spine MRI per anatomical region per 12-month period unless a documented surgical follow-up exception applies.",
                        "page_number": 5,
                        "section": "Payment and Billing Conditions",
                    }
                ],
            }
        ],
        "manual_review_flags": [
            {
                "reason": "ambiguous",
                "severity": "medium",
                "field_path": "authorization.turnaround_or_validity",
                "description": "Policy does not specify whether severe pain alone qualifies for 72-hour expedited review.",
                "conflicting_statements": [
                    "Standard authorization determinations are issued within 5 business days",
                    "Section 4.B elsewhere states expedited requests are reviewed within 72 hours without specifying whether severe pain alone qualifies for expedited review.",
                ],
                "evidence": [
                    {
                        "text": "Note on Turnaround: Standard authorization determinations are issued within 5 business days; however, Section 4.B elsewhere states expedited requests are reviewed within 72 hours without specifying whether severe pain alone qualifies for expedited review.",
                        "page_number": 3,
                        "section": "Prior Authorization Requirements",
                    }
                ],
            }
        ],
        "requires_manual_review": True,
        "extraction_audit": None,
    }


class TestPolicyExtractor(unittest.TestCase):
    def setUp(self) -> None:
        self.sample_text = SAMPLE_POLICY_PATH.read_text(encoding="utf-8")
        self.config = ExtractorConfig(
            api_key="test-key",
            model="llama-3.3-70b-versatile",
            temperature=0.0,
            max_retries=3,
            backoff_base_seconds=0.0,
        )

    def test_successful_extraction_and_evidence_grounding(self) -> None:
        payload = _build_sample_extraction_payload()
        client = FakeGroqClient([json.dumps(payload)])
        extractor = PolicyExtractor(config=self.config, client=client)

        result = extractor.extract(self.sample_text)

        # Metadata
        self.assertEqual(result.metadata.policy_id, "CG-IMG-2026-014")
        self.assertEqual(result.metadata.payer_name, "Apex Commercial Health Plan")
        self.assertEqual(result.metadata.payer_type, PayerJurisdiction.COMMERCIAL)
        self.assertEqual(result.metadata.procedure_name, "Lumbar Spine MRI")
        self.assertEqual(result.metadata.effective_date, "2026-01-01")
        self.assertTrue(result.metadata.medicare_reference_only)

        # Coverage & mandatory vs recommended distinction
        self.assertEqual(result.coverage.status, CoverageStatus.CONDITIONAL)
        self.assertEqual(result.coverage.conditions[0].requirement_level, RequirementStrength.MANDATORY)
        self.assertEqual(result.coverage.conditions[1].requirement_level, RequirementStrength.RECOMMENDED)

        # Clinical criteria & exact numeric preservation
        self.assertEqual(result.clinical_criteria.symptom_duration, ">= 6 weeks")
        self.assertEqual(result.clinical_criteria.thresholds_and_measurements[0].operator, ">=")
        self.assertEqual(result.clinical_criteria.thresholds_and_measurements[0].value, "6")
        self.assertEqual(result.clinical_criteria.required_diagnoses[0].code_hints, ["M54.16", "M48.06"])

        # Authorization, exclusions, payment
        self.assertEqual(result.authorization.required, AuthorizationRequiredStatus.YES)
        self.assertEqual(len(result.authorization.documentation_requirements), 1)
        self.assertEqual(len(result.authorization.exceptions), 1)
        self.assertEqual(len(result.exclusions), 1)
        self.assertEqual(result.payment_conditions[0].frequency_limit, "1 per anatomical region per 12-month period")

        # Evidence preservation & grounding
        ev = result.coverage.conditions[0].evidence[0]
        self.assertTrue(ev.verified_in_source)
        self.assertIsNotNone(ev.char_start)
        self.assertEqual(ev.page_number, 1)
        self.assertEqual(ev.section, "Coverage Determination")
        self.assertEqual(ev.source_document_name, "apex_lumbar_mri_policy_2026.pdf")
        self.assertIsNotNone(result.extraction_audit)
        assert result.extraction_audit is not None
        self.assertGreater(result.extraction_audit.evidence_grounded_count, 0)
        self.assertEqual(result.extraction_audit.evidence_unverified_count, 0)

        # Ambiguity flag
        self.assertTrue(result.requires_manual_review)
        self.assertEqual(result.manual_review_flags[0].reason, ReviewFlagReason.AMBIGUOUS)

    def test_missing_information_and_caller_metadata_reconciliation(self) -> None:
        minimal_text = "Coverage for experimental gene therapy X is not addressed for pediatric use."
        minimal_payload = {
            "metadata": {
                "policy_id": "not_specified",
                "payer_name": "not_specified",
                "payer_type": "not_specified",
                "policy_title": "not_specified",
                "procedure_name": "Gene Therapy X",
                "procedure_codes": [],
                "policy_version": "not_specified",
                "effective_date": "not_specified",
                "source_document_name": "not_specified",
                "medicare_reference_only": False,
                "evidence": [],
            },
            "coverage": {
                "status": "not_specified",
                "summary": "not_specified",
                "conditions": [],
                "medical_necessity_requirements": [],
                "evidence": [],
            },
            "clinical_criteria": {
                "required_symptoms": [],
                "required_diagnoses": [],
                "symptom_duration": "not_specified",
                "symptom_duration_evidence": [],
                "previous_treatments_required": [],
                "thresholds_and_measurements": [],
                "other_eligibility_requirements": [],
            },
            "authorization": {
                "required": "not_specified",
                "conditions": [],
                "documentation_requirements": [],
                "exceptions": [],
                "turnaround_or_validity": "not_specified",
                "evidence": [],
            },
            "exclusions": [],
            "payment_conditions": [],
            "manual_review_flags": [],
            "requires_manual_review": False,
            "extraction_audit": None,
        }
        client = FakeGroqClient([json.dumps(minimal_payload)])
        extractor = PolicyExtractor(config=self.config, client=client)

        doc_input = PolicyDocumentInput(
            metadata=PolicyInputMetadata(
                policy_id="POL-CALLER-1",
                procedure_name="Different Name",
                source_document_name="minimal.txt",
            ),
            raw_text=minimal_text,
        )
        result = extractor.extract(doc_input)

        # Backfilled missing fields from caller metadata
        self.assertEqual(result.metadata.policy_id, "POL-CALLER-1")
        self.assertEqual(result.metadata.source_document_name, "minimal.txt")
        self.assertEqual(result.metadata.payer_name, NOT_SPECIFIED)
        self.assertEqual(result.coverage.status, CoverageStatus.NOT_SPECIFIED)
        self.assertEqual(result.authorization.required, AuthorizationRequiredStatus.NOT_SPECIFIED)

        # Metadata conflict flagged rather than silently ignored
        self.assertTrue(result.requires_manual_review)
        self.assertTrue(
            any(f.reason == ReviewFlagReason.METADATA_CONFLICT for f in result.manual_review_flags)
        )

    def test_contradictory_and_unverified_evidence_flagged(self) -> None:
        doc = (
            "[Page 1 | Section: Auth]\nPrior authorization is NOT required for outpatient MRI.\n"
            "[Page 4 | Section: Billing]\nClaims without prior authorization will be denied."
        )
        payload = {
            "metadata": {"procedure_name": "Outpatient MRI"},
            "coverage": {"status": "conditional"},
            "clinical_criteria": {},
            "authorization": {
                "required": "conditional",
                "conditions": [
                    {
                        "statement": "Possible implied requirement",
                        "requirement_level": "conditional",
                        "statement_origin": "inferred",
                        "evidence": [
                            {
                                "text": "Fabricated quote not present in source text",
                                "page_number": 1,
                                "section": "Auth",
                            }
                        ],
                    }
                ],
            },
            "exclusions": [],
            "payment_conditions": [],
            "manual_review_flags": [
                {
                    "reason": "contradictory",
                    "severity": "high",
                    "field_path": "authorization.required",
                    "description": "Page 1 states prior auth is not required, while Page 4 denies claims without prior auth.",
                    "conflicting_statements": [
                        "Prior authorization is NOT required for outpatient MRI.",
                        "Claims without prior authorization will be denied.",
                    ],
                    "evidence": [
                        {
                            "text": "Prior authorization is NOT required for outpatient MRI.",
                            "page_number": 1,
                            "section": "Auth",
                        }
                    ],
                }
            ],
            "requires_manual_review": True,
        }
        client = FakeGroqClient([json.dumps(payload)])
        extractor = PolicyExtractor(config=self.config, client=client)

        result = extractor.extract(doc)
        reasons = {f.reason for f in result.manual_review_flags}
        self.assertTrue(result.requires_manual_review)
        self.assertIn(ReviewFlagReason.CONTRADICTORY, reasons)
        self.assertIn(ReviewFlagReason.MISSING_EVIDENCE, reasons)
        self.assertIn(ReviewFlagReason.INFERRED_CLAIM, reasons)
        self.assertEqual(result.authorization.conditions[0].statement_origin, StatementOrigin.INFERRED)
        self.assertFalse(result.authorization.conditions[0].evidence[0].verified_in_source)

    def test_malformed_json_then_repair_retry_succeeds(self) -> None:
        valid_payload = _build_sample_extraction_payload()
        fenced_json = f"```json\n{json.dumps(valid_payload)}\n```"
        client = FakeGroqClient(["{not valid json", fenced_json])
        extractor = PolicyExtractor(config=self.config, client=client)

        result = extractor.extract(self.sample_text)
        self.assertEqual(result.metadata.policy_id, "CG-IMG-2026-014")
        self.assertEqual(len(client.completions.calls), 2)

    def test_validation_failure_exhausts_retries_and_raises(self) -> None:
        bad_schema_json = json.dumps({"coverage": {"status": "invalid_enum_value"}})
        client = FakeGroqClient([bad_schema_json, bad_schema_json, bad_schema_json])
        extractor = PolicyExtractor(config=self.config, client=client)

        with self.assertRaises(PolicyValidationError):
            extractor.extract(self.sample_text)
        self.assertEqual(len(client.completions.calls), 3)

    def test_json_schema_unsupported_falls_back_to_json_object(self) -> None:
        valid_payload = _build_sample_extraction_payload()
        bad_req = groq.BadRequestError(
            "Model does not support response_format json_schema",
            response=_make_httpx_response(400),
            body=None,
        )
        client = FakeGroqClient([bad_req, json.dumps(valid_payload)])
        extractor = PolicyExtractor(config=self.config, client=client)

        result = extractor.extract(self.sample_text)
        self.assertEqual(result.metadata.policy_id, "CG-IMG-2026-014")
        self.assertEqual(
            client.completions.calls[0]["response_format"]["type"],  # type: ignore[index]
            "json_schema",
        )
        self.assertEqual(
            client.completions.calls[1]["response_format"]["type"],  # type: ignore[index]
            "json_object",
        )

    def test_transient_api_error_retries_then_fails(self) -> None:
        rate_err = groq.RateLimitError(
            "Rate limit exceeded",
            response=_make_httpx_response(429),
            body=None,
        )
        conn_err = groq.APIConnectionError(request=_make_httpx_request())
        client = FakeGroqClient([rate_err, conn_err, rate_err])
        extractor = PolicyExtractor(config=self.config, client=client)

        with self.assertRaises(PolicyLLMAPIError):
            extractor.extract(self.sample_text)
        self.assertEqual(len(client.completions.calls), 3)

    def test_auth_error_fails_fast_without_retry(self) -> None:
        auth_err = groq.AuthenticationError(
            "Invalid API key",
            response=_make_httpx_response(401),
            body=None,
        )
        client = FakeGroqClient([auth_err])
        extractor = PolicyExtractor(config=self.config, client=client)

        with self.assertRaises(PolicyConfigurationError):
            extractor.extract(self.sample_text)
        self.assertEqual(len(client.completions.calls), 1)

    def test_missing_api_key_raises_configuration_error(self) -> None:
        with patch.dict("os.environ", {"GROQ_API_KEY": ""}, clear=False):
            cfg = ExtractorConfig(api_key=None)
            with self.assertRaises(PolicyConfigurationError):
                PolicyExtractor(config=cfg)

    def test_cli_main_writes_output_with_mocked_extractor(self) -> None:
        payload = _build_sample_extraction_payload()
        client = FakeGroqClient([json.dumps(payload)])
        fake_extractor = PolicyExtractor(config=self.config, client=client)
        out_path = PROJECT_ROOT / "tests" / "_tmp_cli_output.json"
        try:
            with patch("main.PolicyExtractor", return_value=fake_extractor), patch(
                "main.ExtractorConfig.from_env", return_value=self.config
            ):
                exit_code = cli_main.main(
                    ["--input", str(SAMPLE_POLICY_PATH), "--output", str(out_path)]
                )
            self.assertEqual(exit_code, 0)
            self.assertTrue(out_path.exists())
            parsed = json.loads(out_path.read_text(encoding="utf-8"))
            self.assertEqual(parsed["metadata"]["policy_id"], "CG-IMG-2026-014")
        finally:
            if out_path.exists():
                out_path.unlink()

    def test_condition_with_no_evidence_flags_missing_evidence_and_blocks_explicit(self) -> None:
        doc = "[Page 1 | Section: Coverage]\nCoverage requires documented medical necessity."
        payload = {
            "metadata": {"procedure_name": "Lumbar MRI"},
            "coverage": {
                "status": "conditional",
                "conditions": [
                    {
                        "statement": "Documented medical necessity is required",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [],
                    }
                ],
                "medical_necessity_requirements": [
                    {
                        "statement": "Failed conservative care",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [],
                    }
                ],
            },
            "clinical_criteria": {
                "required_symptoms": [
                    {
                        "description": "Radicular pain",
                        "statement_origin": "explicit",
                        "evidence": [],
                    }
                ],
                "thresholds_and_measurements": [
                    {
                        "metric_name": "pain_vas",
                        "operator": ">=",
                        "value": "6",
                        "unit": "points",
                        "raw_expression": ">= 6 points",
                        "statement_origin": "explicit",
                        "evidence": [],
                    }
                ],
            },
            "authorization": {
                "required": "yes",
                "conditions": [
                    {
                        "statement": "Prior auth required",
                        "statement_origin": "explicit",
                        "evidence": [],
                    }
                ],
            },
            "exclusions": [
                {
                    "category": "non_covered_situation",
                    "description": "Asymptomatic screening",
                    "statement_origin": "explicit",
                    "evidence": [],
                }
            ],
            "payment_conditions": [
                {
                    "category": "frequency_limit",
                    "description": "1 per year",
                    "statement_origin": "explicit",
                    "evidence": [],
                }
            ],
            "requires_manual_review": False,
        }
        client = FakeGroqClient([json.dumps(payload)])
        extractor = PolicyExtractor(config=self.config, client=client)

        result = extractor.extract(doc)

        self.assertTrue(result.requires_manual_review)
        # No evidence invented
        self.assertEqual(result.coverage.conditions[0].evidence, [])
        self.assertEqual(result.exclusions[0].evidence, [])
        # Model cannot claim explicit support when evidence is absent
        self.assertEqual(result.coverage.conditions[0].statement_origin, StatementOrigin.INFERRED)
        self.assertEqual(
            result.clinical_criteria.thresholds_and_measurements[0].statement_origin,
            StatementOrigin.INFERRED,
        )
        self.assertEqual(result.authorization.conditions[0].statement_origin, StatementOrigin.INFERRED)
        self.assertEqual(result.exclusions[0].statement_origin, StatementOrigin.INFERRED)
        self.assertEqual(result.payment_conditions[0].statement_origin, StatementOrigin.INFERRED)

        missing_paths = {
            f.field_path
            for f in result.manual_review_flags
            if f.reason == ReviewFlagReason.MISSING_EVIDENCE
        }
        self.assertIn("coverage.conditions[0]", missing_paths)
        self.assertIn("coverage.medical_necessity_requirements[0]", missing_paths)
        self.assertIn("clinical_criteria.required_symptoms[0]", missing_paths)
        self.assertIn("clinical_criteria.thresholds_and_measurements[0]", missing_paths)
        self.assertIn("authorization.conditions[0]", missing_paths)
        self.assertIn("exclusions[0]", missing_paths)
        self.assertIn("payment_conditions[0]", missing_paths)

    def test_exact_evidence_match_sets_positions_and_preserves_refs(self) -> None:
        quote = "Outpatient MRI requires prior authorization before scheduling."
        doc = f"[Page 2 | Section: Prior Authorization]\n{quote}\nOther text."
        payload = {
            "metadata": {"procedure_name": "Outpatient MRI"},
            "coverage": {"status": "conditional"},
            "authorization": {
                "required": "yes",
                "conditions": [
                    {
                        "statement": "Prior authorization required before scheduling",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "text": quote,
                                "page_number": 2,
                                "section": "Prior Authorization",
                            }
                        ],
                    }
                ],
            },
        }
        client = FakeGroqClient([json.dumps(payload)])
        extractor = PolicyExtractor(config=self.config, client=client)

        result = extractor.extract(doc)
        ev = result.authorization.conditions[0].evidence[0]

        self.assertEqual(ev.match_type, "exact")
        self.assertTrue(ev.verified_in_source)
        self.assertIsNotNone(ev.char_start)
        self.assertIsNotNone(ev.char_end)
        self.assertEqual(doc[ev.char_start : ev.char_end], quote)
        self.assertEqual(ev.page_number, 2)
        self.assertEqual(ev.section, "Prior Authorization")
        assert result.extraction_audit is not None
        self.assertEqual(result.extraction_audit.evidence_exact_match_count, 1)
        self.assertEqual(result.extraction_audit.evidence_normalized_match_count, 0)

    def test_normalized_whitespace_match_never_sets_exact_positions(self) -> None:
        doc = (
            "[Page 3 | Section: Clinical Criteria]\n"
            "Symptoms must   persist\nfor >= 6   weeks without improvement."
        )
        quote = "Symptoms must persist for >= 6 weeks without improvement."
        payload = {
            "metadata": {"procedure_name": "Lumbar MRI"},
            "coverage": {
                "status": "conditional",
                "conditions": [
                    {
                        "statement": "Symptoms must persist >= 6 weeks",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "text": quote,
                                "page_number": 3,
                                "section": "Clinical Criteria",
                            }
                        ],
                    }
                ],
            },
        }
        client = FakeGroqClient([json.dumps(payload)])
        extractor = PolicyExtractor(config=self.config, client=client)

        result = extractor.extract(doc)
        ev = result.coverage.conditions[0].evidence[0]

        self.assertEqual(ev.match_type, "normalized_whitespace")
        self.assertTrue(ev.verified_in_source)
        self.assertIsNone(ev.char_start)
        self.assertIsNone(ev.char_end)
        self.assertEqual(ev.text, quote)
        self.assertEqual(ev.page_number, 3)
        self.assertEqual(ev.section, "Clinical Criteria")
        assert result.extraction_audit is not None
        self.assertEqual(result.extraction_audit.evidence_exact_match_count, 0)
        self.assertEqual(result.extraction_audit.evidence_normalized_match_count, 1)
        self.assertEqual(result.extraction_audit.evidence_grounded_count, 1)

    def test_unmatched_evidence_quote_flagged_without_positions(self) -> None:
        doc = "[Page 1 | Section: Coverage]\nMRI is covered for acute trauma."
        payload = {
            "metadata": {"procedure_name": "MRI"},
            "coverage": {
                "status": "covered",
                "conditions": [
                    {
                        "statement": "Covered for chronic migraine",
                        "requirement_level": "mandatory",
                        "statement_origin": "explicit",
                        "evidence": [
                            {
                                "text": "MRI is always covered for chronic migraine.",
                                "page_number": 1,
                                "section": "Coverage",
                            }
                        ],
                    }
                ],
            },
        }
        client = FakeGroqClient([json.dumps(payload)])
        extractor = PolicyExtractor(config=self.config, client=client)

        result = extractor.extract(doc)
        ev = result.coverage.conditions[0].evidence[0]

        self.assertEqual(ev.match_type, "unmatched")
        self.assertFalse(ev.verified_in_source)
        self.assertIsNone(ev.char_start)
        self.assertIsNone(ev.char_end)
        self.assertTrue(result.requires_manual_review)
        self.assertTrue(
            any(
                f.reason == ReviewFlagReason.MISSING_EVIDENCE
                and f.field_path == "coverage.conditions[0]"
                for f in result.manual_review_flags
            )
        )
        assert result.extraction_audit is not None
        self.assertEqual(result.extraction_audit.evidence_unverified_count, 1)

    def test_inferred_and_missing_statement_origin_flagged(self) -> None:
        quote = "Conservative therapy is discussed in clinical notes."
        doc = f"[Page 2 | Section: Criteria]\n{quote}"
        payload = {
            "metadata": {"procedure_name": "Physical Therapy"},
            "coverage": {
                "status": "conditional",
                "conditions": [
                    {
                        "statement": "Clinician notes likely required before approval",
                        "requirement_level": "conditional",
                        "statement_origin": "inferred",
                        "evidence": [{"text": quote, "page_number": 2, "section": "Criteria"}],
                    },
                    {
                        # statement_origin omitted intentionally -> must NOT become explicit
                        "statement": "Therapy duration may apply",
                        "requirement_level": "conditional",
                        "evidence": [{"text": quote, "page_number": 2, "section": "Criteria"}],
                    },
                ],
            },
        }
        client = FakeGroqClient([json.dumps(payload)])
        extractor = PolicyExtractor(config=self.config, client=client)

        result = extractor.extract(doc)
        self.assertTrue(result.requires_manual_review)
        self.assertEqual(result.coverage.conditions[0].statement_origin, StatementOrigin.INFERRED)
        self.assertEqual(result.coverage.conditions[1].statement_origin, StatementOrigin.NOT_SPECIFIED)
        reasons_by_path = {
            (f.field_path, f.reason) for f in result.manual_review_flags
        }
        self.assertIn(("coverage.conditions[0]", ReviewFlagReason.INFERRED_CLAIM), reasons_by_path)
        self.assertIn(("coverage.conditions[1]", ReviewFlagReason.AMBIGUOUS), reasons_by_path)

    def test_ambiguous_condition_automatically_generates_review_flag(self) -> None:
        quote = "Expedited review may be granted depending on clinical urgency."
        doc = f"[Page 3 | Section: Authorization]\n{quote}"
        payload = {
            "metadata": {"procedure_name": "Spine MRI"},
            "coverage": {"status": "conditional"},
            "authorization": {
                "required": "conditional",
                "conditions": [
                    {
                        "statement": "Expedited review depends on undefined clinical urgency",
                        "requirement_level": "conditional",
                        "statement_origin": "explicit",
                        "needs_manual_review": True,
                        "review_note": "Policy leaves 'clinical urgency' undefined.",
                        "evidence": [
                            {"text": quote, "page_number": 3, "section": "Authorization"}
                        ],
                    }
                ],
            },
        }
        client = FakeGroqClient([json.dumps(payload)])
        extractor = PolicyExtractor(config=self.config, client=client)

        result = extractor.extract(doc)
        self.assertTrue(result.requires_manual_review)
        self.assertTrue(
            any(
                f.reason == ReviewFlagReason.AMBIGUOUS
                and f.field_path == "authorization.conditions[0]"
                and "clinical urgency" in f.description
                for f in result.manual_review_flags
            )
        )

    def test_member1_section_chunk_interface_regression(self) -> None:
        chunk_text = "Coverage is limited to 1 scan per 12 months."
        doc_input = PolicyDocumentInput(
            metadata=PolicyInputMetadata(
                policy_id="M1-001",
                source_document_name="member1_output.pdf",
            ),
            sections=[
                PolicySectionChunk(
                    section_heading="Payment Limits",
                    page_number=4,
                    text=chunk_text,
                )
            ],
        )
        payload = {
            "metadata": {"procedure_name": "CT Scan"},
            "coverage": {"status": "conditional"},
            "payment_conditions": [
                {
                    "category": "frequency_limit",
                    "description": "1 scan per 12 months",
                    "frequency_limit": "1 per 12 months",
                    "statement_origin": "explicit",
                    "evidence": [
                        {
                            "text": chunk_text,
                            "page_number": 4,
                            "section": "Payment Limits",
                        }
                    ],
                }
            ],
        }
        client = FakeGroqClient([json.dumps(payload)])
        extractor = PolicyExtractor(config=self.config, client=client)

        result = extractor.extract(doc_input)
        self.assertEqual(result.metadata.policy_id, "M1-001")
        ev = result.payment_conditions[0].evidence[0]
        self.assertEqual(ev.match_type, "exact")
        self.assertEqual(ev.source_document_name, "member1_output.pdf")
        self.assertEqual(ev.page_number, 4)
        self.assertEqual(ev.section, "Payment Limits")
        formatted = doc_input.to_formatted_text()
        self.assertEqual(formatted[ev.char_start : ev.char_end], chunk_text)


if __name__ == "__main__":
    unittest.main()
