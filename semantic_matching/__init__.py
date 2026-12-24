"""Semantic policy matching components for PolicyGraph Sentinel Module 4."""

from semantic_matching.clinical_concept_matcher import ClinicalConceptMatcher
from semantic_matching.condition_matcher import ConditionMatcher
from semantic_matching.matching_classifier import (
    ConfidenceConfig,
    MatchClassificationDecision,
    MatchingClassifier,
)
from semantic_matching.matching_schema import (
    ClinicalConceptMatchResult,
    ConditionComparisonResult,
    ConfidenceBreakdown,
    MatchClassification,
    MatchingSummary,
    PolicyMatchingReport,
    StatementEvidenceProvenance,
    StatementMatchResult,
    UnmatchedStatementRecord,
)
from semantic_matching.semantic_matcher import SemanticMatcher
from semantic_matching.similarity_calculator import (
    SentenceEncoderProtocol,
    SimilarityCalculator,
    SimilarityConfig,
    SimilarityScoreResult,
)

__all__ = [
    "ClinicalConceptMatchResult",
    "ClinicalConceptMatcher",
    "ConditionComparisonResult",
    "ConditionMatcher",
    "ConfidenceBreakdown",
    "ConfidenceConfig",
    "MatchClassification",
    "MatchClassificationDecision",
    "MatchingClassifier",
    "MatchingSummary",
    "PolicyMatchingReport",
    "SemanticMatcher",
    "SentenceEncoderProtocol",
    "SimilarityCalculator",
    "SimilarityConfig",
    "SimilarityScoreResult",
    "StatementEvidenceProvenance",
    "StatementMatchResult",
    "UnmatchedStatementRecord",
]
