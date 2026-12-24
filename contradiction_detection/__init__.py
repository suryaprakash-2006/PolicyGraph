"""PolicyGraph Sentinel Module 7 — Contradiction Detection & Difference Classification."""

from contradiction_detection.contradiction_detector import (
    ContradictionDetector,
    PolicyContradictionDetector,
)
from contradiction_detection.contradiction_reporter import ContradictionReporter
from contradiction_detection.contradiction_schema import (
    ComparisonContext,
    ComparisonOutcome,
    ContradictionResult,
    ContradictionValidationIssue,
    ContradictionValidationReport,
    DetectionSummary,
    DifferenceCategory,
    DifferenceClassification,
    DifferenceDetectionReport,
    EvidenceReference,
    MetricComparisonDetail,
    PolicyDifference,
    SeverityAssessment,
    SeverityLevel,
)
from contradiction_detection.contradiction_validator import ContradictionValidator
from contradiction_detection.difference_classifier import DifferenceClassifier
from contradiction_detection.difference_extractor import (
    ComparableStatementPair,
    DifferenceExtractor,
)
from contradiction_detection.provenance_tracker import GraphRuleIndex, ProvenanceTracker
from contradiction_detection.severity_assessor import SeverityAssessor

__all__ = [
    "ComparableStatementPair",
    "ComparisonContext",
    "ComparisonOutcome",
    "ContradictionDetector",
    "ContradictionReporter",
    "ContradictionResult",
    "ContradictionValidationIssue",
    "ContradictionValidationReport",
    "ContradictionValidator",
    "DetectionSummary",
    "DifferenceCategory",
    "DifferenceClassification",
    "DifferenceClassifier",
    "DifferenceDetectionReport",
    "DifferenceExtractor",
    "EvidenceReference",
    "GraphRuleIndex",
    "MetricComparisonDetail",
    "PolicyContradictionDetector",
    "PolicyDifference",
    "ProvenanceTracker",
    "SeverityAssessment",
    "SeverityAssessor",
    "SeverityLevel",
]
