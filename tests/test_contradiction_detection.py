"""Comprehensive synthetic tests for Module 7 Contradiction Detection & Difference Classification."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from contradiction_detection import (
    ComparisonContext,
    ComparisonOutcome,
    ContradictionResult,
    ContradictionValidator,
    DifferenceCategory,
    DifferenceClassification,
    MetricComparisonDetail,
    PolicyContradictionDetector,
    SeverityAssessment,
    SeverityLevel,
)
from normalization import TerminologyNormalizer
from policy_graph import PolicyGraphBuilder
from rule_engine import CaseInformation, PolicyRuleEngine
from schemas.policy_schema import (
    AuthorizationRequiredStatus,
    AuthorizationRequirements,
    ClinicalCriteria,
    ClinicalCriterionItem,
    ClinicalThreshold,
    CoverageInformation,
    CoverageStatus,
    Evidence,
    EvidencedCondition,
    Exclusion,
    ExtractedPolicy,
    PayerJurisdiction,
    PaymentCondition,
    PolicyMetadata,
    RequirementStrength,
    StatementOrigin,
)
from semantic_matching import MatchClassification, SemanticMatcher, SimilarityConfig
from verification.verification_schema import (
    EvidenceMatchResult,
    VerificationReport,
    VerificationResult,
    VerificationStatus,
    VerificationSummary,
)


def _ev(eid: str, text: str, doc: str, page: int = 1, section: str = "Policy") -> Evidence:
    return Evidence(
        evidence_id=eid,
        text=text,
        page_number=page,
        section=section,
        source_document_name=doc,
        char_start=0,
        char_end=len(text),
        verified_in_source=True,
    )


def _ver_report_all_supported(
    policy: ExtractedPolicy,
    status: VerificationStatus = VerificationStatus.SUPPORTED,
) -> VerificationReport:
    results: list[VerificationResult] = []
    idx = 0

    def _add(stmt_id: str, field_path: str, cat: str, text: str, evs: list[Evidence]) -> None:
        nonlocal idx
        idx += 1
        matches = [
            EvidenceMatchResult(
                evidence_id=e.evidence_id or f"EV-{idx}",
                original_quote=e.text,
                match_type="exact",
                verified_in_source=True,
                char_start=0,
                char_end=len(e.text),
                page_number=e.page_number or 1,
                section=e.section,
                source_document_name=e.source_document_name,
            )
            for e in evs
        ]
        results.append(
            VerificationResult(
                statement_id=stmt_id,
                field_path=field_path,
                category=cat,
                extracted_statement=text,
                statement_origin=StatementOrigin.EXPLICIT,
                verification_status=status,
                original_evidence_quotes=[e.text for e in evs],
                evidence_matches=matches,
                evidence_match=matches[0] if matches else None,
                page_numbers=[e.page_number for e in evs if e.page_number is not None],
                sections=[e.section for e in evs],
                requires_manual_review=(status != VerificationStatus.SUPPORTED),
                review_reasons=(
                    [f"synthetic_status_{status.value.lower()}"]
                    if status != VerificationStatus.SUPPORTED
                    else []
                ),
            )
        )

    for i, c in enumerate(policy.coverage.conditions):
        _add(c.condition_id or f"C-{i}", f"coverage.conditions[{i}]", "coverage_condition", c.statement, c.evidence)
    for i, d in enumerate(policy.clinical_criteria.required_diagnoses):
        _add(d.criterion_id or f"D-{i}", f"clinical_criteria.required_diagnoses[{i}]", "clinical_criterion", d.description, d.evidence)
    for i, t in enumerate(policy.clinical_criteria.thresholds_and_measurements):
        _add(t.threshold_id or f"T-{i}", f"clinical_criteria.thresholds_and_measurements[{i}]", "clinical_threshold", t.raw_expression, t.evidence)
    for i, el in enumerate(policy.clinical_criteria.other_eligibility_requirements):
        _add(el.criterion_id or f"E-{i}", f"clinical_criteria.other_eligibility_requirements[{i}]", "clinical_criterion", el.description, el.evidence)
    for i, a in enumerate(policy.authorization.conditions):
        _add(a.condition_id or f"A-{i}", f"authorization.conditions[{i}]", "authorization_condition", a.statement, a.evidence)
    for i, dr in enumerate(policy.authorization.documentation_requirements):
        _add(dr.condition_id or f"DR-{i}", f"authorization.documentation_requirements[{i}]", "authorization_documentation", dr.statement, dr.evidence)
    for i, ex in enumerate(policy.exclusions):
        _add(ex.exclusion_id or f"EX-{i}", f"exclusions[{i}]", "exclusion", ex.description, ex.evidence)
    for i, py in enumerate(policy.payment_conditions):
        _add(py.payment_id or f"PY-{i}", f"payment_conditions[{i}]", "payment_condition", py.description, py.evidence)

    return VerificationReport(
        policy_id=policy.metadata.policy_id,
        payer_name=policy.metadata.payer_name,
        procedure_name=policy.metadata.procedure_name,
        source_document_name=policy.metadata.source_document_name,
        summary=VerificationSummary(
            total_statements=len(results),
            supported_count=len(results) if status == VerificationStatus.SUPPORTED else 0,
            partially_supported_count=len(results) if status == VerificationStatus.PARTIALLY_SUPPORTED else 0,
            contradicted_count=len(results) if status == VerificationStatus.CONTRADICTED else 0,
            insufficient_count=len(results) if status == VerificationStatus.INSUFFICIENT else 0,
            manual_review_count=len(results) if status != VerificationStatus.SUPPORTED else 0,
        ),
        results=results,
    )


def _build_pair_pipeline(
    pol_a: ExtractedPolicy,
    pol_b: ExtractedPolicy,
    ver_a: VerificationStatus | None = VerificationStatus.SUPPORTED,
    ver_b: VerificationStatus | None = VerificationStatus.SUPPORTED,
    include_graph: bool = True,
    include_rules: bool = True,
):
    normalizer = TerminologyNormalizer()
    matcher = SemanticMatcher(
        similarity_config=SimilarityConfig(use_fallback_only=True),
        normalizer=normalizer,
    )
    vr_a = _ver_report_all_supported(pol_a, ver_a) if ver_a is not None else None
    vr_b = _ver_report_all_supported(pol_b, ver_b) if ver_b is not None else None
    norm_a = normalizer.normalize_policy(pol_a, verification_report=vr_a)
    norm_b = normalizer.normalize_policy(pol_b, verification_report=vr_b)
    match_report = matcher.match_policies(norm_a, norm_b)

    graph_res = None
    rule_report = None
    if include_graph:
        ver_list = [r for r in (vr_a, vr_b) if r is not None]
        graph_res = PolicyGraphBuilder().build_graph(
            [norm_a, norm_b],
            matching_report=match_report,
            verification_reports=ver_list or None,
        )
        if include_rules:
            rule_report = PolicyRuleEngine().evaluate(
                graph_res, CaseInformation(age=45, clinical_conditions=["lumbar radiculopathy"])
            )
    return match_report, graph_res, rule_report, norm_a, norm_b


def _make_single_cov_policy(
    policy_id: str,
    stmt_text: str,
    *,
    doc: str = "synth.pdf",
    with_evidence: bool = True,
    req_strength: RequirementStrength = RequirementStrength.MANDATORY,
) -> ExtractedPolicy:
    evs = [_ev(f"EV-{policy_id}-1", stmt_text, doc)] if with_evidence else []
    return ExtractedPolicy(
        metadata=PolicyMetadata(
            policy_id=policy_id,
            payer_name=f"Synthetic Payer {policy_id}",
            payer_type=PayerJurisdiction.COMMERCIAL,
            policy_title=f"Synthetic Guideline {policy_id}",
            procedure_name="Lumbar MRI",
            source_document_name=doc,
        ),
        coverage=CoverageInformation(
            status=CoverageStatus.CONDITIONAL,
            conditions=[
                EvidencedCondition(
                    condition_id=f"{policy_id}-C1",
                    statement=stmt_text,
                    requirement_level=req_strength,
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=evs,
                )
            ],
        ),
    )


class TestContradictionDetectionModule7(unittest.TestCase):
    """Covers all 25 required synthetic scenarios for Module 7."""

    def setUp(self) -> None:
        self.detector = PolicyContradictionDetector()
        self.validator = ContradictionValidator()

    # 1. Identical policy statements
    def test_01_identical_statements_no_material_difference(self) -> None:
        stmt = "Lumbar MRI is covered after 6 weeks of conservative treatment for lumbar radiculopathy."
        pol_a = _make_single_cov_policy("SYNTH-A1", stmt)
        pol_b = _make_single_cov_policy("SYNTH-B1", stmt)
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)

        report = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertTrue(report.validation.is_valid)
        self.assertEqual(report.summary.confirmed_contradiction_count, 0)
        self.assertGreaterEqual(report.summary.non_material_difference_count, 1)
        f = report.non_material_differences[0]
        self.assertEqual(f.difference_category, DifferenceCategory.NO_MATERIAL_DIFFERENCE)
        self.assertEqual(f.severity, SeverityLevel.LOW)

    # 2. Semantically equivalent statements (synonyms + 6 weeks == 42 days)
    def test_02_semantically_equivalent_statements(self) -> None:
        pol_a = _make_single_cov_policy(
            "SYNTH-A2",
            "MRI is covered after 6 weeks of conservative treatment for HTN.",
        )
        pol_b = _make_single_cov_policy(
            "SYNTH-B2",
            "Magnetic Resonance Imaging is covered after 42 days of conservative treatment for high blood pressure.",
        )
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)
        report = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertEqual(report.summary.confirmed_contradiction_count, 0)
        self.assertTrue(
            any(f.comparison_outcome == ComparisonOutcome.NON_MATERIAL_DIFFERENCE for f in report.findings)
        )

    # 3. Coverage differences (mandatory vs permissive/conditional strength)
    def test_03_coverage_strength_difference_is_material_not_contradiction(self) -> None:
        pol_a = _make_single_cov_policy(
            "SYNTH-A3",
            "Lumbar MRI is covered after 6 weeks of conservative treatment.",
            req_strength=RequirementStrength.MANDATORY,
        )
        pol_b = _make_single_cov_policy(
            "SYNTH-B3",
            "Lumbar MRI may be considered after 6 weeks of conservative treatment.",
            req_strength=RequirementStrength.RECOMMENDED,
        )
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)
        report = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertEqual(report.summary.confirmed_contradiction_count, 0)
        self.assertGreaterEqual(report.summary.material_difference_count, 1)
        f = report.material_differences[0]
        self.assertEqual(f.difference_category, DifferenceCategory.COVERAGE_DIFFERENCE)

    # 4. Coverage versus exclusion (SUPPORTED on both sides, same context -> CONFIRMED_CONTRADICTION + CRITICAL)
    def test_04_coverage_versus_exclusion_confirmed_contradiction(self) -> None:
        stmt_cov = "Lumbar MRI is covered for lumbar radiculopathy."
        stmt_excl = "Lumbar MRI is excluded for lumbar radiculopathy."
        pol_a = _make_single_cov_policy("SYNTH-A4", stmt_cov)
        ev_excl = _ev("EV-B4-1", stmt_excl, "b4.pdf")
        pol_b = ExtractedPolicy(
            metadata=PolicyMetadata(
                policy_id="SYNTH-B4",
                payer_name="Synthetic Payer B4",
                procedure_name="Lumbar MRI",
                source_document_name="b4.pdf",
            ),
            exclusions=[
                Exclusion(
                    exclusion_id="B4-EXCL-1",
                    category="non_covered_situation",
                    description=stmt_excl,
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[ev_excl],
                )
            ],
        )
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)
        report = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertTrue(report.validation.is_valid)
        self.assertEqual(report.summary.confirmed_contradiction_count, 1)
        c = report.confirmed_contradictions[0]
        self.assertEqual(c.comparison_outcome, ComparisonOutcome.CONFIRMED_CONTRADICTION)
        self.assertEqual(c.difference_category, DifferenceCategory.EXCLUSION_DIFFERENCE)
        self.assertEqual(c.severity, SeverityLevel.CRITICAL)

    # 5 & 6. Numerical threshold differences & different operators (BMI >= 30 vs >= 35, >= 30 vs > 30)
    def test_05_and_06_threshold_value_and_operator_differences(self) -> None:
        pol_a = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="SYNTH-A5", payer_name="A5", procedure_name="Bariatric Surgery"),
            clinical_criteria=ClinicalCriteria(
                thresholds_and_measurements=[
                    ClinicalThreshold(
                        threshold_id="T-A5",
                        metric_name="BMI",
                        operator=">=",
                        value="30",
                        unit="kg/m2",
                        raw_expression="BMI >= 30 kg/m2",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[_ev("EV-A5", "BMI >= 30 kg/m2", "a5.pdf")],
                    )
                ]
            ),
        )
        pol_b = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="SYNTH-B5", payer_name="B5", procedure_name="Bariatric Surgery"),
            clinical_criteria=ClinicalCriteria(
                thresholds_and_measurements=[
                    ClinicalThreshold(
                        threshold_id="T-B5",
                        metric_name="BMI",
                        operator=">=",
                        value="35",
                        unit="kg/m2",
                        raw_expression="BMI >= 35 kg/m2",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[_ev("EV-B5", "BMI >= 35 kg/m2", "b5.pdf")],
                    )
                ]
            ),
        )
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)
        rep = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertEqual(rep.summary.confirmed_contradiction_count, 0)
        self.assertEqual(rep.summary.material_difference_count, 1)
        f = rep.material_differences[0]
        self.assertEqual(f.difference_category, DifferenceCategory.THRESHOLD_DIFFERENCE)
        self.assertEqual(f.severity, SeverityLevel.MODERATE)

        # Operator difference only (>= 30 vs > 30)
        pol_b_op = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="SYNTH-B6", payer_name="B6", procedure_name="Bariatric Surgery"),
            clinical_criteria=ClinicalCriteria(
                thresholds_and_measurements=[
                    ClinicalThreshold(
                        threshold_id="T-B6",
                        metric_name="BMI",
                        operator=">",
                        value="30",
                        unit="kg/m2",
                        raw_expression="BMI > 30 kg/m2",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[_ev("EV-B6", "BMI > 30 kg/m2", "b6.pdf")],
                    )
                ]
            ),
        )
        mr_op, gr_op, rr_op, _, _ = _build_pair_pipeline(pol_a, pol_b_op)
        rep_op = self.detector.compare_policies(matching_reports=mr_op, policy_graph=gr_op, rule_reports=rr_op)
        self.assertEqual(rep_op.summary.confirmed_contradiction_count, 0)
        self.assertEqual(rep_op.summary.material_difference_count, 1)
        self.assertEqual(rep_op.material_differences[0].difference_category, DifferenceCategory.THRESHOLD_DIFFERENCE)

    # 7. Duration differences (6 weeks vs 8 weeks -> MATERIAL_DIFFERENCE, not contradiction)
    def test_07_duration_difference_six_vs_eight_weeks(self) -> None:
        pol_a = _make_single_cov_policy("SYNTH-A7", "Lumbar MRI is covered after 6 weeks of conservative treatment.")
        pol_b = _make_single_cov_policy("SYNTH-B7", "Lumbar MRI is covered after 8 weeks of conservative treatment.")
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)
        rep = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertEqual(rep.summary.confirmed_contradiction_count, 0)
        self.assertEqual(rep.summary.material_difference_count, 1)
        self.assertEqual(rep.material_differences[0].difference_category, DifferenceCategory.DURATION_DIFFERENCE)

    # 8. Authorization differences (prior auth required vs not required -> CONFIRMED_CONTRADICTION)
    def test_08_authorization_required_vs_not_required(self) -> None:
        pol_a = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="SYNTH-A8", payer_name="A8", procedure_name="Lumbar MRI"),
            authorization=AuthorizationRequirements(
                required=AuthorizationRequiredStatus.YES,
                conditions=[
                    EvidencedCondition(
                        condition_id="A8-AUTH",
                        statement="Prior authorization is required for Lumbar MRI.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[_ev("EV-A8", "Prior authorization is required for Lumbar MRI.", "a8.pdf")],
                    )
                ],
            ),
        )
        pol_b = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="SYNTH-B8", payer_name="B8", procedure_name="Lumbar MRI"),
            authorization=AuthorizationRequirements(
                required=AuthorizationRequiredStatus.NO,
                conditions=[
                    EvidencedCondition(
                        condition_id="B8-AUTH",
                        statement="Prior authorization is not required for Lumbar MRI.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[_ev("EV-B8", "Prior authorization is not required for Lumbar MRI.", "b8.pdf")],
                    )
                ],
            ),
        )
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)
        rep = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertEqual(rep.summary.confirmed_contradiction_count, 1)
        c = rep.confirmed_contradictions[0]
        self.assertEqual(c.difference_category, DifferenceCategory.AUTHORIZATION_DIFFERENCE)
        self.assertEqual(c.severity, SeverityLevel.HIGH)

    # 9. Age eligibility differences
    def test_09_age_eligibility_difference(self) -> None:
        pol_a = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="SYNTH-A9", payer_name="A9", procedure_name="Knee MRI"),
            clinical_criteria=ClinicalCriteria(
                other_eligibility_requirements=[
                    ClinicalCriterionItem(
                        criterion_id="E-A9",
                        description="Patient age must be >= 18 years for Knee MRI.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[_ev("EV-A9", "Patient age must be >= 18 years for Knee MRI.", "a9.pdf")],
                    )
                ]
            ),
        )
        pol_b = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="SYNTH-B9", payer_name="B9", procedure_name="Knee MRI"),
            clinical_criteria=ClinicalCriteria(
                other_eligibility_requirements=[
                    ClinicalCriterionItem(
                        criterion_id="E-B9",
                        description="Patient age must be >= 21 years for Knee MRI.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[_ev("EV-B9", "Patient age must be >= 21 years for Knee MRI.", "b9.pdf")],
                    )
                ]
            ),
        )
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)
        rep = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertEqual(rep.summary.confirmed_contradiction_count, 0)
        self.assertTrue(
            any(f.difference_category == DifferenceCategory.ELIGIBILITY_DIFFERENCE for f in rep.findings)
        )

    # 10. Different clinical conditions (Hypertension vs Hypotension)
    def test_10_different_clinical_conditions_not_contradiction(self) -> None:
        pol_a = _make_single_cov_policy("SYNTH-A10", "Cardiac monitoring is covered for Hypertension management.")
        pol_b = _make_single_cov_policy("SYNTH-B10", "Cardiac monitoring is excluded for Hypotension evaluation.")
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)
        rep = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertEqual(rep.summary.confirmed_contradiction_count, 0)

    # 11. Payment frequency differences
    def test_11_payment_frequency_difference(self) -> None:
        pol_a = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="SYNTH-A11", payer_name="A11", procedure_name="MRI"),
            payment_conditions=[
                PaymentCondition(
                    payment_id="PAY-A11",
                    description="Reimbursement is limited to 1 per 12 months.",
                    frequency_limit="1 per 12 months",
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[_ev("EV-A11", "Reimbursement is limited to 1 per 12 months.", "a11.pdf")],
                )
            ],
        )
        pol_b = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="SYNTH-B11", payer_name="B11", procedure_name="MRI"),
            payment_conditions=[
                PaymentCondition(
                    payment_id="PAY-B11",
                    description="Reimbursement is limited to 2 per 12 months.",
                    frequency_limit="2 per 12 months",
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[_ev("EV-B11", "Reimbursement is limited to 2 per 12 months.", "b11.pdf")],
                )
            ],
        )
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)
        rep = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertEqual(rep.summary.confirmed_contradiction_count, 0)
        self.assertTrue(
            any(
                f.difference_category == DifferenceCategory.PAYMENT_DIFFERENCE
                and f.comparison_outcome == ComparisonOutcome.MATERIAL_DIFFERENCE
                for f in rep.findings
            )
        )

    # 12. Documentation differences
    def test_12_documentation_difference(self) -> None:
        pol_a = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="SYNTH-A12", payer_name="A12", procedure_name="Lumbar MRI"),
            authorization=AuthorizationRequirements(
                required=AuthorizationRequiredStatus.YES,
                documentation_requirements=[
                    EvidencedCondition(
                        condition_id="DR-A12",
                        statement="Authorization requires a letter of medical necessity and imaging report.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[_ev("EV-A12", "Authorization requires a letter of medical necessity and imaging report.", "a12.pdf")],
                    )
                ],
            ),
        )
        pol_b = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="SYNTH-B12", payer_name="B12", procedure_name="Lumbar MRI"),
            authorization=AuthorizationRequirements(
                required=AuthorizationRequiredStatus.YES,
                documentation_requirements=[
                    EvidencedCondition(
                        condition_id="DR-B12",
                        statement="Authorization requires clinical notes prior to MRI.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[_ev("EV-B12", "Authorization requires clinical notes prior to MRI.", "b12.pdf")],
                    )
                ],
            ),
        )
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)
        rep = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertEqual(rep.summary.confirmed_contradiction_count, 0)
        self.assertTrue(
            any(f.difference_category == DifferenceCategory.DOCUMENTATION_DIFFERENCE for f in rep.findings)
        )

    # 13. Unrelated clinical metrics sharing units (HbA1c % vs Oxygen saturation %)
    def test_13_unrelated_clinical_metrics_sharing_units_not_compared(self) -> None:
        pol_a = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="SYNTH-A13", payer_name="A13", procedure_name="Lab/O2"),
            clinical_criteria=ClinicalCriteria(
                thresholds_and_measurements=[
                    ClinicalThreshold(
                        threshold_id="T-A13",
                        metric_name="HbA1c",
                        operator="<=",
                        value="7.0",
                        unit="%",
                        raw_expression="HbA1c <= 7.0%",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[_ev("EV-A13", "HbA1c <= 7.0%", "a13.pdf")],
                    )
                ]
            ),
        )
        pol_b = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="SYNTH-B13", payer_name="B13", procedure_name="Lab/O2"),
            clinical_criteria=ClinicalCriteria(
                thresholds_and_measurements=[
                    ClinicalThreshold(
                        threshold_id="T-B13",
                        metric_name="Oxygen saturation",
                        operator=">=",
                        value="88",
                        unit="%",
                        raw_expression="Oxygen saturation >= 88%",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[_ev("EV-B13", "Oxygen saturation >= 88%", "b13.pdf")],
                    )
                ]
            ),
        )
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)
        rep = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertEqual(rep.summary.confirmed_contradiction_count, 0)
        for f in rep.findings:
            for mc in f.metric_comparisons:
                self.assertFalse(mc.same_metric and mc.numerically_equivalent)

    # 14. Different patient populations (pediatric vs adult -> never confirmed contradiction)
    def test_14_different_patient_populations_not_contradiction(self) -> None:
        pol_a = _make_single_cov_policy("SYNTH-A14", "Spinal MRI is covered for adult patients with radiculopathy.")
        pol_b = _make_single_cov_policy("SYNTH-B14", "Spinal MRI is excluded for pediatric patients without red flags.")
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)
        rep = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertEqual(rep.summary.confirmed_contradiction_count, 0)
        self.assertTrue(
            any(not f.comparison_context.population_comparable for f in rep.findings)
        )

    # 15. Conditional exceptions
    def test_15_conditional_exceptions_routed_conservatively(self) -> None:
        pol_a = _make_single_cov_policy("SYNTH-A15", "Brain MRI is not covered unless emergency stroke is suspected.")
        pol_b = _make_single_cov_policy("SYNTH-B15", "Brain MRI is covered after clinical assessment.")
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)
        rep = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertEqual(rep.summary.confirmed_contradiction_count, 0)
        self.assertTrue(
            any(f.comparison_context.exceptions_or_qualifiers_a for f in rep.findings)
        )

    # 16. Explicit negation on identical condition -> CONFIRMED_CONTRADICTION
    def test_16_explicit_negation_confirmed_contradiction(self) -> None:
        pol_a = _make_single_cov_policy("SYNTH-A16", "Lumbar MRI is covered for chronic back pain.")
        pol_b = _make_single_cov_policy("SYNTH-B16", "Lumbar MRI is not covered for chronic back pain.")
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)
        rep = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        self.assertEqual(rep.summary.confirmed_contradiction_count, 1)

    # 17–21. Missing evidence and SUPPORTED / PARTIALLY_SUPPORTED / CONTRADICTED / INSUFFICIENT verification
    def test_17_to_21_verification_integrity_and_missing_evidence(self) -> None:
        stmt_a = "Lumbar MRI is covered for lumbar radiculopathy."
        stmt_b = "Lumbar MRI is not covered for lumbar radiculopathy."

        # 17. Missing evidence
        pol_no_ev_a = _make_single_cov_policy("SYNTH-NOEV-A", stmt_a, with_evidence=False)
        pol_no_ev_b = _make_single_cov_policy("SYNTH-NOEV-B", stmt_b, with_evidence=False)
        mr_noev, gr_noev, _, _, _ = _build_pair_pipeline(pol_no_ev_a, pol_no_ev_b, ver_a=None, ver_b=None)
        rep_noev = self.detector.compare_policies(matching_reports=mr_noev, policy_graph=gr_noev)
        self.assertEqual(rep_noev.summary.confirmed_contradiction_count, 0)
        self.assertTrue(all(f.severity == SeverityLevel.UNDETERMINED for f in rep_noev.findings))
        self.assertTrue(all(f.requires_manual_review for f in rep_noev.findings))

        pol_ev_a = _make_single_cov_policy("SYNTH-VER-A", stmt_a)
        pol_ev_b = _make_single_cov_policy("SYNTH-VER-B", stmt_b)

        # 18. SUPPORTED -> CONFIRMED_CONTRADICTION
        mr_sup, gr_sup, _, _, _ = _build_pair_pipeline(pol_ev_a, pol_ev_b, VerificationStatus.SUPPORTED, VerificationStatus.SUPPORTED)
        rep_sup = self.detector.compare_policies(matching_reports=mr_sup, policy_graph=gr_sup)
        self.assertEqual(rep_sup.summary.confirmed_contradiction_count, 1)

        # 19. PARTIALLY_SUPPORTED -> REQUIRES_MANUAL_REVIEW (never CONFIRMED_CONTRADICTION)
        mr_part, gr_part, _, _, _ = _build_pair_pipeline(pol_ev_a, pol_ev_b, VerificationStatus.PARTIALLY_SUPPORTED, VerificationStatus.SUPPORTED)
        rep_part = self.detector.compare_policies(matching_reports=mr_part, policy_graph=gr_part)
        self.assertEqual(rep_part.summary.confirmed_contradiction_count, 0)
        self.assertGreaterEqual(rep_part.summary.manual_review_count, 1)
        self.assertEqual(rep_part.findings[0].comparison_outcome, ComparisonOutcome.REQUIRES_MANUAL_REVIEW)

        # 20. CONTRADICTED -> REQUIRES_MANUAL_REVIEW + UNDETERMINED
        mr_con, gr_con, _, _, _ = _build_pair_pipeline(pol_ev_a, pol_ev_b, VerificationStatus.CONTRADICTED, VerificationStatus.SUPPORTED)
        rep_con = self.detector.compare_policies(matching_reports=mr_con, policy_graph=gr_con)
        self.assertEqual(rep_con.summary.confirmed_contradiction_count, 0)
        self.assertEqual(rep_con.findings[0].comparison_outcome, ComparisonOutcome.REQUIRES_MANUAL_REVIEW)
        self.assertEqual(rep_con.findings[0].severity, SeverityLevel.UNDETERMINED)

        # 21. INSUFFICIENT -> INSUFFICIENT_INFORMATION + UNDETERMINED
        mr_ins, gr_ins, _, _, _ = _build_pair_pipeline(pol_ev_a, pol_ev_b, VerificationStatus.INSUFFICIENT, VerificationStatus.SUPPORTED)
        rep_ins = self.detector.compare_policies(matching_reports=mr_ins, policy_graph=gr_ins)
        self.assertEqual(rep_ins.summary.confirmed_contradiction_count, 0)
        self.assertEqual(rep_ins.findings[0].comparison_outcome, ComparisonOutcome.INSUFFICIENT_INFORMATION)
        self.assertEqual(rep_ins.findings[0].severity, SeverityLevel.UNDETERMINED)

    # 22. Unmatched policy statements preserved cleanly
    def test_22_unmatched_statements_preserved(self) -> None:
        pol_a = _make_single_cov_policy("SYNTH-A22", "Lumbar MRI is covered for radiculopathy.")
        pol_b = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="SYNTH-B22", payer_name="B22", procedure_name="Cardiac PET"),
            payment_conditions=[
                PaymentCondition(
                    payment_id="PAY-B22",
                    description="Out-of-network billing code G0219 applies only to oncology PET.",
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[_ev("EV-B22", "Out-of-network billing code G0219 applies only to oncology PET.", "b22.pdf")],
                )
            ],
        )
        mr, gr, _, _, _ = _build_pair_pipeline(pol_a, pol_b)
        rep = self.detector.compare_policies(matching_reports=mr, policy_graph=gr)
        self.assertGreaterEqual(rep.summary.unmatched_statement_count, 1)
        self.assertTrue(rep.unmatched_statements)

    # 23. Multiple policy comparisons & subset filtering
    def test_23_multiple_policies_and_policy_id_filtering(self) -> None:
        pol_a = _make_single_cov_policy("SYNTH-M1", "Lumbar MRI is covered for lumbar radiculopathy.")
        pol_b = _make_single_cov_policy("SYNTH-M2", "Lumbar MRI is not covered for lumbar radiculopathy.")
        pol_c = _make_single_cov_policy("SYNTH-M3", "Lumbar MRI is covered after 8 weeks of conservative treatment.")

        normalizer = TerminologyNormalizer()
        norms = [
            normalizer.normalize_policy(p, verification_report=_ver_report_all_supported(p))
            for p in (pol_a, pol_b, pol_c)
        ]
        rep_all = self.detector.compare_policies(normalized_policies=norms)
        self.assertEqual(set(rep_all.policy_ids), {"SYNTH-M1", "SYNTH-M2", "SYNTH-M3"})
        self.assertGreaterEqual(rep_all.summary.confirmed_contradiction_count, 1)

        rep_sub = self.detector.compare_policies(
            normalized_policies=norms, policy_ids=["SYNTH-M1", "SYNTH-M3"]
        )
        self.assertEqual(set(rep_sub.policy_ids), {"SYNTH-M1", "SYNTH-M3"})
        self.assertEqual(rep_sub.summary.confirmed_contradiction_count, 0)

    # 24. Incomplete graph or rule information (graph-only & matching-report-only)
    def test_24_works_with_incomplete_graph_or_rule_reports(self) -> None:
        pol_a = _make_single_cov_policy("SYNTH-I1", "Lumbar MRI is covered after 6 weeks of physical therapy.")
        pol_b = _make_single_cov_policy("SYNTH-I2", "Lumbar MRI is covered after 12 weeks of physical therapy.")
        mr, gr, _, _, _ = _build_pair_pipeline(pol_a, pol_b, include_graph=True, include_rules=False)

        # Matching-report-only (no graph, no rules)
        rep_mr_only = self.detector.compare_policies(matching_reports=mr)
        self.assertEqual(rep_mr_only.summary.material_difference_count, 1)

        # Graph-only (cross-policy graph edges without matching_reports/rule_reports)
        rep_gr_only = self.detector.compare_policies(policy_graph=gr)
        self.assertGreaterEqual(rep_gr_only.summary.total_findings, 1)

    # 25. Provenance preservation, validator rejection of bad findings, immutability, determinism
    def test_25_provenance_validator_immutability_and_determinism(self) -> None:
        pol_a = _make_single_cov_policy("SYNTH-P1", "Lumbar MRI is covered for lumbar radiculopathy.")
        pol_b = _make_single_cov_policy("SYNTH-P2", "Lumbar MRI is not covered for lumbar radiculopathy.")
        mr, gr, rr, _, _ = _build_pair_pipeline(pol_a, pol_b)

        mr_snap = copy.deepcopy(mr.model_dump(mode="json"))
        rep1 = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)
        rep2 = self.detector.compare_policies(matching_reports=mr, policy_graph=gr, rule_reports=rr)

        self.assertEqual(mr.model_dump(mode="json"), mr_snap)
        self.assertEqual(
            rep1.model_dump(mode="json", exclude={"compared_at_utc"}),
            rep2.model_dump(mode="json", exclude={"compared_at_utc"}),
        )

        f = rep1.confirmed_contradictions[0]
        self.assertTrue(f.supporting_evidence)
        self.assertIsNotNone(f.supporting_evidence[0].page_number)
        self.assertTrue(f.comparison_context.graph_node_ids_a)
        self.assertTrue(f.comparison_context.rule_ids_a)
        self.assertFalse(f.confidence_is_calibrated)
        self.assertIn("not a medical, legal, reimbursement, or coverage adjudication", rep1.disclaimer.lower())

        # ContradictionValidator rejects invalid confirmed contradiction without SUPPORTED verification
        invalid_finding = ContradictionResult(
            finding_id="BAD::1",
            source_policy_ids=["POL-X", "POL-Y"],
            policy_a_id="POL-X",
            policy_b_id="POL-Y",
            statement_a_id="S1",
            statement_b_id="S2",
            original_statement_a="X is covered",
            original_statement_b="X is excluded",
            normalized_statement_a="X is covered",
            normalized_statement_b="X is excluded",
            difference_category=DifferenceCategory.COVERAGE_DIFFERENCE,
            comparison_outcome=ComparisonOutcome.CONFIRMED_CONTRADICTION,
            classification=DifferenceClassification(
                category=DifferenceCategory.COVERAGE_DIFFERENCE,
                outcome=ComparisonOutcome.CONFIRMED_CONTRADICTION,
                reasons=["test"],
            ),
            severity=SeverityLevel.CRITICAL,
            severity_assessment=SeverityAssessment(
                severity=SeverityLevel.CRITICAL,
                explanation="test",
            ),
            explanation="test",
            verification_status_a=VerificationStatus.INSUFFICIENT,
            verification_status_b=VerificationStatus.SUPPORTED,
            supporting_evidence=[],
            comparison_context=ComparisonContext(population_comparable=False),
            metric_comparisons=[
                MetricComparisonDetail(
                    metric_name="BMI",
                    same_metric=False,
                    units_compatible=False,
                    numerically_equivalent=True,
                )
            ],
            requires_manual_review=False,
        )
        val = self.validator.validate([invalid_finding])
        self.assertFalse(val.is_valid)
        err_codes = {e.code for e in val.errors}
        self.assertIn("INCOMPARABLE_CONCEPT_CONTRADICTION", err_codes)
        self.assertIn("UNSUPPORTED_CONFIRMED_CONTRADICTION", err_codes)
        self.assertIn("UNVERIFIED_CONFIRMED_CONTRADICTION", err_codes)
        self.assertIn("INVALID_METRIC_OR_UNIT_COMPARISON", err_codes)
        self.assertIn("UNCERTAIN_FINDING_NOT_FLAGGED_FOR_REVIEW", err_codes)


if __name__ == "__main__":
    unittest.main()
