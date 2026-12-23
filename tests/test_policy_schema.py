"""Unit tests for Module 1 Pydantic schemas."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

from pydantic import ValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from schemas.policy_schema import (
    NOT_SPECIFIED,
    AuthorizationRequiredStatus,
    AuthorizationRequirements,
    ClinicalCriteria,
    ClinicalThreshold,
    CoverageInformation,
    CoverageStatus,
    Evidence,
    EvidencedCondition,
    Exclusion,
    ExtractedPolicy,
    PayerJurisdiction,
    PaymentCondition,
    PolicyDocumentInput,
    PolicyInputMetadata,
    PolicyMetadata,
    PolicySectionChunk,
    RequirementStrength,
    StatementOrigin,
)


class TestPolicySchemas(unittest.TestCase):
    def test_input_requires_raw_text_or_sections(self) -> None:
        with self.assertRaises(ValidationError):
            PolicyDocumentInput(raw_text="   ", sections=[])

    def test_input_sections_format_for_member1_integration(self) -> None:
        doc = PolicyDocumentInput(
            metadata=PolicyInputMetadata(
                policy_id="POL-999",
                source_document_name="member1_parsed.pdf",
            ),
            sections=[
                PolicySectionChunk(
                    section_heading="Coverage",
                    page_number=2,
                    text="Covered when medically necessary.",
                ),
                PolicySectionChunk(
                    section_heading="Exclusions",
                    page_range="3-4",
                    text="Cosmetic procedures are excluded.",
                ),
            ],
        )
        formatted = doc.to_formatted_text()
        self.assertIn("[Page 2 | Section: Coverage]", formatted)
        self.assertIn("Covered when medically necessary.", formatted)
        self.assertIn("[Pages 3-4 | Section: Exclusions]", formatted)

    def test_missing_fields_coerce_to_not_specified(self) -> None:
        meta = PolicyMetadata(policy_id=None, payer_name="   ", effective_date=None)
        self.assertEqual(meta.policy_id, NOT_SPECIFIED)
        self.assertEqual(meta.payer_name, NOT_SPECIFIED)
        self.assertEqual(meta.effective_date, NOT_SPECIFIED)
        self.assertEqual(meta.payer_type, PayerJurisdiction.NOT_SPECIFIED)

    def test_invalid_enum_and_extra_fields_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            CoverageInformation(status="maybe_covered")  # type: ignore[arg-type]

        with self.assertRaises(ValidationError):
            PolicyMetadata(unexpected_field="hallucinated")  # type: ignore[call-arg]

        with self.assertRaises(ValidationError):
            ClinicalThreshold(
                metric_name="BMI",
                operator="~=" ,  # type: ignore[arg-type]
                value="35",
                unit="kg/m2",
                raw_expression="BMI ~= 35 kg/m2",
            )

    def test_evidence_requires_non_empty_text_and_valid_page(self) -> None:
        with self.assertRaises(ValidationError):
            Evidence(text="   ", page_number=1)

        with self.assertRaises(ValidationError):
            Evidence(text="Valid quote", page_number=0)

    def test_full_extracted_policy_roundtrip(self) -> None:
        ev = Evidence(
            text="Prior authorization is required for all elective requests.",
            page_number=3,
            section="Prior Authorization Requirements",
            source_document_name="sample.pdf",
        )
        policy = ExtractedPolicy(
            metadata=PolicyMetadata(
                policy_id="POL-001",
                payer_name="Example Payer",
                payer_type=PayerJurisdiction.COMMERCIAL,
                procedure_name="Lumbar Spine MRI",
                effective_date="2026-01-01",
                source_document_name="sample.pdf",
            ),
            coverage=CoverageInformation(
                status=CoverageStatus.CONDITIONAL,
                conditions=[
                    EvidencedCondition(
                        statement="Medical necessity must be established",
                        requirement_level=RequirementStrength.MANDATORY,
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev],
                    )
                ],
            ),
            clinical_criteria=ClinicalCriteria(
                symptom_duration=">= 6 weeks",
                thresholds_and_measurements=[
                    ClinicalThreshold(
                        metric_name="symptom_duration",
                        operator=">=",
                        value="6",
                        unit="weeks",
                        raw_expression=">= 6 weeks",
                        evidence=[ev],
                    )
                ],
            ),
            authorization=AuthorizationRequirements(
                required=AuthorizationRequiredStatus.YES,
                conditions=[
                    EvidencedCondition(
                        statement="Prior authorization required before scheduling",
                        requirement_level=RequirementStrength.MANDATORY,
                        evidence=[ev],
                    )
                ],
            ),
            exclusions=[
                Exclusion(
                    category="non_covered_situation",
                    description="Asymptomatic screening is not covered.",
                    evidence=[ev],
                )
            ],
            payment_conditions=[
                PaymentCondition(
                    category="frequency_limit",
                    description="Limited to 1 MRI per 12 months.",
                    frequency_limit="1 per 12 months",
                    evidence=[ev],
                )
            ],
        )

        serialized = policy.model_dump_json()
        parsed = json.loads(serialized)
        reloaded = ExtractedPolicy.model_validate(parsed)
        self.assertEqual(reloaded.metadata.policy_id, "POL-001")
        self.assertEqual(reloaded.coverage.status, CoverageStatus.CONDITIONAL)
        self.assertEqual(reloaded.authorization.required, AuthorizationRequiredStatus.YES)
        self.assertEqual(reloaded.clinical_criteria.thresholds_and_measurements[0].unit, "weeks")

    def test_missing_statement_origin_does_not_default_to_explicit(self) -> None:
        ev = Evidence(text="Sample policy quote", page_number=1, section="Coverage")
        cond_omitted = EvidencedCondition(statement="Condition without origin", evidence=[ev])
        cond_null = EvidencedCondition.model_validate(
            {"statement": "Condition with null origin", "statement_origin": None, "evidence": [ev.model_dump()]}
        )
        self.assertEqual(cond_omitted.statement_origin, StatementOrigin.NOT_SPECIFIED)
        self.assertEqual(cond_null.statement_origin, StatementOrigin.NOT_SPECIFIED)


if __name__ == "__main__":
    unittest.main()
