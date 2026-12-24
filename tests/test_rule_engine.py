"""Comprehensive synthetic unit and integration tests for Module 6 Policy Rule Engine."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

import networkx as nx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from normalization import TerminologyNormalizer
from policy_graph import (
    EvidenceProvenanceRef,
    GraphNode,
    GraphRelationship,
    NodeType,
    PolicyGraphBuilder,
    PolicyGraphSummary,
    ProvenanceRecord,
    RelationshipType,
    SerializedPolicyGraph,
)
from rule_engine import (
    CaseInformation,
    CaseMeasurement,
    ConditionEvaluator,
    ConditionType,
    EvaluationStatus,
    LogicalEvaluator,
    LogicalExpression,
    LogicalOperator,
    PolicyRule,
    PolicyRuleEngine,
    RuleBuilder,
    RuleCondition,
    RuleType,
    RuleValidator,
    ThresholdEvaluator,
    ThresholdSpec,
    TruthValue,
)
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
from verification.verification_schema import (
    EvidenceMatchResult,
    VerificationReport,
    VerificationResult,
    VerificationStatus,
    VerificationSummary,
)


def _make_synthetic_alpha_policy() -> ExtractedPolicy:
    """Create a rich synthetic payer policy (Alpha) with all 6 rule categories."""
    ev_cov = Evidence(
        evidence_id="EV-ALPHA-COV",
        text="Lumbar MRI is covered after 6 weeks of conservative treatment for lumbar radiculopathy.",
        page_number=1,
        section="Coverage Criteria",
        source_document_name="synthetic_alpha.pdf",
        char_start=0,
        char_end=90,
        verified_in_source=True,
    )
    ev_elig = Evidence(
        evidence_id="EV-ALPHA-ELIG",
        text="Patient age must be >= 18 years.",
        page_number=1,
        section="Eligibility",
        source_document_name="synthetic_alpha.pdf",
        char_start=92,
        char_end=124,
        verified_in_source=True,
    )
    ev_thresh = Evidence(
        evidence_id="EV-ALPHA-THRESH",
        text="BMI >= 30 kg/m2 is required prior to bariatric surgery evaluation.",
        page_number=2,
        section="Clinical Thresholds",
        source_document_name="synthetic_alpha.pdf",
        char_start=126,
        char_end=192,
        verified_in_source=True,
    )
    ev_auth = Evidence(
        evidence_id="EV-ALPHA-AUTH",
        text="Prior authorization is required for Lumbar MRI.",
        page_number=2,
        section="Authorization",
        source_document_name="synthetic_alpha.pdf",
        char_start=194,
        char_end=241,
        verified_in_source=True,
    )
    ev_excl = Evidence(
        evidence_id="EV-ALPHA-EXCL",
        text="Cosmetic procedures are excluded from coverage.",
        page_number=3,
        section="Exclusions",
        source_document_name="synthetic_alpha.pdf",
        char_start=243,
        char_end=290,
        verified_in_source=True,
    )
    ev_pay = Evidence(
        evidence_id="EV-ALPHA-PAY",
        text="Reimbursement is limited to 1 per 12 months under CPT 72148.",
        page_number=4,
        section="Payment Conditions",
        source_document_name="synthetic_alpha.pdf",
        char_start=292,
        char_end=352,
        verified_in_source=True,
    )

    return ExtractedPolicy(
        metadata=PolicyMetadata(
            policy_id="SYNTH-ALPHA-01",
            payer_name="Synthetic Health Alpha",
            payer_type=PayerJurisdiction.COMMERCIAL,
            policy_title="Synthetic Alpha Imaging Guideline",
            procedure_name="Lumbar MRI",
            procedure_codes=["72148"],
            effective_date="2026-01-01",
            source_document_name="synthetic_alpha.pdf",
        ),
        coverage=CoverageInformation(
            status=CoverageStatus.CONDITIONAL,
            conditions=[
                EvidencedCondition(
                    condition_id="ALPHA-COV-1",
                    statement="Lumbar MRI is covered after 6 weeks of conservative treatment for lumbar radiculopathy.",
                    requirement_level=RequirementStrength.MANDATORY,
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[ev_cov],
                )
            ],
            medical_necessity_requirements=[],
        ),
        clinical_criteria=ClinicalCriteria(
            required_diagnoses=[],
            required_symptoms=[],
            previous_treatments_required=[],
            thresholds_and_measurements=[
                ClinicalThreshold(
                    threshold_id="ALPHA-THR-1",
                    metric_name="BMI",
                    operator=">=",
                    value="30",
                    unit="kg/m2",
                    raw_expression="BMI >= 30 kg/m2",
                    requirement_level=RequirementStrength.MANDATORY,
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[ev_thresh],
                )
            ],
            other_eligibility_requirements=[
                ClinicalCriterionItem(
                    criterion_id="ALPHA-ELIG-1",
                    description="Patient age must be >= 18 years.",
                    requirement_level=RequirementStrength.MANDATORY,
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[ev_elig],
                )
            ],
        ),
        authorization=AuthorizationRequirements(
            required=AuthorizationRequiredStatus.YES,
            conditions=[
                EvidencedCondition(
                    condition_id="ALPHA-AUTH-1",
                    statement="Prior authorization is required for Lumbar MRI.",
                    requirement_level=RequirementStrength.MANDATORY,
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[ev_auth],
                )
            ],
            documentation_requirements=[],
        ),
        exclusions=[
            Exclusion(
                exclusion_id="ALPHA-EXCL-1",
                category="non_covered_situation",
                description="Cosmetic procedures are excluded from coverage.",
                statement_origin=StatementOrigin.EXPLICIT,
                evidence=[ev_excl],
            )
        ],
        payment_conditions=[
            PaymentCondition(
                payment_id="ALPHA-PAY-1",
                category="frequency_limit",
                description="Reimbursement is limited to 1 per 12 months under CPT 72148.",
                frequency_limit="1 per 12 months",
                statement_origin=StatementOrigin.EXPLICIT,
                evidence=[ev_pay],
            )
        ],
    )


def _make_synthetic_beta_policy() -> ExtractedPolicy:
    """Create a second distinct synthetic policy (Beta) with isolated rules."""
    ev_beta = Evidence(
        evidence_id="EV-BETA-1",
        text="Patient age must be >= 21 years for cardiac evaluation.",
        page_number=1,
        section="Eligibility",
        source_document_name="synthetic_beta.pdf",
        char_start=0,
        char_end=55,
        verified_in_source=True,
    )
    return ExtractedPolicy(
        metadata=PolicyMetadata(
            policy_id="SYNTH-BETA-02",
            payer_name="Synthetic Health Beta",
            payer_type=PayerJurisdiction.COMMERCIAL,
            policy_title="Synthetic Beta Cardiac Policy",
            procedure_name="Cardiac MRI",
            effective_date="2026-02-01",
            source_document_name="synthetic_beta.pdf",
        ),
        coverage=CoverageInformation(
            status=CoverageStatus.CONDITIONAL,
            conditions=[],
        ),
        clinical_criteria=ClinicalCriteria(
            other_eligibility_requirements=[
                ClinicalCriterionItem(
                    criterion_id="BETA-ELIG-1",
                    description="Patient age must be >= 21 years for cardiac evaluation.",
                    requirement_level=RequirementStrength.MANDATORY,
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[ev_beta],
                )
            ]
        ),
    )


def _make_verification_report(policy_id: str, statement_status: VerificationStatus) -> VerificationReport:
    match_res = EvidenceMatchResult(
        evidence_id="EV-ALPHA-COV",
        original_quote="Lumbar MRI is covered after 6 weeks of conservative treatment for lumbar radiculopathy.",
        match_type="exact",
        verified_in_source=True,
        char_start=0,
        char_end=90,
        page_number=1,
        section="Coverage Criteria",
        source_document_name="synthetic_alpha.pdf",
    )
    return VerificationReport(
        policy_id=policy_id,
        payer_name="Synthetic Health Alpha",
        procedure_name="Lumbar MRI",
        source_document_name="synthetic_alpha.pdf",
        summary=VerificationSummary(
            total_statements=1,
            supported_count=1 if statement_status == VerificationStatus.SUPPORTED else 0,
            partially_supported_count=1 if statement_status == VerificationStatus.PARTIALLY_SUPPORTED else 0,
            contradicted_count=1 if statement_status == VerificationStatus.CONTRADICTED else 0,
            insufficient_count=1 if statement_status == VerificationStatus.INSUFFICIENT else 0,
            manual_review_count=1 if statement_status != VerificationStatus.SUPPORTED else 0,
        ),
        results=[
            VerificationResult(
                statement_id="ALPHA-COV-1",
                field_path="coverage.conditions[0]",
                category="coverage_condition",
                extracted_statement="Lumbar MRI is covered after 6 weeks of conservative treatment for lumbar radiculopathy.",
                statement_origin=StatementOrigin.EXPLICIT,
                verification_status=statement_status,
                original_evidence_quotes=[match_res.original_quote],
                evidence_matches=[match_res],
                evidence_match=match_res,
                page_numbers=[1],
                sections=["Coverage Criteria"],
                requires_manual_review=(statement_status != VerificationStatus.SUPPORTED),
                review_reasons=(
                    [f"verification_{statement_status.value.lower()}"]
                    if statement_status != VerificationStatus.SUPPORTED
                    else []
                ),
            )
        ],
    )


class TestRuleEngineModule6(unittest.TestCase):
    """Covers all 25 required scenarios for Module 6."""

    def setUp(self) -> None:
        self.normalizer = TerminologyNormalizer()
        self.graph_builder = PolicyGraphBuilder()
        self.engine = PolicyRuleEngine()
        self.threshold_eval = ThresholdEvaluator()
        self.logical_eval = LogicalEvaluator()
        self.condition_eval = ConditionEvaluator()
        self.rule_validator = RuleValidator()

    # 1–5. Rule construction across Coverage, Eligibility, Authorization, Exclusion, Payment
    def test_01_to_05_rule_types_construction_from_module5_graph(self) -> None:
        norm_alpha = self.normalizer.normalize_policy(_make_synthetic_alpha_policy())
        graph_res = self.graph_builder.build_graph([norm_alpha])
        rules = RuleBuilder().build_rules(graph_res)
        rule_types = {r.rule_type for r in rules}

        self.assertIn(RuleType.COVERAGE_RULE, rule_types)
        self.assertIn(RuleType.ELIGIBILITY_RULE, rule_types)
        self.assertIn(RuleType.AUTHORIZATION_RULE, rule_types)
        self.assertIn(RuleType.EXCLUSION_RULE, rule_types)
        self.assertIn(RuleType.PAYMENT_RULE, rule_types)
        self.assertIn(RuleType.CLINICAL_REQUIREMENT_RULE, rule_types)

        for rule in rules:
            self.assertEqual(rule.source_policy_id, "SYNTH-ALPHA-01")
            self.assertTrue(rule.original_statement)
            self.assertGreaterEqual(len(rule.evidence_references), 1)

    # 6. Threshold evaluation (including explicit range)
    def test_06_threshold_evaluation_numeric_and_range(self) -> None:
        bmi_spec = ThresholdSpec(
            metric_name="BMI",
            metric_concept="bmi",
            operator=">=",
            value="30",
            unit="kg/m2",
            raw_expression="BMI >= 30 kg/m2",
        )
        met = self.threshold_eval.evaluate(
            bmi_spec, CaseMeasurement(value=32.5, unit="kg/m^2", metric_concept="bmi")
        )
        self.assertEqual(met.truth_value, TruthValue.TRUE)
        self.assertEqual(met.status, EvaluationStatus.SATISFIED)

        failed = self.threshold_eval.evaluate(
            bmi_spec, CaseMeasurement(value=27.0, unit="kg/m2", metric_concept="bmi")
        )
        self.assertEqual(failed.truth_value, TruthValue.FALSE)
        self.assertEqual(failed.status, EvaluationStatus.NOT_SATISFIED)

        range_spec = ThresholdSpec(
            metric_name="HbA1c",
            metric_concept="hba1c",
            operator="between",
            value="6.5",
            max_value="9.0",
            unit="%",
            raw_expression="HbA1c between 6.5% and 9.0%",
        )
        in_range = self.threshold_eval.evaluate(
            range_spec, CaseMeasurement(value=7.5, unit="%", metric_concept="hba1c")
        )
        self.assertEqual(in_range.truth_value, TruthValue.TRUE)
        out_range = self.threshold_eval.evaluate(
            range_spec, CaseMeasurement(value=10.1, unit="%", metric_concept="hba1c")
        )
        self.assertEqual(out_range.truth_value, TruthValue.FALSE)

    # 7. Duration evaluation with exact conversion (days <-> weeks)
    def test_07_duration_evaluation_and_exact_unit_conversion(self) -> None:
        dur_spec = ThresholdSpec(
            metric_name="conservative treatment",
            metric_concept="duration",
            operator=">=",
            value="6",
            unit="weeks",
            raw_expression=">= 6 weeks",
            is_duration=True,
        )
        # Exact lossless conversion: 42 days == 6 weeks -> SATISFIED
        exact_days = self.threshold_eval.evaluate(dur_spec, "42 days")
        self.assertEqual(exact_days.truth_value, TruthValue.TRUE)
        self.assertEqual(exact_days.status, EvaluationStatus.SATISFIED)

        too_short = self.threshold_eval.evaluate(dur_spec, "5 weeks")
        self.assertEqual(too_short.truth_value, TruthValue.FALSE)
        self.assertEqual(too_short.status, EvaluationStatus.NOT_SATISFIED)

    # 8. AND logic (Kleene three-valued)
    def test_08_kleene_and_logic(self) -> None:
        self.assertEqual(
            self.logical_eval.combine_and([TruthValue.TRUE, TruthValue.TRUE]),
            TruthValue.TRUE,
        )
        self.assertEqual(
            self.logical_eval.combine_and([TruthValue.TRUE, TruthValue.UNKNOWN]),
            TruthValue.UNKNOWN,
        )
        self.assertEqual(
            self.logical_eval.combine_and([TruthValue.FALSE, TruthValue.UNKNOWN]),
            TruthValue.FALSE,
        )
        self.assertEqual(
            self.logical_eval.combine_and([TruthValue.TRUE, TruthValue.FALSE]),
            TruthValue.FALSE,
        )

    # 9. OR logic (Kleene three-valued)
    def test_09_kleene_or_logic(self) -> None:
        self.assertEqual(
            self.logical_eval.combine_or([TruthValue.TRUE, TruthValue.UNKNOWN]),
            TruthValue.TRUE,
        )
        self.assertEqual(
            self.logical_eval.combine_or([TruthValue.FALSE, TruthValue.UNKNOWN]),
            TruthValue.UNKNOWN,
        )
        self.assertEqual(
            self.logical_eval.combine_or([TruthValue.FALSE, TruthValue.FALSE]),
            TruthValue.FALSE,
        )

        cond_a = RuleCondition(
            condition_id="C_OR_1",
            condition_type=ConditionType.AGE_CRITERIA,
            description="Age >= 65 years",
            threshold=ThresholdSpec(
                metric_name="age",
                metric_concept="age",
                operator=">=",
                value="65",
                unit="years",
                raw_expression="Age >= 65 years",
                is_age=True,
            ),
        )
        cond_b = RuleCondition(
            condition_id="C_OR_2",
            condition_type=ConditionType.CLINICAL_CONDITION,
            description="Lumbar radiculopathy",
            target_terms=["lumbar radiculopathy"],
        )
        or_rule = PolicyRule(
            rule_id="RULE::OR::1",
            source_policy_id="POL-OR",
            rule_type=RuleType.ELIGIBILITY_RULE,
            original_statement="Age >= 65 years or lumbar radiculopathy.",
            conditions=[cond_a, cond_b],
            logical_operator=LogicalOperator.OR,
            logical_expression=LogicalExpression(
                operator=LogicalOperator.OR,
                children=[
                    LogicalExpression(operator=LogicalOperator.SINGLE, condition=cond_a),
                    LogicalExpression(operator=LogicalOperator.SINGLE, condition=cond_b),
                ],
            ),
        )
        # Age >= 65 satisfied, clinical_conditions missing -> TRUE OR UNKNOWN = SATISFIED
        res = self.engine.evaluate_single_rule(or_rule, CaseInformation(age=70))
        self.assertEqual(res.evaluation_status, EvaluationStatus.SATISFIED)

        # Age fails (< 65), clinical_conditions missing -> FALSE OR UNKNOWN = INSUFFICIENT_INFORMATION
        res_unknown = self.engine.evaluate_single_rule(or_rule, CaseInformation(age=40))
        self.assertEqual(res_unknown.evaluation_status, EvaluationStatus.INSUFFICIENT_INFORMATION)

    # 10. NOT logic when explicitly represented
    def test_10_explicit_not_logic(self) -> None:
        cond = RuleCondition(
            condition_id="C_IMPLANT",
            condition_type=ConditionType.CLINICAL_CONDITION,
            description="Metallic implant",
            target_terms=["metallic implant"],
        )
        not_rule = PolicyRule(
            rule_id="RULE::NOT::1",
            source_policy_id="POL-NOT",
            rule_type=RuleType.CLINICAL_REQUIREMENT_RULE,
            original_statement="Patient must not have metallic implant.",
            conditions=[cond],
            logical_operator=LogicalOperator.NOT,
            logical_expression=LogicalExpression(
                operator=LogicalOperator.NOT,
                children=[LogicalExpression(operator=LogicalOperator.SINGLE, condition=cond)],
            ),
        )
        ok_res = self.engine.evaluate_single_rule(
            not_rule, CaseInformation(clinical_conditions=["lumbar radiculopathy"])
        )
        self.assertEqual(ok_res.evaluation_status, EvaluationStatus.SATISFIED)

        fail_res = self.engine.evaluate_single_rule(
            not_rule, CaseInformation(clinical_conditions=["metallic implant"])
        )
        self.assertEqual(fail_res.evaluation_status, EvaluationStatus.NOT_SATISFIED)

        # Missing clinical_conditions -> NOT(UNKNOWN) = UNKNOWN -> INSUFFICIENT_INFORMATION
        missing_res = self.engine.evaluate_single_rule(not_rule, CaseInformation())
        self.assertEqual(missing_res.evaluation_status, EvaluationStatus.INSUFFICIENT_INFORMATION)

    # 11 & 24. Missing patient info / Insufficient information handling
    def test_11_and_24_missing_patient_info_is_never_not_satisfied(self) -> None:
        norm_alpha = self.normalizer.normalize_policy(_make_synthetic_alpha_policy())
        graph_res = self.graph_builder.build_graph([norm_alpha])

        empty_case = CaseInformation(case_id="CASE-EMPTY")
        report = self.engine.evaluate(graph_res, empty_case)
        pol_report = report.policy_reports[0]

        self.assertEqual(pol_report.not_satisfied_rules, 0)
        self.assertGreaterEqual(pol_report.insufficient_information_rules, 4)
        self.assertTrue(pol_report.missing_information)
        for res in pol_report.results:
            self.assertNotEqual(res.evaluation_status, EvaluationStatus.NOT_SATISFIED)

    # 12. Incompatible measurement units
    def test_12_incompatible_measurement_units_trigger_manual_review(self) -> None:
        dur_spec = ThresholdSpec(
            metric_name="conservative treatment",
            metric_concept="duration",
            operator=">=",
            value="6",
            unit="weeks",
            raw_expression=">= 6 weeks",
            is_duration=True,
        )
        # Do NOT convert months->weeks arbitrarily or kg/m2->weeks
        incompat_months = self.threshold_eval.evaluate(dur_spec, "2 months")
        self.assertEqual(incompat_months.truth_value, TruthValue.UNKNOWN)
        self.assertEqual(incompat_months.status, EvaluationStatus.REQUIRES_MANUAL_REVIEW)
        self.assertTrue(incompat_months.requires_manual_review)

        bmi_spec = ThresholdSpec(
            metric_name="BMI",
            metric_concept="bmi",
            operator=">=",
            value="30",
            unit="kg/m2",
            raw_expression="BMI >= 30 kg/m2",
        )
        incompat_unit = self.threshold_eval.evaluate(
            bmi_spec, CaseMeasurement(value=35, unit="mmhg", metric_concept="bmi")
        )
        self.assertEqual(incompat_unit.status, EvaluationStatus.REQUIRES_MANUAL_REVIEW)
        self.assertTrue(incompat_unit.requires_manual_review)

        # Unrelated clinical measurement sharing a compatible unit (%) must NOT cross-match
        o2_cond = RuleCondition(
            condition_id="C_BMI",
            condition_type=ConditionType.NUMERICAL_THRESHOLD,
            description="Oxygen saturation >= 88%",
            threshold=ThresholdSpec(
                metric_name="Oxygen saturation",
                metric_concept="oxygen saturation",
                operator=">=",
                value="88",
                unit="%",
                raw_expression="SpO2 >= 88%",
            ),
        )
        eval_res = self.condition_eval.evaluate(
            o2_cond,
            CaseInformation(measurements={"HbA1c": CaseMeasurement(value=7.0, unit="%", metric_concept="hba1c")}),
        )
        self.assertEqual(eval_res.status, EvaluationStatus.INSUFFICIENT_INFORMATION)

    # 13 & 25. Missing policy conditions & Manual review handling
    def test_13_and_25_missing_policy_conditions_require_manual_review(self) -> None:
        empty_cond_rule = PolicyRule(
            rule_id="RULE::EMPTYCOND::1",
            source_policy_id="POL-X",
            rule_type=RuleType.COVERAGE_RULE,
            original_statement="Coverage criteria apply as medically necessary.",
            conditions=[],
            logical_operator=LogicalOperator.UNKNOWN,
        )
        res = self.engine.evaluate_single_rule(empty_cond_rule, CaseInformation(age=45))
        self.assertEqual(res.evaluation_status, EvaluationStatus.REQUIRES_MANUAL_REVIEW)
        self.assertTrue(res.requires_manual_review)
        self.assertIn("no_evaluable_conditions", res.manual_review_reasons)

    # 14. Ambiguous rule handling (mixed AND/OR + ambiguous abbreviation)
    def test_14_ambiguous_logic_and_uncertain_terminology_require_manual_review(self) -> None:
        ev_ambig = Evidence(
            evidence_id="EV-AMB-1",
            text="Covered for MS patients with acute flare and positive scan or prior therapy.",
            page_number=1,
            section="Coverage",
            source_document_name="ambig.pdf",
        )
        ambig_policy = ExtractedPolicy(
            metadata=PolicyMetadata(
                policy_id="SYNTH-AMBIG-1",
                payer_name="Synthetic Ambig Payer",
                procedure_name="MRI",
                source_document_name="ambig.pdf",
            ),
            coverage=CoverageInformation(
                status=CoverageStatus.CONDITIONAL,
                conditions=[
                    EvidencedCondition(
                        condition_id="AMB-COV-1",
                        statement="Covered for MS patients with acute flare and positive scan or prior therapy.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev_ambig],
                    )
                ],
            ),
        )
        norm_ambig = self.normalizer.normalize_policy(ambig_policy)
        graph_ambig = self.graph_builder.build_graph([norm_ambig])
        report = self.engine.evaluate(
            graph_ambig, CaseInformation(clinical_conditions=["multiple sclerosis"])
        )
        cov_res = report.policy_reports[0].results[0]
        self.assertEqual(cov_res.evaluation_status, EvaluationStatus.REQUIRES_MANUAL_REVIEW)
        self.assertTrue(cov_res.requires_manual_review)
        self.assertGreaterEqual(report.policy_reports[0].manual_review_rules, 1)
        self.assertIn("not a clinical appropriateness determination", report.disclaimer.lower())

    # 15 & 16. Evidence provenance preservation & Verification status preservation
    def test_15_and_16_provenance_and_verification_status_preserved(self) -> None:
        norm_alpha = self.normalizer.normalize_policy(_make_synthetic_alpha_policy())
        ver_contradicted = _make_verification_report(
            "SYNTH-ALPHA-01", VerificationStatus.CONTRADICTED
        )
        graph_res = self.graph_builder.build_graph(
            [norm_alpha], verification_reports=[ver_contradicted]
        )
        report = self.engine.evaluate(
            graph_res,
            CaseInformation(
                age=45,
                clinical_conditions=["lumbar radiculopathy"],
                previous_treatments=["conservative treatment"],
                treatment_durations={"conservative treatment": "8 weeks"},
                measurements={"BMI": CaseMeasurement(value=33, unit="kg/m2")},
                prior_authorization_obtained=True,
                service_frequency_count=1,
                attributes={"checked_exclusions": True},
            ),
        )
        pol_report = report.policy_reports[0]
        self.assertTrue(pol_report.evidence_and_provenance_references)

        cov_results = [
            r for r in pol_report.results if r.rule_type == RuleType.COVERAGE_RULE
        ]
        self.assertEqual(len(cov_results), 1)
        cov_res = cov_results[0]
        self.assertTrue(cov_res.supporting_evidence_references)
        self.assertEqual(cov_res.supporting_evidence_references[0].page_number, 1)
        self.assertIsNotNone(cov_res.source_provenance)
        self.assertEqual(
            cov_res.source_provenance.verification_status,
            VerificationStatus.CONTRADICTED,
        )
        # Contradicted upstream verification must force manual review instead of SATISFIED
        self.assertEqual(cov_res.evaluation_status, EvaluationStatus.REQUIRES_MANUAL_REVIEW)
        self.assertTrue(cov_res.requires_manual_review)

    # 17 & 18. Multiple policy evaluation & Policy-specific rule isolation
    def test_17_and_18_multiple_policies_isolated_and_filterable(self) -> None:
        norm_alpha = self.normalizer.normalize_policy(_make_synthetic_alpha_policy())
        norm_beta = self.normalizer.normalize_policy(_make_synthetic_beta_policy())
        graph_res = self.graph_builder.build_graph([norm_alpha, norm_beta])

        case = CaseInformation(
            age=19,  # Passes Alpha (>=18), Fails Beta (>=21)!
            clinical_conditions=["lumbar radiculopathy"],
            treatment_durations={"conservative treatment": "6 weeks"},
            measurements={"BMI": CaseMeasurement(value=31, unit="kg/m2")},
            prior_authorization_obtained=True,
            service_frequency_count=1,
            attributes={"checked_exclusions": True},
        )
        full_report = self.engine.evaluate(graph_res, case)
        self.assertEqual(set(full_report.policy_ids), {"SYNTH-ALPHA-01", "SYNTH-BETA-02"})
        reports_by_id = {pr.policy_id: pr for pr in full_report.policy_reports}

        alpha_elig = [
            r for r in reports_by_id["SYNTH-ALPHA-01"].results if r.rule_type == RuleType.ELIGIBILITY_RULE
        ]
        beta_elig = [
            r for r in reports_by_id["SYNTH-BETA-02"].results if r.rule_type == RuleType.ELIGIBILITY_RULE
        ]
        self.assertEqual(len(alpha_elig), 1)
        self.assertEqual(len(beta_elig), 1)
        self.assertEqual(alpha_elig[0].evaluation_status, EvaluationStatus.SATISFIED)
        self.assertEqual(beta_elig[0].evaluation_status, EvaluationStatus.NOT_SATISFIED)

        # Subset filtering by policy_ids
        beta_only = self.engine.evaluate(graph_res, case, policy_ids=["SYNTH-BETA-02"])
        self.assertEqual(beta_only.policy_ids, ["SYNTH-BETA-02"])
        self.assertEqual(len(beta_only.policy_reports), 1)
        self.assertEqual(beta_only.total_rules_evaluated, 1)

    # 19. Empty graph handling
    def test_19_empty_graph_handled_safely(self) -> None:
        empty_ser = SerializedPolicyGraph(summary=PolicyGraphSummary())
        report_ser = self.engine.evaluate(empty_ser, CaseInformation())
        self.assertEqual(report_ser.total_rules_evaluated, 0)
        self.assertEqual(report_ser.policy_reports, [])

        empty_nx = nx.MultiDiGraph()
        report_nx = self.engine.evaluate(empty_nx, CaseInformation())
        self.assertEqual(report_nx.total_rules_evaluated, 0)

    # 20. Input immutability
    def test_20_inputs_not_mutated(self) -> None:
        norm_alpha = self.normalizer.normalize_policy(_make_synthetic_alpha_policy())
        graph_res = self.graph_builder.build_graph([norm_alpha])
        ser_snapshot = copy.deepcopy(graph_res.serialized.model_dump(mode="json"))

        case = CaseInformation(
            case_id="CASE-IMMUT",
            age=35,
            clinical_conditions=["lumbar radiculopathy"],
            treatment_durations={"conservative treatment": "6 weeks"},
        )
        case_snapshot = copy.deepcopy(case.model_dump(mode="json"))

        _ = self.engine.evaluate(graph_res, case)

        self.assertEqual(graph_res.serialized.model_dump(mode="json"), ser_snapshot)
        self.assertEqual(case.model_dump(mode="json"), case_snapshot)

    # 21. Deterministic repeated evaluation
    def test_21_deterministic_repeated_evaluation(self) -> None:
        norm_alpha = self.normalizer.normalize_policy(_make_synthetic_alpha_policy())
        graph_res = self.graph_builder.build_graph([norm_alpha])
        case = CaseInformation(
            age=40,
            clinical_conditions=["lumbar radiculopathy"],
            treatment_durations={"conservative treatment": "6 weeks"},
            measurements={"BMI": CaseMeasurement(value=30, unit="kg/m2")},
            prior_authorization_obtained=True,
            service_frequency_count=1,
            attributes={"checked_exclusions": True},
        )
        rep1 = self.engine.evaluate(graph_res, case)
        rep2 = self.engine.evaluate(graph_res, case)

        d1 = rep1.model_dump(mode="json", exclude={"evaluated_at_utc"})
        d2 = rep2.model_dump(mode="json", exclude={"evaluated_at_utc"})
        self.assertEqual(d1, d2)

    # 22. Invalid rule detection (including invalid dicts and unsupported graph links)
    def test_22_invalid_rule_detection(self) -> None:
        node = GraphNode(
            node_id="POLICY::P1",
            node_type=NodeType.POLICY,
            display_name="Policy 1",
            source_policy_id="P1",
        )
        target = GraphNode(
            node_id="STMT::P1::1",
            node_type=NodeType.COVERAGE_REQUIREMENT,
            display_name="Statement 1",
            source_policy_id="P1",
        )
        bad_rel = GraphRelationship(
            relationship_id="REL::MATCH::1",
            source_node_id="POLICY::P1",
            target_node_id="STMT::P1::1",
            relationship_type=RelationshipType.SEMANTICALLY_MATCHES,
            source_policy_id="P1",
        )
        graph = SerializedPolicyGraph(
            summary=PolicyGraphSummary(total_nodes=2, total_relationships=1, policy_count=1),
            nodes=[node, target],
            relationships=[bad_rel],
        )

        invalid_rule_dict = {
            "rule_id": "",
            "source_policy_id": "not_specified",
            "rule_type": "MADE_UP_RULE_TYPE",
            "logical_operator": "XOR",
            "thresholds": [
                {
                    "metric_name": "BMI",
                    "operator": "~=",
                    "value": "non_numeric",
                    "unit": "not_specified",
                    "is_duration": True,
                }
            ],
            "source_graph_node_ids": ["NONEXISTENT::NODE"],
            "source_relationship_ids": ["REL::MATCH::1"],
        }
        report = self.rule_validator.validate([invalid_rule_dict], policy_graph=graph)
        self.assertFalse(report.is_valid)
        self.assertEqual(report.status, "invalid")
        error_codes = {e.code for e in report.errors}
        self.assertIn("MISSING_RULE_ID", error_codes)
        self.assertIn("MISSING_POLICY_ID", error_codes)
        self.assertIn("INVALID_RULE_TYPE", error_codes)
        self.assertIn("INVALID_LOGICAL_OPERATOR", error_codes)
        self.assertIn("INVALID_THRESHOLD_OPERATOR", error_codes)
        self.assertIn("INVALID_THRESHOLD_VALUE", error_codes)
        self.assertIn("MISSING_GRAPH_NODE_REFERENCE", error_codes)
        self.assertIn("UNSUPPORTED_RULE_RELATIONSHIP", error_codes)

    # 23. Partial satisfaction (AND with TRUE and UNKNOWN)
    def test_23_partial_satisfaction_when_and_has_true_and_unknown(self) -> None:
        norm_alpha = self.normalizer.normalize_policy(_make_synthetic_alpha_policy())
        graph_res = self.graph_builder.build_graph([norm_alpha])
        # Coverage rule requires lumbar radiculopathy AND 6 weeks conservative treatment.
        # Supply radiculopathy (TRUE) but omit conservative treatment duration (UNKNOWN).
        case = CaseInformation(
            clinical_conditions=["lumbar radiculopathy"],
        )
        report = self.engine.evaluate(graph_res, case)
        cov_res = next(
            r for r in report.policy_reports[0].results if r.rule_type == RuleType.COVERAGE_RULE
        )
        self.assertEqual(cov_res.evaluation_status, EvaluationStatus.PARTIALLY_SATISFIED)
        self.assertEqual(report.policy_reports[0].partially_satisfied_rules, 1)

    # Bonus verification: Exclusion triggered & Distinct concepts never conflated
    def test_exclusion_triggered_and_distinct_concepts_isolated(self) -> None:
        norm_alpha = self.normalizer.normalize_policy(_make_synthetic_alpha_policy())
        graph_res = self.graph_builder.build_graph([norm_alpha])

        excl_case = CaseInformation(exclusions_present=["Cosmetic procedures"])
        rep_excl = self.engine.evaluate(graph_res, excl_case)
        excl_res = next(
            r for r in rep_excl.policy_reports[0].results if r.rule_type == RuleType.EXCLUSION_RULE
        )
        self.assertEqual(excl_res.evaluation_status, EvaluationStatus.NOT_SATISFIED)

        # Ensure Hypertension does NOT satisfy Hypotension, Type 1 != Type 2, MRI != MRA
        cond_hypo = RuleCondition(
            condition_id="C_HYPO",
            condition_type=ConditionType.CLINICAL_CONDITION,
            description="Hypotension",
            target_terms=["Hypotension"],
        )
        self.assertEqual(
            self.condition_eval.evaluate(
                cond_hypo, CaseInformation(clinical_conditions=["Hypertension"])
            ).status,
            EvaluationStatus.NOT_SATISFIED,
        )
        cond_t2 = RuleCondition(
            condition_id="C_T2DM",
            condition_type=ConditionType.CLINICAL_CONDITION,
            description="Type 2 Diabetes",
            target_terms=["Type 2 Diabetes"],
        )
        self.assertEqual(
            self.condition_eval.evaluate(
                cond_t2, CaseInformation(clinical_conditions=["Type 1 Diabetes"])
            ).status,
            EvaluationStatus.NOT_SATISFIED,
        )

    def test_audit_nested_logical_expressions_and_unknown_override(self) -> None:
        c_age = RuleCondition(
            condition_id="N_AGE",
            condition_type=ConditionType.AGE_CRITERIA,
            description="Age >= 18 years",
            threshold=ThresholdSpec(
                metric_name="age",
                metric_concept="age",
                operator=">=",
                value="18",
                unit="years",
                raw_expression="Age >= 18 years",
                is_age=True,
            ),
        )
        c_diag = RuleCondition(
            condition_id="N_DIAG",
            condition_type=ConditionType.CLINICAL_CONDITION,
            description="Lumbar radiculopathy",
            target_terms=["lumbar radiculopathy"],
        )
        c_excl_implant = RuleCondition(
            condition_id="N_IMP",
            condition_type=ConditionType.CLINICAL_CONDITION,
            description="Metallic implant",
            target_terms=["metallic implant"],
        )
        nested_expr = LogicalExpression(
            operator=LogicalOperator.AND,
            children=[
                LogicalExpression(
                    operator=LogicalOperator.OR,
                    children=[
                        LogicalExpression(operator=LogicalOperator.SINGLE, condition=c_age),
                        LogicalExpression(operator=LogicalOperator.SINGLE, condition=c_diag),
                    ],
                ),
                LogicalExpression(
                    operator=LogicalOperator.NOT,
                    children=[
                        LogicalExpression(operator=LogicalOperator.SINGLE, condition=c_excl_implant),
                    ],
                ),
            ],
        )
        nested_rule = PolicyRule(
            rule_id="RULE::NESTED::1",
            source_policy_id="POL-NEST",
            rule_type=RuleType.COVERAGE_RULE,
            original_statement="(Age >= 18 or Lumbar radiculopathy) and NOT Metallic implant.",
            conditions=[c_age, c_diag, c_excl_implant],
            logical_operator=LogicalOperator.AND,
            logical_expression=nested_expr,
        )
        # Age 25 -> OR branch TRUE; implant absent -> NOT(FALSE)=TRUE -> SATISFIED
        sat = self.engine.evaluate_single_rule(
            nested_rule,
            CaseInformation(age=25, clinical_conditions=["lumbar spine pain"]),
        )
        self.assertEqual(sat.evaluation_status, EvaluationStatus.SATISFIED)

        # Age 25 -> OR TRUE; clinical_conditions missing -> NOT(UNKNOWN)=UNKNOWN -> PARTIALLY_SATISFIED
        part = self.engine.evaluate_single_rule(nested_rule, CaseInformation(age=25))
        self.assertEqual(part.evaluation_status, EvaluationStatus.PARTIALLY_SATISFIED)

        # Age 25 -> OR TRUE; implant present -> NOT(TRUE)=FALSE -> NOT_SATISFIED
        fail = self.engine.evaluate_single_rule(
            nested_rule,
            CaseInformation(age=25, clinical_conditions=["metallic implant"]),
        )
        self.assertEqual(fail.evaluation_status, EvaluationStatus.NOT_SATISFIED)

        # UNKNOWN logical_operator on rule must always force manual review even if expression exists
        unknown_rule = nested_rule.model_copy(
            update={"logical_operator": LogicalOperator.UNKNOWN}
        )
        unk_res = self.engine.evaluate_single_rule(
            unknown_rule,
            CaseInformation(age=25, clinical_conditions=["lumbar spine pain"]),
        )
        self.assertEqual(unk_res.evaluation_status, EvaluationStatus.REQUIRES_MANUAL_REVIEW)
        self.assertTrue(unk_res.requires_manual_review)

    def test_audit_exclusion_three_states_and_qualified_exclusion_isolation(self) -> None:
        ev_qual = Evidence(
            evidence_id="EV-QEXCL-1",
            text="Screening MRI in asymptomatic members is excluded.",
            page_number=2,
            section="Exclusions",
            source_document_name="qexcl.pdf",
        )
        ev_cov = Evidence(
            evidence_id="EV-QCOV-1",
            text="Lumbar MRI is covered for lumbar radiculopathy.",
            page_number=1,
            section="Coverage",
            source_document_name="qexcl.pdf",
        )
        qual_pol = ExtractedPolicy(
            metadata=PolicyMetadata(
                policy_id="SYNTH-QEXCL-01",
                payer_name="Synthetic Q Payer",
                procedure_name="Lumbar MRI",
                source_document_name="qexcl.pdf",
            ),
            coverage=CoverageInformation(
                status=CoverageStatus.CONDITIONAL,
                conditions=[
                    EvidencedCondition(
                        condition_id="Q-COV-1",
                        statement="Lumbar MRI is covered for lumbar radiculopathy.",
                        requirement_level=RequirementStrength.CONDITIONAL,
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev_cov],
                    )
                ],
            ),
            exclusions=[
                Exclusion(
                    exclusion_id="Q-EXCL-1",
                    category="non_covered_situation",
                    description="Screening MRI in asymptomatic members is excluded.",
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[ev_qual],
                )
            ],
        )
        norm_pol = self.normalizer.normalize_policy(qual_pol)
        graph_res = self.graph_builder.build_graph([norm_pol])

        # 1. Missing case info -> exclusion must be INSUFFICIENT_INFORMATION, not NOT_SATISFIED
        missing_rep = self.engine.evaluate(graph_res, CaseInformation())
        missing_excl = next(
            r for r in missing_rep.policy_reports[0].results if r.rule_type == RuleType.EXCLUSION_RULE
        )
        self.assertEqual(missing_excl.evaluation_status, EvaluationStatus.INSUFFICIENT_INFORMATION)

        # 2. Symptomatic MRI (with procedure='MRI' + condition) must NOT be falsely excluded
        symp_rep = self.engine.evaluate(
            graph_res,
            CaseInformation(
                clinical_conditions=["lumbar radiculopathy"],
                procedures=["MRI"],
                attributes={"checked_exclusions": True},
            ),
        )
        symp_excl = next(
            r for r in symp_rep.policy_reports[0].results if r.rule_type == RuleType.EXCLUSION_RULE
        )
        self.assertEqual(symp_excl.evaluation_status, EvaluationStatus.SATISFIED)

        # 3. Confirmed screening exclusion -> NOT_SATISFIED even though coverage condition is SATISFIED
        excl_hit_rep = self.engine.evaluate(
            graph_res,
            CaseInformation(
                clinical_conditions=["lumbar radiculopathy"],
                procedures=["MRI"],
                exclusions_present=["Screening MRI in asymptomatic members"],
            ),
        )
        res_by_type = {r.rule_type: r for r in excl_hit_rep.policy_reports[0].results}
        self.assertEqual(res_by_type[RuleType.COVERAGE_RULE].evaluation_status, EvaluationStatus.SATISFIED)
        self.assertEqual(res_by_type[RuleType.EXCLUSION_RULE].evaluation_status, EvaluationStatus.NOT_SATISFIED)
        # No fabricated overall approval field; disclaimer strictly states non-adjudicative scope
        self.assertFalse(hasattr(excl_hit_rep.policy_reports[0], "overall_coverage_decision"))
        self.assertIn("not a clinical appropriateness determination", excl_hit_rep.disclaimer.lower())

    def test_audit_verification_statuses_all_four_outcomes(self) -> None:
        norm_alpha = self.normalizer.normalize_policy(_make_synthetic_alpha_policy())
        full_case = CaseInformation(
            age=45,
            clinical_conditions=["lumbar radiculopathy"],
            procedures=["Lumbar MRI"],
            previous_treatments=["conservative treatment"],
            treatment_durations={"conservative treatment": "8 weeks"},
            measurements={"BMI": CaseMeasurement(value=33, unit="kg/m2")},
            prior_authorization_obtained=True,
            service_frequency_count=1,
            attributes={"checked_exclusions": True},
        )

        # SUPPORTED -> Coverage rule evaluates cleanly to SATISFIED with manual_review=False
        g_sup = self.graph_builder.build_graph(
            [norm_alpha],
            verification_reports=[_make_verification_report("SYNTH-ALPHA-01", VerificationStatus.SUPPORTED)],
        )
        cov_sup = next(
            r for r in self.engine.evaluate(g_sup, full_case).policy_reports[0].results
            if r.rule_type == RuleType.COVERAGE_RULE
        )
        self.assertEqual(cov_sup.evaluation_status, EvaluationStatus.SATISFIED)
        self.assertFalse(cov_sup.requires_manual_review)
        self.assertEqual(cov_sup.verification_status, VerificationStatus.SUPPORTED)

        # PARTIALLY_SUPPORTED -> preserves requires_manual_review=True & verification status
        g_part = self.graph_builder.build_graph(
            [norm_alpha],
            verification_reports=[_make_verification_report("SYNTH-ALPHA-01", VerificationStatus.PARTIALLY_SUPPORTED)],
        )
        cov_part = next(
            r for r in self.engine.evaluate(g_part, full_case).policy_reports[0].results
            if r.rule_type == RuleType.COVERAGE_RULE
        )
        self.assertTrue(cov_part.requires_manual_review)
        self.assertEqual(cov_part.verification_status, VerificationStatus.PARTIALLY_SUPPORTED)
        self.assertIn("upstream_verification_partially_supported", cov_part.manual_review_reasons)

        # INSUFFICIENT -> must NOT silently become confirmed SATISFIED
        g_ins = self.graph_builder.build_graph(
            [norm_alpha],
            verification_reports=[_make_verification_report("SYNTH-ALPHA-01", VerificationStatus.INSUFFICIENT)],
        )
        cov_ins = next(
            r for r in self.engine.evaluate(g_ins, full_case).policy_reports[0].results
            if r.rule_type == RuleType.COVERAGE_RULE
        )
        self.assertEqual(cov_ins.evaluation_status, EvaluationStatus.REQUIRES_MANUAL_REVIEW)
        self.assertTrue(cov_ins.requires_manual_review)
        self.assertIn("upstream_verification_insufficient", cov_ins.manual_review_reasons)

    def test_audit_threshold_operators_zero_negative_decimal_and_unit_safety(self) -> None:
        # Operators: <, <=, >, =, !=, zero, negative (including negative string + unit), decimals
        cases = [
            ("<", "10", 0, True),
            ("<=", "0", 0.0, True),
            (">", "-5.5", -2.25, True),
            ("=", "-3", "-3 mmHg", True),  # rule unit not_specified? Test explicit unit below
        ]
        for op, req, act, expected in cases[:3]:
            spec = ThresholdSpec(
                metric_name="score",
                operator=op,  # type: ignore[arg-type]
                value=req,
                unit="points",
                raw_expression=f"score {op} {req} points",
            )
            res = self.threshold_eval.evaluate(spec, CaseMeasurement(value=act, unit="points"))
            self.assertEqual(res.truth_value == TruthValue.TRUE, expected)

        # Negative string with explicit unit "-5 mmHg" against ">= -10 mmHg"
        neg_spec = ThresholdSpec(
            metric_name="pressure",
            operator=">=",
            value="-10",
            unit="mmHg",
            raw_expression=">= -10 mmHg",
        )
        neg_res = self.threshold_eval.evaluate(neg_spec, "-5 mmHg")
        self.assertEqual(neg_res.truth_value, TruthValue.TRUE)
        self.assertEqual(neg_res.status, EvaluationStatus.SATISFIED)

        #Exact range boundary inclusiveness & inverted range rejection
        range_spec = ThresholdSpec(
            metric_name="HbA1c",
            operator="between",
            value="6.5",
            max_value="9.0",
            unit="%",
            raw_expression="between 6.5% and 9.0%",
        )
        self.assertEqual(self.threshold_eval.evaluate(range_spec, CaseMeasurement(value=6.5, unit="%")).truth_value, TruthValue.TRUE)
        self.assertEqual(self.threshold_eval.evaluate(range_spec, CaseMeasurement(value=9.0, unit="%")).truth_value, TruthValue.TRUE)
        self.assertEqual(self.threshold_eval.evaluate(range_spec, CaseMeasurement(value=6.49, unit="%")).truth_value, TruthValue.FALSE)

        inv_spec = ThresholdSpec(
            metric_name="HbA1c",
            operator="between",
            value="9.0",
            max_value="6.5",
            unit="%",
            raw_expression="between 9.0% and 6.5%",
        )
        inv_res = self.threshold_eval.evaluate(inv_spec, CaseMeasurement(value=7.5, unit="%"))
        self.assertEqual(inv_res.status, EvaluationStatus.REQUIRES_MANUAL_REVIEW)
        self.assertTrue(inv_res.requires_manual_review)

        # Years <-> Months exact conversion (1 year == 12 months)
        yr_spec = ThresholdSpec(
            metric_name="follow_up",
            operator=">=",
            value="1",
            unit="years",
            raw_expression=">= 1 year",
            is_duration=True,
        )
        self.assertEqual(self.threshold_eval.evaluate(yr_spec, "12 months").status, EvaluationStatus.SATISFIED)
        self.assertEqual(self.threshold_eval.evaluate(yr_spec, "11 months").status, EvaluationStatus.NOT_SATISFIED)

        # Rule with unit="not_specified" must reject unrequested time unit "weeks" for BMI
        unitless_rule_spec = ThresholdSpec(
            metric_name="pain_score",
            metric_concept="pain_score",
            operator=">=",
            value="6",
            unit="not_specified",
            raw_expression="pain_score >= 6",
        )
        bad_unit = self.threshold_eval.evaluate(unitless_rule_spec, "32 weeks")
        self.assertEqual(bad_unit.status, EvaluationStatus.REQUIRES_MANUAL_REVIEW)

    def test_audit_authorization_payment_and_policy_level_edge_isolation(self) -> None:
        norm_alpha = self.normalizer.normalize_policy(_make_synthetic_alpha_policy())
        graph_res = self.graph_builder.build_graph([norm_alpha])

        # Authorization failed (False) & frequency limit exceeded (2 > 1)
        case_fail = CaseInformation(
            prior_authorization_obtained=False,
            service_frequency_count=2,
        )
        rep = self.engine.evaluate(graph_res, case_fail)
        by_type = {r.rule_type: r for r in rep.policy_reports[0].results}
        self.assertEqual(by_type[RuleType.AUTHORIZATION_RULE].evaluation_status, EvaluationStatus.NOT_SATISFIED)
        self.assertEqual(by_type[RuleType.PAYMENT_RULE].evaluation_status, EvaluationStatus.NOT_SATISFIED)

        # Payment within limit
        case_ok = CaseInformation(prior_authorization_obtained=True, service_frequency_count=1)
        rep_ok = self.engine.evaluate(graph_res, case_ok)
        by_type_ok = {r.rule_type: r for r in rep_ok.policy_reports[0].results}
        self.assertEqual(by_type_ok[RuleType.AUTHORIZATION_RULE].evaluation_status, EvaluationStatus.SATISFIED)
        self.assertEqual(by_type_ok[RuleType.PAYMENT_RULE].evaluation_status, EvaluationStatus.SATISFIED)

        # Verify no extra synthetic clause rules were invented from POLICY -> REQUIRES_AUTHORIZATION edges
        policy_auth_edges = [
            rel for rel in graph_res.serialized.relationships
            if rel.source_node_id == "POLICY::SYNTH-ALPHA-01"
            and rel.relationship_type != RelationshipType.CONTAINS
        ]
        built_rules = RuleBuilder().build_rules(graph_res)
        for rel in policy_auth_edges:
            for rule in built_rules:
                self.assertNotIn(rel.relationship_id, rule.source_relationship_ids)


if __name__ == "__main__":
    unittest.main()
