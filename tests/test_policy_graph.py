"""Comprehensive automated tests for Module 5 Policy Reasoning Graph."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

import networkx as nx
from pydantic import ValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from normalization import TerminologyNormalizer
from policy_graph import (
    GraphConstructor,
    GraphNode,
    GraphQuery,
    GraphRelationship,
    GraphValidator,
    NodeType,
    PolicyGraphBuilder,
    ProvenanceManager,
    RelationshipType,
    SerializedPolicyGraph,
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
from semantic_matching import MatchClassification, SemanticMatcher, SimilarityConfig
from verification.verification_schema import (
    EvidenceMatchResult,
    VerificationReport,
    VerificationResult,
    VerificationStatus,
    VerificationSummary,
)


def _make_synthetic_policy_a() -> ExtractedPolicy:
    ev_cov = Evidence(
        evidence_id="EV-A1",
        text="Lumbar Spine MRI is covered after 6 weeks of conservative treatment for HTN or MI history.",
        page_number=1,
        section="Coverage",
        source_document_name="synthetic_a.pdf",
        char_start=10,
        char_end=98,
        verified_in_source=True,
    )
    ev_excl = Evidence(
        evidence_id="EV-A2",
        text="Screening MRI in asymptomatic members is excluded.",
        page_number=2,
        section="Exclusions",
        source_document_name="synthetic_a.pdf",
        verified_in_source=True,
    )
    ev_auth = Evidence(
        evidence_id="EV-A3",
        text="PA is required prior to elective MRI.",
        page_number=3,
        section="Authorization",
        source_document_name="synthetic_a.pdf",
        verified_in_source=True,
    )
    return ExtractedPolicy(
        metadata=PolicyMetadata(
            policy_id="SYNTH-POL-A",
            payer_name="Synthetic Payer Alpha",
            payer_type=PayerJurisdiction.COMMERCIAL,
            policy_title="Synthetic Alpha Lumbar MRI Guideline",
            procedure_name="Lumbar Spine MRI",
            procedure_codes=["72148"],
            effective_date="2026-01-01",
            source_document_name="synthetic_a.pdf",
        ),
        coverage=CoverageInformation(
            status=CoverageStatus.CONDITIONAL,
            conditions=[
                EvidencedCondition(
                    condition_id="A-COV-1",
                    statement="Lumbar Spine MRI is covered after 6 weeks of conservative treatment for HTN or MI history.",
                    requirement_level=RequirementStrength.CONDITIONAL,
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[ev_cov],
                )
            ],
            evidence=[ev_cov],
        ),
        clinical_criteria=ClinicalCriteria(
            required_diagnoses=[
                ClinicalCriterionItem(
                    criterion_id="A-DIAG-1",
                    description="Documented HTN and Lumbar Radiculopathy.",
                    code_hints=["I10", "M54.16"],
                    requirement_level=RequirementStrength.MANDATORY,
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[ev_cov],
                )
            ],
            previous_treatments_required=[
                ClinicalCriterionItem(
                    criterion_id="A-TX-1",
                    description="NSAID therapy for 6 weeks.",
                    requirement_level=RequirementStrength.MANDATORY,
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[ev_cov],
                )
            ],
            thresholds_and_measurements=[
                ClinicalThreshold(
                    threshold_id="A-THR-1",
                    metric_name="pain_vas",
                    operator=">=",
                    value="6",
                    unit="points",
                    raw_expression=">= 6 points",
                    requirement_level=RequirementStrength.MANDATORY,
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[ev_cov],
                )
            ],
        ),
        authorization=AuthorizationRequirements(
            required=AuthorizationRequiredStatus.YES,
            conditions=[
                EvidencedCondition(
                    condition_id="A-AUTH-1",
                    statement="PA is required prior to elective MRI.",
                    requirement_level=RequirementStrength.MANDATORY,
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[ev_auth],
                )
            ],
        ),
        exclusions=[
            Exclusion(
                exclusion_id="A-EXCL-1",
                category="non_covered_situation",
                description="Screening MRI in asymptomatic members is excluded.",
                statement_origin=StatementOrigin.EXPLICIT,
                evidence=[ev_excl],
            )
        ],
        payment_conditions=[
            PaymentCondition(
                payment_id="A-PAY-1",
                category="frequency_limit",
                description="Limited to 1 MRI per 12 months.",
                frequency_limit="1 per 12 months",
                statement_origin=StatementOrigin.EXPLICIT,
                evidence=[ev_cov],
            )
        ],
    )


def _make_synthetic_policy_b() -> ExtractedPolicy:
    ev_cov = Evidence(
        evidence_id="EV-B1",
        text="Lumbar Spine Magnetic Resonance Imaging is covered following 6 weeks of non-surgical management for high blood pressure or heart attack history.",
        page_number=1,
        section="Coverage Criteria",
        source_document_name="synthetic_b.pdf",
        verified_in_source=True,
    )
    ev_dur = Evidence(
        evidence_id="EV-B2",
        text="MRI is covered after 12 weeks of conservative treatment for T1DM patients.",
        page_number=2,
        section="Duration Rules",
        source_document_name="synthetic_b.pdf",
        verified_in_source=True,
    )
    return ExtractedPolicy(
        metadata=PolicyMetadata(
            policy_id="SYNTH-POL-B",
            payer_name="Synthetic Payer Beta",
            payer_type=PayerJurisdiction.COMMERCIAL,
            policy_title="Synthetic Beta Lumbar MRI Guideline",
            procedure_name="Lumbar Spine Magnetic Resonance Imaging",
            procedure_codes=["72148"],
            effective_date="2026-01-01",
            source_document_name="synthetic_b.pdf",
        ),
        coverage=CoverageInformation(
            status=CoverageStatus.CONDITIONAL,
            conditions=[
                EvidencedCondition(
                    condition_id="B-COV-1",
                    statement="Lumbar Spine Magnetic Resonance Imaging is covered following 6 weeks of non-surgical management for high blood pressure or heart attack history.",
                    requirement_level=RequirementStrength.CONDITIONAL,
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[ev_cov],
                ),
                EvidencedCondition(
                    condition_id="B-COV-2",
                    statement="MRI is covered after 12 weeks of conservative treatment.",
                    requirement_level=RequirementStrength.CONDITIONAL,
                    statement_origin=StatementOrigin.EXPLICIT,
                    evidence=[ev_dur],
                ),
            ],
            evidence=[ev_cov],
        ),
    )


def _make_verification_report_a(policy_a: ExtractedPolicy) -> VerificationReport:
    ev = policy_a.coverage.conditions[0].evidence[0]
    match_res = EvidenceMatchResult(
        evidence_id=ev.evidence_id,
        original_quote=ev.text,
        match_type="exact",
        verified_in_source=True,
        char_start=ev.char_start,
        char_end=ev.char_end,
        page_number=ev.page_number,
        section=ev.section,
        source_document_name=ev.source_document_name,
    )
    return VerificationReport(
        policy_id="SYNTH-POL-A",
        payer_name="Synthetic Payer Alpha",
        procedure_name="Lumbar Spine MRI",
        source_document_name="synthetic_a.pdf",
        summary=VerificationSummary(total_statements=1, supported_count=1, exact_evidence_matches=1),
        results=[
            VerificationResult(
                statement_id="A-COV-1",
                field_path="coverage.conditions[0]",
                category="coverage_condition",
                extracted_statement=policy_a.coverage.conditions[0].statement,
                statement_origin=StatementOrigin.EXPLICIT,
                verification_status=VerificationStatus.SUPPORTED,
                original_evidence_quotes=[ev.text],
                evidence_matches=[match_res],
                evidence_match=match_res,
                page_numbers=[1],
                sections=["Coverage"],
                confidence_score=0.95,
                requires_manual_review=False,
            )
        ],
    )


class TestPolicyReasoningGraph(unittest.TestCase):
    def setUp(self) -> None:
        self.normalizer = TerminologyNormalizer()
        self.matcher = SemanticMatcher(
            similarity_config=SimilarityConfig(use_fallback_only=True),
            normalizer=self.normalizer,
        )
        self.builder = PolicyGraphBuilder()

    def test_1_to_8_and_11_single_policy_nodes_relationships_and_provenance(self) -> None:
        pol_a = _make_synthetic_policy_a()
        ver_a = _make_verification_report_a(pol_a)
        norm_a = self.normalizer.normalize_policy(pol_a, verification_report=ver_a)

        build_res = self.builder.build_graph(norm_a)
        self.assertTrue(build_res.validation.is_valid)
        self.assertIsInstance(build_res.graph, nx.MultiDiGraph)

        q = build_res.query()

        # 1. Policy node
        policy_nodes = q.query_nodes(node_type=NodeType.POLICY)
        self.assertEqual(len(policy_nodes), 1)
        self.assertEqual(policy_nodes[0].source_policy_id, "SYNTH-POL-A")

        # 2. Clinical condition nodes + 8. Module 3 concept IDs preserved
        cond_nodes = q.get_clinical_conditions("SYNTH-POL-A")
        cond_ids = {c.concept_id for c in cond_nodes}
        self.assertIn("PGS:COND:HYPERTENSION", cond_ids)
        self.assertIn("PGS:COND:MYOCARDIAL_INFARCTION", cond_ids)

        # 3. Procedure nodes
        proc_nodes = q.query_nodes(node_type=NodeType.PROCEDURE)
        self.assertTrue(any(p.concept_id == "PGS:PROC:MRI" for p in proc_nodes))

        # 4. Coverage requirement nodes
        cov_nodes = q.get_coverage_requirements("SYNTH-POL-A")
        self.assertEqual(len(cov_nodes), 1)
        self.assertEqual(cov_nodes[0].verification_status, VerificationStatus.SUPPORTED)

        # 5. Exclusion nodes
        excl_nodes = q.get_exclusions("SYNTH-POL-A")
        self.assertEqual(len(excl_nodes), 1)

        # 6. Evidence nodes
        ev_nodes = q.query_nodes(node_type=NodeType.EVIDENCE, policy_id="SYNTH-POL-A")
        self.assertGreaterEqual(len(ev_nodes), 3)

        # 7. Relationships: CONTAINS, APPLIES_TO, COVERS, EXCLUDES, REQUIRES, REQUIRES_AUTHORIZATION,
        #    HAS_DURATION, HAS_THRESHOLD, TREATS, SUPPORTED_BY, VERIFIED_BY
        rel_types = {r.relationship_type for r in q.query_relationships()}
        for expected in (
            RelationshipType.CONTAINS,
            RelationshipType.APPLIES_TO,
            RelationshipType.COVERS,
            RelationshipType.EXCLUDES,
            RelationshipType.REQUIRES,
            RelationshipType.REQUIRES_AUTHORIZATION,
            RelationshipType.HAS_DURATION,
            RelationshipType.HAS_THRESHOLD,
            RelationshipType.TREATS,
            RelationshipType.SUPPORTED_BY,
            RelationshipType.VERIFIED_BY,
        ):
            self.assertIn(expected, rel_types)

        # 11 & 21. Provenance preservation and retrieval
        cov_node_id = cov_nodes[0].node_id
        prov = ProvenanceManager.get_node_provenance(build_res.graph, cov_node_id)
        self.assertIsNotNone(prov)
        assert prov is not None
        self.assertEqual(prov.policy_id, "SYNTH-POL-A")
        self.assertEqual(prov.verification_status, VerificationStatus.SUPPORTED)
        self.assertEqual(prov.evidence_refs[0].page_number, 1)
        self.assertEqual(prov.evidence_refs[0].section, "Coverage")
        self.assertEqual(len(q.get_supporting_evidence(cov_node_id)), 1)

    def test_9_distinct_medical_concepts_not_merged(self) -> None:
        ev = Evidence(text="Synthetic quote.", page_number=1, section="Coverage")
        pol = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="DIST-1", procedure_name="Cervical Spine MRI"),
            coverage=CoverageInformation(
                status=CoverageStatus.CONDITIONAL,
                conditions=[
                    EvidencedCondition(
                        condition_id="D-1",
                        statement="MRA and MRI for HTN vs Hypotension and T1DM vs T2DM.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev],
                    )
                ],
            ),
        )
        norm = self.normalizer.normalize_policy(pol)
        res = self.builder.build_graph(norm)
        q = res.query()

        proc_concepts = {n.concept_id for n in q.query_nodes(node_type=NodeType.PROCEDURE) if n.concept_id}
        cond_concepts = {
            n.concept_id for n in q.query_nodes(node_type=NodeType.CLINICAL_CONDITION) if n.concept_id
        }
        self.assertIn("PGS:PROC:MRI", proc_concepts)
        self.assertIn("PGS:PROC:MRA", proc_concepts)
        self.assertIn("PGS:COND:HYPERTENSION", cond_concepts)
        self.assertIn("PGS:COND:HYPOTENSION", cond_concepts)
        self.assertIn("PGS:COND:T1DM", cond_concepts)
        self.assertIn("PGS:COND:T2DM", cond_concepts)
        # Distinct anatomical procedure node for Cervical Spine MRI
        self.assertTrue(
            any("Cervical Spine" in p.display_name for p in q.query_nodes(node_type=NodeType.PROCEDURE))
        )

    def test_10_ambiguous_terminology_preserved_and_flagged(self) -> None:
        ev = Evidence(text="MS must be documented.", page_number=1, section="Criteria")
        pol = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="AMB-1", procedure_name="MRI"),
            coverage=CoverageInformation(
                status=CoverageStatus.CONDITIONAL,
                conditions=[
                    EvidencedCondition(
                        condition_id="AMB-C1",
                        statement="MS must be documented prior to MRI.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev],
                    )
                ],
            ),
        )
        norm = self.normalizer.normalize_policy(pol)
        res = self.builder.build_graph(norm)
        q = res.query()

        uncertain_nodes = [
            n for n in q.query_nodes() if n.attributes.get("uncertain") is True
        ]
        self.assertEqual(len(uncertain_nodes), 1)
        self.assertEqual(uncertain_nodes[0].display_name, "MS")
        self.assertIsNone(uncertain_nodes[0].concept_id)
        self.assertTrue(uncertain_nodes[0].requires_manual_review)
        self.assertIn("Multiple Sclerosis", uncertain_nodes[0].attributes["candidate_meanings"])

    def test_12_to_15_and_20_and_25_multi_policy_matching_and_queries(self) -> None:
        pol_a = _make_synthetic_policy_a()
        pol_b = _make_synthetic_policy_b()
        ver_a = _make_verification_report_a(pol_a)
        norm_a = self.normalizer.normalize_policy(pol_a, verification_report=ver_a)
        norm_b = self.normalizer.normalize_policy(pol_b)

        matching_report = self.matcher.match_policies(norm_a, norm_b, include_non_equivalent=True)

        build_res = self.builder.build_graph(
            normalized_policies=[norm_a, norm_b],
            matching_report=matching_report,
        )
        self.assertTrue(build_res.validation.is_valid)
        q = build_res.query()

        # Policies connected to Hypertension (HTN in Policy A + high blood pressure in Policy B!)
        htn_policies = q.get_policies_for_concept("PGS:COND:HYPERTENSION")
        self.assertEqual({p.source_policy_id for p in htn_policies}, {"SYNTH-POL-A", "SYNTH-POL-B"})

        # Semantically equivalent relationship between A-COV-1 and B-COV-1
        sem_edges = q.find_semantically_equivalent_requirements()
        self.assertGreaterEqual(len(sem_edges), 1)
        self.assertEqual(sem_edges[0].attributes["match_classification"], "SEMANTICALLY_EQUIVALENT")

        # Partial match relationship preserved with differences (6 weeks vs 12 weeks)
        partial_edges = q.find_partially_matching_requirements()
        self.assertGreaterEqual(len(partial_edges), 1)

        # Policy differences query
        diffs = q.get_policy_differences("SYNTH-POL-A", "SYNTH-POL-B")
        self.assertGreater(len(diffs), 0)

        # Unsupported equivalence prevention: ambiguous or non-equivalent never becomes SEMANTICALLY_MATCHES
        amb_a = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="U-A", procedure_name="MRI"),
            coverage=CoverageInformation(
                status=CoverageStatus.CONDITIONAL,
                conditions=[
                    EvidencedCondition(
                        condition_id="UC-1",
                        statement="MS required for MRI.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[Evidence(text="MS required for MRI.", page_number=1, section="S1")],
                    )
                ],
            ),
        )
        amb_b = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="U-B", procedure_name="MRI"),
            coverage=CoverageInformation(
                status=CoverageStatus.CONDITIONAL,
                conditions=[
                    EvidencedCondition(
                        condition_id="UC-2",
                        statement="Multiple Sclerosis required for MRI.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[Evidence(text="Multiple Sclerosis required for MRI.", page_number=1, section="S1")],
                    )
                ],
            ),
        )
        na = self.normalizer.normalize_policy(amb_a)
        nb = self.normalizer.normalize_policy(amb_b)
        m_amb = self.matcher.match_policies(na, nb)
        amb_graph = self.builder.build_graph([na, nb], matching_report=m_amb)
        self.assertEqual(amb_graph.query().find_semantically_equivalent_requirements(), [])
        self.assertEqual(amb_graph.query().find_related_non_equivalent_requirements(), [])
        unresolved_edges = amb_graph.query().find_unresolved_matches()
        self.assertGreaterEqual(len(unresolved_edges), 1)
        self.assertTrue(unresolved_edges[0].requires_manual_review)

    def test_16_to_19_validator_catches_duplicates_dangling_and_invalid_edges(self) -> None:
        validator = GraphValidator()
        n_pol = GraphNode(
            node_id="POLICY::P1",
            node_type=NodeType.POLICY,
            display_name="Policy 1",
            source_policy_id="P1",
        )
        n_stmt = GraphNode(
            node_id="STMT::P2::S1",
            node_type=NodeType.COVERAGE_REQUIREMENT,
            display_name="Uncertain stmt",
            source_policy_id="P2",
            requires_manual_review=True,
        )
        n_ev = GraphNode(
            node_id="EVIDENCE::P1::1",
            node_type=NodeType.EVIDENCE,
            display_name="Quote",
            source_policy_id="P1",
            attributes={"quote": "Quote"},
        )

        # Duplicate node ID, duplicate relationship ID, self-loop, missing node ref,
        # bad ownership, unsupported SEMANTICALLY_MATCHES, unflagged VERIFIED_BY
        bad_rels = [
            GraphRelationship(
                relationship_id="REL::DUP",
                source_node_id="POLICY::P1",
                target_node_id="STMT::P2::S1",
                relationship_type=RelationshipType.CONTAINS,
                source_policy_id="P1",
            ),
            GraphRelationship(
                relationship_id="REL::DUP",
                source_node_id="POLICY::P1",
                target_node_id="POLICY::P1",
                relationship_type=RelationshipType.RELATED_TO,
            ),
            GraphRelationship(
                relationship_id="REL::MISSING",
                source_node_id="STMT::P2::S1",
                target_node_id="NONEXISTENT",
                relationship_type=RelationshipType.SUPPORTED_BY,
            ),
            GraphRelationship(
                relationship_id="REL::BAD_EQ",
                source_node_id="STMT::P2::S1",
                target_node_id="EVIDENCE::P1::1",
                relationship_type=RelationshipType.SEMANTICALLY_MATCHES,
            ),
            GraphRelationship(
                relationship_id="REL::BAD_VER",
                source_node_id="STMT::P2::S1",
                target_node_id="EVIDENCE::P1::1",
                relationship_type=RelationshipType.VERIFIED_BY,
                requires_manual_review=False,
            ),
        ]

        report = validator.validate_elements(
            nodes=[n_pol, n_pol, n_stmt, n_ev],
            relationships=bad_rels,
        )
        self.assertFalse(report.is_valid)
        self.assertEqual(report.status, "invalid")
        codes = {e.code for e in report.errors}
        self.assertIn("DUPLICATE_NODE_ID", codes)
        self.assertIn("DUPLICATE_RELATIONSHIP_ID", codes)
        self.assertIn("SELF_REFERENCING_RELATIONSHIP", codes)
        self.assertIn("MISSING_NODE_REFERENCE", codes)
        self.assertIn("INVALID_POLICY_OWNERSHIP", codes)
        self.assertIn("UNSUPPORTED_EQUIVALENCE", codes)
        self.assertIn("UNCERTAIN_NODE_AS_EQUIVALENT", codes)
        self.assertIn("UNCERTAIN_VERIFICATION_UNFLAGGED", codes)

    def test_22_and_23_json_serialization_reconstruction_and_incremental_updates(self) -> None:
        pol_a = _make_synthetic_policy_a()
        pol_b = _make_synthetic_policy_b()
        norm_a = self.normalizer.normalize_policy(pol_a)
        norm_b = self.normalizer.normalize_policy(pol_b)

        constructor = GraphConstructor()
        constructor.add_policy(norm_a)
        count_after_a = constructor.graph.number_of_nodes()

        # Re-adding the same policy should not duplicate nodes or relationships
        constructor.add_policy(norm_a)
        self.assertEqual(constructor.graph.number_of_nodes(), count_after_a)

        # Incremental addition of second policy + matching report
        constructor.add_policy(norm_b)
        self.assertGreater(constructor.graph.number_of_nodes(), count_after_a)

        matching_report = self.matcher.match_policies(norm_a, norm_b)
        constructor.add_matching_report(matching_report)

        raw_json = constructor.to_json()
        nodes_list, rels_list = constructor.export_nodes_and_relationships()
        self.assertGreater(len(nodes_list), 0)
        self.assertGreater(len(rels_list), 0)

        reconstructed = GraphConstructor.from_json(raw_json)
        self.assertEqual(
            reconstructed.graph.number_of_nodes(),
            constructor.graph.number_of_nodes(),
        )
        self.assertEqual(
            reconstructed.graph.number_of_edges(),
            constructor.graph.number_of_edges(),
        )
        self.assertTrue(reconstructed.validate().is_valid)
        # Re-exporting serialized graph preserves structure
        parsed = SerializedPolicyGraph.model_validate(json.loads(raw_json))
        self.assertEqual(parsed.summary.policy_count, 2)

    def test_24_input_immutability(self) -> None:
        pol_a = _make_synthetic_policy_a()
        pol_b = _make_synthetic_policy_b()
        ver_a = _make_verification_report_a(pol_a)
        norm_a = self.normalizer.normalize_policy(pol_a, verification_report=ver_a)
        norm_b = self.normalizer.normalize_policy(pol_b)
        match_rep = self.matcher.match_policies(norm_a, norm_b)

        snap_a = norm_a.model_dump_json()
        snap_b = norm_b.model_dump_json()
        snap_ver = ver_a.model_dump_json()
        snap_match = match_rep.model_dump_json()

        res = self.builder.build_graph(
            [norm_a, norm_b],
            matching_report=match_rep,
            verification_reports=[ver_a],
        )
        # Mutate graph node attribute to verify caller objects stay isolated
        for _, data in res.graph.nodes(data=True):
            data["model"].review_reasons.append("MUTATED")

        self.assertEqual(norm_a.model_dump_json(), snap_a)
        self.assertEqual(norm_b.model_dump_json(), snap_b)
        self.assertEqual(ver_a.model_dump_json(), snap_ver)
        self.assertEqual(match_rep.model_dump_json(), snap_match)

    def test_26_empty_and_incomplete_input_handling(self) -> None:
        empty_res = self.builder.build_graph([])
        self.assertTrue(empty_res.validation.is_valid)
        self.assertEqual(empty_res.serialized.summary.total_nodes, 0)

        none_res = self.builder.build_graph(None)
        self.assertTrue(none_res.validation.is_valid)

        incomplete = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="INC-1"),
            coverage=CoverageInformation(
                status=CoverageStatus.NOT_SPECIFIED,
                conditions=[
                    EvidencedCondition(
                        condition_id="INC-C1",
                        statement="Coverage criteria unclear.",
                        statement_origin=StatementOrigin.NOT_SPECIFIED,
                        evidence=[],
                    )
                ],
            ),
        )
        inc_res = self.builder.build_graph(incomplete)
        self.assertEqual(inc_res.validation.status, "valid_with_warnings")
        self.assertTrue(
            any(w.code == "MISSING_PROVENANCE" for w in inc_res.validation.warnings)
        )

    def test_incremental_policy_update_prunes_stale_data_and_preserves_other_policies(self) -> None:
        pol_a_v1 = _make_synthetic_policy_a()
        pol_b = _make_synthetic_policy_b()
        norm_a_v1 = self.normalizer.normalize_policy(pol_a_v1)
        norm_b = self.normalizer.normalize_policy(pol_b)

        constructor = GraphConstructor()
        constructor.add_policy(norm_a_v1)
        constructor.add_policy(norm_b)

        b_nodes_before = {
            n.node_id: n.model_dump(mode="json")
            for n in GraphQuery(constructor.graph).get_policy_nodes("SYNTH-POL-B")
        }
        old_cov_node_id = "STMT::SYNTH-POL-A::A-COV-1"
        self.assertTrue(constructor.graph.has_node(old_cov_node_id))

        # Update Policy A: replace A-COV-1 (6 weeks) with A-COV-2 (12 weeks, HTN only)
        pol_a_v2 = pol_a_v1.model_copy(deep=True)
        ev_v2 = Evidence(
            evidence_id="EV-A1-V2",
            text="Lumbar Spine MRI is covered after 12 weeks of conservative treatment for HTN.",
            page_number=1,
            section="Coverage v2",
            source_document_name="synthetic_a_v2.pdf",
            verified_in_source=True,
        )
        pol_a_v2.coverage.conditions = [
            EvidencedCondition(
                condition_id="A-COV-2",
                statement="Lumbar Spine MRI is covered after 12 weeks of conservative treatment for HTN.",
                requirement_level=RequirementStrength.CONDITIONAL,
                statement_origin=StatementOrigin.EXPLICIT,
                evidence=[ev_v2],
            )
        ]
        norm_a_v2 = self.normalizer.normalize_policy(pol_a_v2)
        constructor.add_policy(norm_a_v2)

        # Stale statement and stale evidence removed; new statement present
        self.assertFalse(constructor.graph.has_node(old_cov_node_id))
        self.assertTrue(constructor.graph.has_node("STMT::SYNTH-POL-A::A-COV-2"))
        self.assertTrue(constructor.validate().is_valid)

        # Policy B remains intact, and shared HTN concept remains connected to both policies
        q = GraphQuery(constructor.graph)
        b_nodes_after = {
            n.node_id: n.model_dump(mode="json")
            for n in q.get_policy_nodes("SYNTH-POL-B")
        }
        self.assertEqual(set(b_nodes_before.keys()), set(b_nodes_after.keys()))
        htn_policies = q.get_policies_for_concept("PGS:COND:HYPERTENSION")
        self.assertEqual({p.source_policy_id for p in htn_policies}, {"SYNTH-POL-A", "SYNTH-POL-B"})

        # Deterministic IDs match fresh rebuild
        fresh = self.builder.build_graph([norm_a_v2, norm_b])
        self.assertEqual(
            {n.node_id for n in fresh.serialized.nodes},
            set(constructor.graph.nodes()),
        )

    def test_not_equivalent_related_and_insufficient_classifications_preserved(self) -> None:
        ev1 = Evidence(text="Lumbar MRI requires prior authorization.", page_number=1, section="S1")
        ev2 = Evidence(text="Lumbar MRA requires prior authorization.", page_number=1, section="S1")
        ev3 = Evidence(text="Lumbar MRI is covered after 6 weeks.", page_number=2, section="S2")

        p1 = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="CL-1", procedure_name="MRI"),
            coverage=CoverageInformation(
                status=CoverageStatus.CONDITIONAL,
                conditions=[
                    EvidencedCondition(
                        condition_id="C1",
                        statement="Lumbar MRI is covered for HTN.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev1],
                    ),
                    EvidencedCondition(
                        condition_id="C2",
                        statement="Lumbar MRI is covered after 6 weeks.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev3],
                    ),
                ],
            ),
        )
        p2 = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="CL-2", procedure_name="MRA"),
            coverage=CoverageInformation(
                status=CoverageStatus.CONDITIONAL,
                conditions=[
                    EvidencedCondition(
                        condition_id="D1",
                        statement="Lumbar MRA is covered for HTN.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev2],
                    ),
                    EvidencedCondition(
                        condition_id="D2",
                        statement="Lumbar MRI requires specialist referral.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev3],
                    ),
                ],
            ),
        )
        n1 = self.normalizer.normalize_policy(p1)
        n2 = self.normalizer.normalize_policy(p2)
        # Mark C2 as INSUFFICIENT verification to test INSUFFICIENT_INFORMATION routing
        n1.statements[1] = n1.statements[1].model_copy(
            update={"verification_status": VerificationStatus.INSUFFICIENT}
        )
        match_rep = self.matcher.match_policies(n1, n2, include_non_equivalent=True)

        graph_res = self.builder.build_graph([n1, n2], matching_report=match_rep)
        q = graph_res.query()

        self.assertEqual(q.find_semantically_equivalent_requirements(), [])
        diff_edges = q.query_relationships(relationship_type=RelationshipType.DIFFERS_FROM)
        self.assertGreaterEqual(len(diff_edges), 1)
        self.assertEqual(diff_edges[0].attributes["match_classification"], "NOT_EQUIVALENT")

        unresolved = q.find_unresolved_matches()
        self.assertTrue(
            any(
                r.attributes.get("match_classification") == "INSUFFICIENT_INFORMATION"
                and r.requires_manual_review
                for r in unresolved
            )
        )
        # Confirmed RELATED_TO edges never carry INSUFFICIENT_INFORMATION or REQUIRES_MANUAL_REVIEW
        for rel in q.find_related_non_equivalent_requirements():
            self.assertEqual(
                rel.attributes.get("match_classification"),
                MatchClassification.RELATED_BUT_NOT_EQUIVALENT.value,
            )

    def test_multi_evidence_and_relationship_provenance_retrieval(self) -> None:
        ev1 = Evidence(
            evidence_id="EV-M1",
            text="MRI requires 6 weeks of conservative care.",
            page_number=1,
            section="Clinical Criteria",
            source_document_name="multi.pdf",
        )
        ev2 = Evidence(
            evidence_id="EV-M2",
            text="Conservative care includes physical therapy.",
            page_number=2,
            section="Definitions",
            source_document_name="multi.pdf",
        )
        pol = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="MULTI-EV", procedure_name="MRI"),
            coverage=CoverageInformation(
                status=CoverageStatus.CONDITIONAL,
                conditions=[
                    EvidencedCondition(
                        condition_id="MC-1",
                        statement="MRI requires 6 weeks of conservative care including physical therapy.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev1, ev2],
                    )
                ],
            ),
        )
        res = self.builder.build_graph(pol)
        q = res.query()
        stmt_node = q.get_coverage_requirements("MULTI-EV")[0]

        ev_refs = ProvenanceManager.get_node_evidence_refs(res.graph, stmt_node.node_id)
        self.assertEqual(len(ev_refs), 2)
        self.assertEqual({r.page_number for r in ev_refs}, {1, 2})
        self.assertEqual({r.section for r in ev_refs}, {"Clinical Criteria", "Definitions"})
        self.assertEqual(len(q.get_supporting_evidence(stmt_node.node_id)), 2)

        out_rels = q.get_node_relationships(stmt_node.node_id, relationship_type=RelationshipType.SUPPORTED_BY)
        self.assertEqual(len(out_rels), 2)
        rel_prov = ProvenanceManager.get_relationship_provenance(
            res.graph,
            q.query_relationships(relationship_type=RelationshipType.CONTAINS)[0].relationship_id,
        )
        self.assertIsNotNone(rel_prov)
        assert rel_prov is not None
        self.assertEqual(len(rel_prov.evidence_refs), 2)

    def test_authorization_exception_not_marked_requires_authorization(self) -> None:
        ev = Evidence(text="Waived in emergencies.", page_number=3, section="Auth")
        pol = ExtractedPolicy(
            metadata=PolicyMetadata(policy_id="AUTH-EXC-POL", procedure_name="MRI"),
            coverage=CoverageInformation(
                status=CoverageStatus.CONDITIONAL,
                conditions=[
                    EvidencedCondition(
                        condition_id="C1",
                        statement="MRI is conditionally covered.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev],
                    )
                ],
            ),
            authorization=AuthorizationRequirements(
                required=AuthorizationRequiredStatus.YES,
                conditions=[
                    EvidencedCondition(
                        condition_id="AC-1",
                        statement="Prior authorization is required for elective MRI.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev],
                    )
                ],
                exceptions=[
                    EvidencedCondition(
                        condition_id="AE-1",
                        statement="Prior authorization is waived in emergencies.",
                        statement_origin=StatementOrigin.EXPLICIT,
                        evidence=[ev],
                    )
                ],
            ),
        )
        res = self.builder.build_graph(pol)
        req_auth_edges = res.query().query_relationships(
            relationship_type=RelationshipType.REQUIRES_AUTHORIZATION
        )
        target_ids = {r.target_node_id for r in req_auth_edges}
        self.assertIn("STMT::AUTH-EXC-POL::AC-1", target_ids)
        self.assertNotIn("STMT::AUTH-EXC-POL::AE-1", target_ids)
        # Anchored at policy level, not synthetic clause-to-clause edges
        self.assertTrue(all(r.source_node_id == "POLICY::AUTH-EXC-POL" for r in req_auth_edges))

    def test_invalid_serialized_json_rejected_and_corrupted_graph_reported(self) -> None:
        pol = _make_synthetic_policy_a()
        res = self.builder.build_graph(pol)
        raw_dict = json.loads(res.to_json())

        # Invalid relationship_type rejected by Pydantic validation on reconstruction
        bad_type_dict = json.loads(json.dumps(raw_dict))
        bad_type_dict["relationships"][0]["relationship_type"] = "INVENTED_REL"
        with self.assertRaises(ValidationError):
            GraphConstructor.from_json(json.dumps(bad_type_dict))

        # Missing target node reported by GraphValidator after reconstruction
        broken_ref_dict = json.loads(json.dumps(raw_dict))
        broken_ref_dict["relationships"][0]["target_node_id"] = "STMT::MISSING::NODE"
        reconstructed = GraphConstructor.from_json(json.dumps(broken_ref_dict))
        val_report = reconstructed.validate()
        self.assertFalse(val_report.is_valid)
        self.assertTrue(any(e.code == "MISSING_NODE_REFERENCE" for e in val_report.errors))


if __name__ == "__main__":
    unittest.main()
