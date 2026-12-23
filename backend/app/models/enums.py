from __future__ import annotations

from enum import StrEnum


class PayerType(StrEnum):
    COMMERCIAL = "commercial"
    MEDICARE = "medicare"


class ChangeType(StrEnum):
    INITIAL = "initial"
    WORDING_ONLY = "wording_only"
    REQUIREMENT_CHANGE = "requirement_change"
    MIXED = "mixed"


class ComparisonStatus(StrEnum):
    COMPARABLE = "comparable"
    DIFFERENT = "different"
    UNKNOWN = "unknown"


class VariationCategory(StrEnum):
    PRIOR_AUTHORIZATION = "prior_authorization"
    COVERAGE_ELIGIBILITY = "coverage_eligibility"
    MEDICAL_NECESSITY = "medical_necessity"
    FREQUENCY_UTILIZATION = "frequency_utilization"
    EXCLUSIONS_RESTRICTIONS = "exclusions_restrictions"
    CODING_PAYMENT_RULES = "coding_payment_rules"


class EvidenceVerificationStatus(StrEnum):
    VERIFIED = "verified"
    PARTIAL = "partial"
    UNVERIFIED = "unverified"
    INCOMPLETE = "incomplete"
    CONFLICTING = "conflicting"


class VariationVerificationStatus(StrEnum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    NEEDS_REVIEW = "needs_review"


class SeveritySignal(StrEnum):
    HIGH = "high"
    MODERATE = "moderate"
    LOW = "low"
    UNKNOWN = "unknown"


class ApplicabilityStatus(StrEnum):
    ALIGNED = "aligned"
    PARTIAL = "partial"
    MISMATCH = "mismatch"
    UNKNOWN = "unknown"


class EvidenceCompleteness(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    INCOMPLETE = "incomplete"


class ReviewPriority(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ReviewStatusValue(StrEnum):
    PENDING_REVIEW = "pending_review"
    IN_REVIEW = "in_review"
    VALIDATED_LEAD = "validated_lead"
    DISMISSED = "dismissed"
    NEEDS_MORE_EVIDENCE = "needs_more_evidence"


class ValidationArea(StrEnum):
    COVERAGE_AUTHORIZATION = "coverage_authorization"
    CODES_DATES_LIMITS = "codes_dates_limits"
    CLINICAL_CRITERIA = "clinical_criteria"
    EVIDENCE_TRACEABILITY = "evidence_traceability"
    RULE_ENGINE = "rule_engine"
    INSIGHT_QUALITY = "insight_quality"


class MeasurementStatus(StrEnum):
    MEASURED = "measured"
    NOT_YET_MEASURED = "not_yet_measured"
    MOCK_PLACEHOLDER = "mock_placeholder"


ALLOWED_REVIEW_TRANSITIONS: dict[ReviewStatusValue, set[ReviewStatusValue]] = {
    ReviewStatusValue.PENDING_REVIEW: {
        ReviewStatusValue.IN_REVIEW,
        ReviewStatusValue.VALIDATED_LEAD,
        ReviewStatusValue.DISMISSED,
        ReviewStatusValue.NEEDS_MORE_EVIDENCE,
    },
    ReviewStatusValue.IN_REVIEW: {
        ReviewStatusValue.PENDING_REVIEW,
        ReviewStatusValue.VALIDATED_LEAD,
        ReviewStatusValue.DISMISSED,
        ReviewStatusValue.NEEDS_MORE_EVIDENCE,
    },
    ReviewStatusValue.NEEDS_MORE_EVIDENCE: {
        ReviewStatusValue.IN_REVIEW,
        ReviewStatusValue.PENDING_REVIEW,
        ReviewStatusValue.DISMISSED,
        ReviewStatusValue.VALIDATED_LEAD,
    },
    ReviewStatusValue.VALIDATED_LEAD: {
        ReviewStatusValue.IN_REVIEW,
        ReviewStatusValue.DISMISSED,
        ReviewStatusValue.NEEDS_MORE_EVIDENCE,
    },
    ReviewStatusValue.DISMISSED: {
        ReviewStatusValue.IN_REVIEW,
        ReviewStatusValue.PENDING_REVIEW,
    },
}
