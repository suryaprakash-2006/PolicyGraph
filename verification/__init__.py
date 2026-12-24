"""Evidence verification components for PolicyGraph Sentinel Module 2."""

from verification.contradiction_checker import ContradictionChecker
from verification.evidence_matcher import EvidenceMatcher
from verification.semantic_verifier import (
    SemanticVerifier,
    VerificationConfigurationError,
    VerificationError,
    VerificationLLMAPIError,
    VerificationValidationError,
)
from verification.verification_classifier import (
    ClassificationDecision,
    VerificationClassifier,
)
from verification.verification_prompt import (
    VERIFICATION_PROMPT_VERSION,
    VERIFICATION_SYSTEM_PROMPT,
    build_semantic_verification_messages,
    build_verification_repair_messages,
)
from verification.verification_reporter import (
    EvidenceVerifier,
    VerificationReporter,
    extract_verifiable_statements,
)
from verification.verification_schema import (
    ContradictionResult,
    DiscrepancyType,
    EvidenceMatchResult,
    ExtractedStatementRecord,
    LLMDiscrepancyItem,
    SemanticVerificationLLMResponse,
    SemanticVerificationResult,
    VerificationReport,
    VerificationResult,
    VerificationStatus,
    VerificationSummary,
)

__all__ = [
    "ClassificationDecision",
    "ContradictionChecker",
    "ContradictionResult",
    "DiscrepancyType",
    "EvidenceMatchResult",
    "EvidenceMatcher",
    "EvidenceVerifier",
    "ExtractedStatementRecord",
    "LLMDiscrepancyItem",
    "SemanticVerificationLLMResponse",
    "SemanticVerificationResult",
    "SemanticVerifier",
    "VERIFICATION_PROMPT_VERSION",
    "VERIFICATION_SYSTEM_PROMPT",
    "VerificationClassifier",
    "VerificationConfigurationError",
    "VerificationError",
    "VerificationLLMAPIError",
    "VerificationReport",
    "VerificationReporter",
    "VerificationResult",
    "VerificationStatus",
    "VerificationSummary",
    "VerificationValidationError",
    "build_semantic_verification_messages",
    "build_verification_repair_messages",
    "extract_verifiable_statements",
]
