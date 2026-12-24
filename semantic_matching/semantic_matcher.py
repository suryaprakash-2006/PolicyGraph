"""Policy-level and batch semantic policy matcher for Module 4."""

from __future__ import annotations

from typing import Optional

from normalization.normalization_schema import NormalizedPolicyResult, NormalizedStatement
from normalization.terminology_normalizer import TerminologyNormalizer
from schemas.policy_schema import NOT_SPECIFIED, ExtractedPolicy
from semantic_matching.clinical_concept_matcher import ClinicalConceptMatcher
from semantic_matching.condition_matcher import ConditionMatcher
from semantic_matching.matching_classifier import ConfidenceConfig, MatchingClassifier
from semantic_matching.matching_schema import (
    MatchClassification,
    MatchingSummary,
    PolicyMatchingReport,
    StatementEvidenceProvenance,
    StatementMatchResult,
    UnmatchedStatementRecord,
)
from semantic_matching.similarity_calculator import (
    SentenceEncoderProtocol,
    SimilarityCalculator,
    SimilarityConfig,
    SimilarityScoreResult,
)
from verification.verification_schema import VerificationReport

_CLASSIFICATION_PRIORITY: dict[MatchClassification, int] = {
    MatchClassification.EXACT_MATCH: 6,
    MatchClassification.SEMANTICALLY_EQUIVALENT: 5,
    MatchClassification.PARTIALLY_EQUIVALENT: 4,
    MatchClassification.REQUIRES_MANUAL_REVIEW: 3,
    MatchClassification.RELATED_BUT_NOT_EQUIVALENT: 2,
    MatchClassification.INSUFFICIENT_INFORMATION: 1,
    MatchClassification.NOT_EQUIVALENT: 0,
}


class SemanticMatcher:
    """Compares normalized policy statements and whole payer policies."""

    def __init__(
        self,
        similarity_config: Optional[SimilarityConfig] = None,
        confidence_config: Optional[ConfidenceConfig] = None,
        encoder: Optional[SentenceEncoderProtocol] = None,
        similarity_calculator: Optional[SimilarityCalculator] = None,
        concept_matcher: Optional[ClinicalConceptMatcher] = None,
        condition_matcher: Optional[ConditionMatcher] = None,
        classifier: Optional[MatchingClassifier] = None,
        normalizer: Optional[TerminologyNormalizer] = None,
    ) -> None:
        self.similarity_calculator = similarity_calculator or SimilarityCalculator(
            config=similarity_config,
            encoder=encoder,
        )
        self.confidence_config = confidence_config or ConfidenceConfig()
        self.concept_matcher = concept_matcher or ClinicalConceptMatcher()
        self.condition_matcher = condition_matcher or ConditionMatcher()
        self.classifier = classifier or MatchingClassifier(config=self.confidence_config)
        self.normalizer = normalizer or TerminologyNormalizer()

    def compare_statements(
        self,
        stmt_a: NormalizedStatement,
        stmt_b: NormalizedStatement,
        policy_a_id: str = "policy_a",
        policy_b_id: str = "policy_b",
        match_id: str = "MATCH-001",
        precomputed_similarity: Optional[SimilarityScoreResult] = None,
    ) -> StatementMatchResult:
        """Compare two `NormalizedStatement` objects across similarity, concepts, and conditions."""
        similarity = precomputed_similarity or self.similarity_calculator.compute_similarity(
            stmt_a.normalized_statement,
            stmt_b.normalized_statement,
        )
        concept_match = self.concept_matcher.match(stmt_a, stmt_b)
        condition_comp = self.condition_matcher.compare(stmt_a, stmt_b)
        decision = self.classifier.classify(
            stmt_a=stmt_a,
            stmt_b=stmt_b,
            similarity=similarity,
            concept_match=concept_match,
            condition_comp=condition_comp,
        )

        provenance_a = StatementEvidenceProvenance(
            statement_id=stmt_a.statement_id,
            field_path=stmt_a.field_path,
            category=stmt_a.category,
            statement_origin=stmt_a.statement_origin,
            requirement_level=stmt_a.requirement_level,
            evidence=[ev.model_copy(deep=True) for ev in stmt_a.evidence],
            verification_status=stmt_a.verification_status,
            verification_result=(
                stmt_a.verification_result.model_copy(deep=True)
                if stmt_a.verification_result is not None
                else None
            ),
        )
        provenance_b = StatementEvidenceProvenance(
            statement_id=stmt_b.statement_id,
            field_path=stmt_b.field_path,
            category=stmt_b.category,
            statement_origin=stmt_b.statement_origin,
            requirement_level=stmt_b.requirement_level,
            evidence=[ev.model_copy(deep=True) for ev in stmt_b.evidence],
            verification_status=stmt_b.verification_status,
            verification_result=(
                stmt_b.verification_result.model_copy(deep=True)
                if stmt_b.verification_result is not None
                else None
            ),
        )

        return StatementMatchResult(
            match_id=match_id,
            policy_a_id=policy_a_id,
            policy_b_id=policy_b_id,
            statement_a_id=stmt_a.statement_id,
            statement_b_id=stmt_b.statement_id,
            original_statement_a=stmt_a.original_statement,
            original_statement_b=stmt_b.original_statement,
            normalized_statement_a=stmt_a.normalized_statement,
            normalized_statement_b=stmt_b.normalized_statement,
            semantic_similarity_score=round(similarity.score, 6),
            similarity_method=similarity.method,
            concept_match=concept_match,
            requirement_comparison=condition_comp,
            classification=decision.classification,
            overall_confidence_score=decision.confidence_breakdown.overall_confidence,
            confidence_breakdown=decision.confidence_breakdown,
            classification_reasons=decision.reasons,
            matching_conditions=condition_comp.matching_conditions,
            identified_differences=condition_comp.identified_differences,
            requires_manual_review=decision.requires_manual_review,
            provenance_a=provenance_a,
            provenance_b=provenance_b,
        )

    def match_policies(
        self,
        policy_a: NormalizedPolicyResult | ExtractedPolicy,
        policy_b: NormalizedPolicyResult | ExtractedPolicy,
        verification_a: Optional[VerificationReport] = None,
        verification_b: Optional[VerificationReport] = None,
        allow_one_to_many: bool = True,
        include_non_equivalent: bool = False,
    ) -> PolicyMatchingReport:
        """Compare all comparable statements between two policies without mutating inputs."""
        norm_a = self._ensure_normalized(policy_a, verification_a)
        norm_b = self._ensure_normalized(policy_b, verification_b)

        stmts_a = norm_a.statements
        stmts_b = norm_b.statements

        texts_a = [s.normalized_statement for s in stmts_a]
        texts_b = [s.normalized_statement for s in stmts_b]
        sim_matrix, sim_method = self.similarity_calculator.compute_similarity_matrix(
            texts_a,
            texts_b,
        )

        # Deduplicate statements by unique (statement_id, field_path) key when identifying candidates.
        seen_pairs: set[tuple[str, str]] = set()
        candidate_results: list[StatementMatchResult] = []
        evaluated_count = 0

        for i, sa in enumerate(stmts_a):
            for j, sb in enumerate(stmts_b):
                pair_key = (
                    f"{sa.statement_id}@{sa.field_path}",
                    f"{sb.statement_id}@{sb.field_path}",
                )
                if pair_key in seen_pairs:
                    continue

                sim_val = float(sim_matrix[i, j]) if stmts_a and stmts_b else 0.0
                if not self._is_candidate_pair(sa, sb, sim_val):
                    continue

                seen_pairs.add(pair_key)
                evaluated_count += 1
                pre_sim = SimilarityScoreResult(
                    score=round(max(0.0, min(1.0, sim_val)), 6),
                    method=sim_method,
                    is_valid=bool(sa.normalized_statement.strip() and sb.normalized_statement.strip()),
                )
                res = self.compare_statements(
                    stmt_a=sa,
                    stmt_b=sb,
                    policy_a_id=norm_a.policy_id,
                    policy_b_id=norm_b.policy_id,
                    match_id=f"MATCH-{evaluated_count:03d}",
                    precomputed_similarity=pre_sim,
                )
                if include_non_equivalent or res.classification != MatchClassification.NOT_EQUIVALENT:
                    candidate_results.append(res)

        if allow_one_to_many:
            selected = self._select_one_to_many(candidate_results)
        else:
            selected = self._select_one_to_one(candidate_results)

        # Re-number match IDs sequentially and prevent duplicates.
        final_matches: list[StatementMatchResult] = []
        matched_a_keys: set[str] = set()
        matched_b_keys: set[str] = set()
        final_pair_keys: set[tuple[str, str]] = set()

        for idx, m in enumerate(selected, start=1):
            pk = (
                f"{m.statement_a_id}@{m.provenance_a.field_path}",
                f"{m.statement_b_id}@{m.provenance_b.field_path}",
            )
            if pk in final_pair_keys:
                continue
            final_pair_keys.add(pk)
            final_matches.append(m.model_copy(update={"match_id": f"MATCH-{idx:03d}"}))
            if m.classification != MatchClassification.NOT_EQUIVALENT:
                matched_a_keys.add(pk[0])
                matched_b_keys.add(pk[1])

        unmatched_a = [
            UnmatchedStatementRecord(
                policy_id=norm_a.policy_id,
                statement_id=s.statement_id,
                field_path=s.field_path,
                category=s.category,
                original_statement=s.original_statement,
                normalized_statement=s.normalized_statement,
                reason="No sufficiently comparable counterpart identified in second policy.",
                provenance=StatementEvidenceProvenance(
                    statement_id=s.statement_id,
                    field_path=s.field_path,
                    category=s.category,
                    statement_origin=s.statement_origin,
                    requirement_level=s.requirement_level,
                    evidence=[ev.model_copy(deep=True) for ev in s.evidence],
                    verification_status=s.verification_status,
                    verification_result=(
                        s.verification_result.model_copy(deep=True)
                        if s.verification_result is not None
                        else None
                    ),
                ),
            )
            for s in stmts_a
            if f"{s.statement_id}@{s.field_path}" not in matched_a_keys
        ]
        unmatched_b = [
            UnmatchedStatementRecord(
                policy_id=norm_b.policy_id,
                statement_id=s.statement_id,
                field_path=s.field_path,
                category=s.category,
                original_statement=s.original_statement,
                normalized_statement=s.normalized_statement,
                reason="No sufficiently comparable counterpart identified in first policy.",
                provenance=StatementEvidenceProvenance(
                    statement_id=s.statement_id,
                    field_path=s.field_path,
                    category=s.category,
                    statement_origin=s.statement_origin,
                    requirement_level=s.requirement_level,
                    evidence=[ev.model_copy(deep=True) for ev in s.evidence],
                    verification_status=s.verification_status,
                    verification_result=(
                        s.verification_result.model_copy(deep=True)
                        if s.verification_result is not None
                        else None
                    ),
                ),
            )
            for s in stmts_b
            if f"{s.statement_id}@{s.field_path}" not in matched_b_keys
        ]

        summary = MatchingSummary(
            total_statements_a=len(stmts_a),
            total_statements_b=len(stmts_b),
            total_candidate_pairs_evaluated=evaluated_count,
            total_matches_reported=len(final_matches),
            exact_match_count=sum(
                1 for m in final_matches if m.classification == MatchClassification.EXACT_MATCH
            ),
            semantically_equivalent_count=sum(
                1
                for m in final_matches
                if m.classification == MatchClassification.SEMANTICALLY_EQUIVALENT
            ),
            partially_equivalent_count=sum(
                1
                for m in final_matches
                if m.classification == MatchClassification.PARTIALLY_EQUIVALENT
            ),
            related_but_not_equivalent_count=sum(
                1
                for m in final_matches
                if m.classification == MatchClassification.RELATED_BUT_NOT_EQUIVALENT
            ),
            not_equivalent_count=sum(
                1 for m in final_matches if m.classification == MatchClassification.NOT_EQUIVALENT
            ),
            insufficient_information_count=sum(
                1
                for m in final_matches
                if m.classification == MatchClassification.INSUFFICIENT_INFORMATION
            ),
            requires_manual_review_count=sum(1 for m in final_matches if m.requires_manual_review),
            unmatched_a_count=len(unmatched_a),
            unmatched_b_count=len(unmatched_b),
        )

        return PolicyMatchingReport(
            policy_a_id=norm_a.policy_id,
            policy_b_id=norm_b.policy_id,
            payer_a_name=norm_a.payer_name,
            payer_b_name=norm_b.payer_name,
            embedding_model_name=self.similarity_calculator.config.model_name,
            summary=summary,
            matches=final_matches,
            unmatched_policy_a=unmatched_a,
            unmatched_policy_b=unmatched_b,
        )

    def match_policy_batch(
        self,
        policy_pairs: list[
            tuple[
                NormalizedPolicyResult | ExtractedPolicy,
                NormalizedPolicyResult | ExtractedPolicy,
            ]
        ],
        allow_one_to_many: bool = True,
        include_non_equivalent: bool = False,
    ) -> list[PolicyMatchingReport]:
        """Compare multiple policy pairs in batch mode, reusing the cached similarity model."""
        return [
            self.match_policies(
                policy_a=pa,
                policy_b=pb,
                allow_one_to_many=allow_one_to_many,
                include_non_equivalent=include_non_equivalent,
            )
            for pa, pb in policy_pairs
        ]

    def _ensure_normalized(
        self,
        policy: NormalizedPolicyResult | ExtractedPolicy,
        verification_report: Optional[VerificationReport] = None,
    ) -> NormalizedPolicyResult:
        if isinstance(policy, NormalizedPolicyResult):
            if verification_report is not None and policy.verification_report is None:
                return self.normalizer.normalize_policy(
                    policy.extracted_policy,
                    verification_report=verification_report,
                )
            return policy.model_copy(deep=True)
        return self.normalizer.normalize_policy(
            policy,
            verification_report=verification_report,
        )

    def _is_candidate_pair(
        self,
        stmt_a: NormalizedStatement,
        stmt_b: NormalizedStatement,
        similarity: float,
    ) -> bool:
        if set(stmt_a.concept_ids) & set(stmt_b.concept_ids):
            return True
        if {c.upper() for c in stmt_a.code_hints} & {c.upper() for c in stmt_b.code_hints}:
            return True
        if (
            stmt_a.category != NOT_SPECIFIED
            and stmt_a.category == stmt_b.category
            and similarity >= 0.15
        ):
            return True
        return similarity >= self.confidence_config.minimum_candidate_similarity

    @staticmethod
    def _select_one_to_many(results: list[StatementMatchResult]) -> list[StatementMatchResult]:
        return sorted(
            results,
            key=lambda r: (
                -_CLASSIFICATION_PRIORITY[r.classification],
                -r.overall_confidence_score,
                -r.semantic_similarity_score,
            ),
        )

    @staticmethod
    def _select_one_to_one(results: list[StatementMatchResult]) -> list[StatementMatchResult]:
        ordered = SemanticMatcher._select_one_to_many(results)
        used_a: set[str] = set()
        used_b: set[str] = set()
        chosen: list[StatementMatchResult] = []
        for r in ordered:
            key_a = f"{r.statement_a_id}@{r.provenance_a.field_path}"
            key_b = f"{r.statement_b_id}@{r.provenance_b.field_path}"
            if key_a in used_a or key_b in used_b:
                continue
            used_a.add(key_a)
            used_b.add(key_b)
            chosen.append(r)
        return chosen
