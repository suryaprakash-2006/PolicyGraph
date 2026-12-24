"""Pydantic schemas for PolicyGraph Sentinel Module 1 (AI-Based Policy Extraction).

These models define:
1. Input contracts (`PolicyDocumentInput`, `PolicyInputMetadata`, `PolicySectionChunk`)
   designed so Member 1's PDF-processing pipeline can connect directly without
   requiring PDF libraries in Module 1.
2. Output contracts (`ExtractedPolicy` and nested domain models) designed for
   downstream integration with Modules 2 through 7:
   - Module 2: Evidence Verification (`Evidence` spans, verbatim quotes, audit counts)
   - Module 3: Medical Terminology Normalization (`procedure_codes`, `code_hints`, `billing_codes`)
   - Module 4: Semantic Policy Matching (normalized statuses, statements, descriptions)
   - Module 5: Policy Reasoning Graph (stable condition/criterion/exclusion/evidence IDs)
   - Module 6: Rule Engine (typed `operator`, `value`, `unit`, `requirement_level`)
   - Module 7: Contradiction Detection & Difference Classification (`manual_review_flags`,
     `statement_origin`, `medicare_reference_only`)
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

NOT_SPECIFIED: str = "not_specified"


def _coerce_not_specified(value: object) -> str:
    """Normalize None or blank strings to the canonical 'not_specified' sentinel."""
    if value is None:
        return NOT_SPECIFIED
    if isinstance(value, str):
        stripped = value.strip()
        return stripped if stripped else NOT_SPECIFIED
    return str(value).strip() or NOT_SPECIFIED


class CoverageStatus(str, Enum):
    """High-level coverage determination stated in the policy."""

    COVERED = "covered"
    NOT_COVERED = "not_covered"
    CONDITIONAL = "conditional"
    NOT_SPECIFIED = "not_specified"


class AuthorizationRequiredStatus(str, Enum):
    """Prior authorization requirement status."""

    YES = "yes"
    NO = "no"
    CONDITIONAL = "conditional"
    NOT_SPECIFIED = "not_specified"


class RequirementStrength(str, Enum):
    """Distinguishes mandatory policy rules from non-binding recommendations."""

    MANDATORY = "mandatory"
    RECOMMENDED = "recommended"
    CONDITIONAL = "conditional"
    NOT_SPECIFIED = "not_specified"


class StatementOrigin(str, Enum):
    """Distinguishes explicit policy text from LLM-inferred or unclassified statements."""

    EXPLICIT = "explicit"
    INFERRED = "inferred"
    NOT_SPECIFIED = "not_specified"


def _coerce_statement_origin(value: object) -> object:
    """Coerce missing/blank statement_origin values to NOT_SPECIFIED instead of EXPLICIT."""
    if value is None:
        return StatementOrigin.NOT_SPECIFIED
    if isinstance(value, str) and not value.strip():
        return StatementOrigin.NOT_SPECIFIED
    return value


class PayerJurisdiction(str, Enum):
    """Payer classification to prevent treating Medicare rules as binding on private payers."""

    COMMERCIAL = "commercial"
    MEDICARE = "medicare"
    MEDICAID = "medicaid"
    TRICARE = "tricare"
    OTHER = "other"
    NOT_SPECIFIED = "not_specified"


class ReviewFlagReason(str, Enum):
    """Reason a policy item requires human or downstream review."""

    AMBIGUOUS = "ambiguous"
    CONTRADICTORY = "contradictory"
    MISSING_EVIDENCE = "missing_evidence"
    INFERRED_CLAIM = "inferred_claim"
    JURISDICTION_MISMATCH = "jurisdiction_mismatch"
    METADATA_CONFLICT = "metadata_conflict"
    OTHER = "other"


class AmbiguitySeverity(str, Enum):
    """Severity level for manual review flags."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


ComparisonOperator = Literal[
    "=",
    "!=",
    "<",
    "<=",
    ">",
    ">=",
    "between",
    "range",
    "not_specified",
]

ExclusionCategory = Literal[
    "non_covered_situation",
    "contraindication",
    "limitation",
    "special_exception",
    "not_specified",
]

PaymentCategory = Literal[
    "reimbursement",
    "billing_requirement",
    "frequency_limit",
    "payment_restriction",
    "not_specified",
]

EvidenceMatchType = Literal["exact", "normalized_whitespace", "unmatched"]


# ---------------------------------------------------------------------------
# Input Models (Member 1 -> Module 1 Interface)
# ---------------------------------------------------------------------------


class PolicyInputMetadata(BaseModel):
    """Optional metadata supplied by the caller or Member 1's PDF pipeline."""

    model_config = ConfigDict(str_strip_whitespace=True)

    policy_id: Optional[str] = None
    payer_name: Optional[str] = None
    payer_type: Optional[PayerJurisdiction] = None
    policy_title: Optional[str] = None
    procedure_name: Optional[str] = None
    policy_version: Optional[str] = None
    effective_date: Optional[str] = None
    source_document_name: Optional[str] = None


class PolicySectionChunk(BaseModel):
    """A single page/section segment produced from text or Member 1's PDF extractor."""

    model_config = ConfigDict(str_strip_whitespace=True)

    section_heading: Optional[str] = None
    page_number: Optional[int] = Field(default=None, ge=1)
    page_range: Optional[str] = None
    text: str = Field(..., min_length=1)


class PolicyDocumentInput(BaseModel):
    """Canonical input payload accepted by Module 1's extractor.

    Supports either plain text (`raw_text`), structured section/page chunks
    (`sections`), or both, alongside optional caller metadata.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    metadata: PolicyInputMetadata = Field(default_factory=PolicyInputMetadata)
    raw_text: Optional[str] = None
    sections: list[PolicySectionChunk] = Field(default_factory=list)

    @model_validator(mode="after")
    def _validate_content_present(self) -> "PolicyDocumentInput":
        has_raw = bool(self.raw_text and self.raw_text.strip())
        has_sections = len(self.sections) > 0
        if not has_raw and not has_sections:
            raise ValueError("PolicyDocumentInput requires non-empty 'raw_text' or 'sections'.")
        return self

    def to_formatted_text(self) -> str:
        """Render the input document with explicit page and section markers for LLM prompting."""
        if self.sections:
            blocks: list[str] = []
            for idx, chunk in enumerate(self.sections, start=1):
                page_label = (
                    f"Page {chunk.page_number}"
                    if chunk.page_number is not None
                    else (f"Pages {chunk.page_range}" if chunk.page_range else "Page not_specified")
                )
                section_label = chunk.section_heading or f"Section {idx}"
                blocks.append(f"[{page_label} | Section: {section_label}]\n{chunk.text}")
            return "\n\n".join(blocks)
        return self.raw_text or ""


# ---------------------------------------------------------------------------
# Output Models (Module 1 Structured Extraction Schema)
# ---------------------------------------------------------------------------


class _StrictOutputModel(BaseModel):
    """Base configuration for all extracted policy output models."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        use_enum_values=False,
    )


class Evidence(_StrictOutputModel):
    """Verbatim supporting quote and source location from the original policy."""

    evidence_id: Optional[str] = Field(
        default=None,
        description="Optional stable identifier for Module 2 verification and Module 5 graph linking.",
    )
    text: str = Field(
        ...,
        min_length=1,
        description="Exact supporting text copied verbatim from the original policy.",
    )
    page_number: Optional[int] = Field(
        default=None,
        ge=1,
        description="1-based page number where the quote appears, or null if not specified.",
    )
    section: str = Field(
        default=NOT_SPECIFIED,
        description="Section heading containing the quote, or 'not_specified'.",
    )
    source_document_name: str = Field(
        default=NOT_SPECIFIED,
        description="Source document filename or identifier.",
    )
    char_start: Optional[int] = Field(
        default=None,
        ge=0,
        description="Optional character start offset verified in the formatted policy text (for Module 2).",
    )
    char_end: Optional[int] = Field(
        default=None,
        ge=0,
        description="Optional character end offset verified in the formatted policy text (for Module 2).",
    )
    verified_in_source: Optional[bool] = Field(
        default=None,
        description="Populated during post-extraction verification when quote matches source text.",
    )
    match_type: Optional[EvidenceMatchType] = Field(
        default=None,
        description=(
            "Granular match classification: 'exact' (with char_start/char_end), "
            "'normalized_whitespace' (without positional offsets), or 'unmatched'."
        ),
    )

    @field_validator("section", "source_document_name", mode="before")
    @classmethod
    def _default_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)


class EvidencedCondition(_StrictOutputModel):
    """A policy condition, requirement, documentation item, or exception tied to evidence."""

    condition_id: Optional[str] = None
    statement: str = Field(..., min_length=1)
    requirement_level: RequirementStrength = RequirementStrength.NOT_SPECIFIED
    statement_origin: StatementOrigin = StatementOrigin.NOT_SPECIFIED
    evidence: list[Evidence] = Field(default_factory=list)
    needs_manual_review: bool = False
    review_note: Optional[str] = None

    @field_validator("statement_origin", mode="before")
    @classmethod
    def _default_statement_origin(cls, value: object) -> object:
        return _coerce_statement_origin(value)


class ClinicalCriterionItem(_StrictOutputModel):
    """An individual clinical symptom, diagnosis, prior treatment, or eligibility item."""

    criterion_id: Optional[str] = None
    description: str = Field(..., min_length=1)
    code_hints: list[str] = Field(
        default_factory=list,
        description="Explicit ICD-10, CPT, or HCPCS codes mentioned for this item (Module 3 hook).",
    )
    requirement_level: RequirementStrength = RequirementStrength.MANDATORY
    statement_origin: StatementOrigin = StatementOrigin.NOT_SPECIFIED
    time_limit: str = NOT_SPECIFIED
    evidence: list[Evidence] = Field(default_factory=list)

    @field_validator("statement_origin", mode="before")
    @classmethod
    def _default_statement_origin(cls, value: object) -> object:
        return _coerce_statement_origin(value)

    @field_validator("time_limit", mode="before")
    @classmethod
    def _default_time_limit(cls, value: object) -> str:
        return _coerce_not_specified(value)


class ClinicalThreshold(_StrictOutputModel):
    """Quantitative threshold or measurement preserving exact operators, numbers, and units."""

    threshold_id: Optional[str] = None
    metric_name: str = Field(..., min_length=1)
    operator: ComparisonOperator = "not_specified"
    value: str = NOT_SPECIFIED
    unit: str = NOT_SPECIFIED
    raw_expression: str = Field(
        ...,
        min_length=1,
        description="Exact numerical/unit/operator/time-limit expression from the policy.",
    )
    requirement_level: RequirementStrength = RequirementStrength.MANDATORY
    statement_origin: StatementOrigin = StatementOrigin.NOT_SPECIFIED
    evidence: list[Evidence] = Field(default_factory=list)

    @field_validator("statement_origin", mode="before")
    @classmethod
    def _default_statement_origin(cls, value: object) -> object:
        return _coerce_statement_origin(value)

    @field_validator("value", "unit", mode="before")
    @classmethod
    def _default_threshold_fields(cls, value: object) -> str:
        return _coerce_not_specified(value)


class PolicyMetadata(_StrictOutputModel):
    """Document-level identification and jurisdiction metadata."""

    policy_id: str = NOT_SPECIFIED
    payer_name: str = NOT_SPECIFIED
    payer_type: PayerJurisdiction = PayerJurisdiction.NOT_SPECIFIED
    policy_title: str = NOT_SPECIFIED
    procedure_name: str = NOT_SPECIFIED
    procedure_codes: list[str] = Field(
        default_factory=list,
        description="Explicit CPT/HCPCS/ICD procedure codes listed in the policy (Module 3 hook).",
    )
    policy_version: str = NOT_SPECIFIED
    effective_date: str = NOT_SPECIFIED
    source_document_name: str = NOT_SPECIFIED
    medicare_reference_only: bool = Field(
        default=False,
        description="True when a non-Medicare payer merely cites Medicare LCD/NCD as reference.",
    )
    evidence: list[Evidence] = Field(default_factory=list)

    @field_validator(
        "policy_id",
        "payer_name",
        "policy_title",
        "procedure_name",
        "policy_version",
        "effective_date",
        "source_document_name",
        mode="before",
    )
    @classmethod
    def _default_metadata_strings(cls, value: object) -> str:
        return _coerce_not_specified(value)


class CoverageInformation(_StrictOutputModel):
    """Coverage determination, conditions, and medical necessity requirements."""

    status: CoverageStatus = CoverageStatus.NOT_SPECIFIED
    summary: str = NOT_SPECIFIED
    conditions: list[EvidencedCondition] = Field(default_factory=list)
    medical_necessity_requirements: list[EvidencedCondition] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)

    @field_validator("summary", mode="before")
    @classmethod
    def _default_summary(cls, value: object) -> str:
        return _coerce_not_specified(value)


class ClinicalCriteria(_StrictOutputModel):
    """Structured clinical eligibility criteria extracted from the policy."""

    required_symptoms: list[ClinicalCriterionItem] = Field(default_factory=list)
    required_diagnoses: list[ClinicalCriterionItem] = Field(default_factory=list)
    symptom_duration: str = NOT_SPECIFIED
    symptom_duration_evidence: list[Evidence] = Field(default_factory=list)
    previous_treatments_required: list[ClinicalCriterionItem] = Field(default_factory=list)
    thresholds_and_measurements: list[ClinicalThreshold] = Field(default_factory=list)
    other_eligibility_requirements: list[ClinicalCriterionItem] = Field(default_factory=list)

    @field_validator("symptom_duration", mode="before")
    @classmethod
    def _default_duration(cls, value: object) -> str:
        return _coerce_not_specified(value)


class AuthorizationRequirements(_StrictOutputModel):
    """Prior authorization rules, documentation needs, and exceptions."""

    required: AuthorizationRequiredStatus = AuthorizationRequiredStatus.NOT_SPECIFIED
    conditions: list[EvidencedCondition] = Field(default_factory=list)
    documentation_requirements: list[EvidencedCondition] = Field(default_factory=list)
    exceptions: list[EvidencedCondition] = Field(default_factory=list)
    turnaround_or_validity: str = NOT_SPECIFIED
    evidence: list[Evidence] = Field(default_factory=list)

    @field_validator("turnaround_or_validity", mode="before")
    @classmethod
    def _default_turnaround(cls, value: object) -> str:
        return _coerce_not_specified(value)


class Exclusion(_StrictOutputModel):
    """Non-covered situations, contraindications, limitations, and special exceptions."""

    exclusion_id: Optional[str] = None
    category: ExclusionCategory = "not_specified"
    description: str = Field(..., min_length=1)
    exceptions: list[str] = Field(default_factory=list)
    statement_origin: StatementOrigin = StatementOrigin.NOT_SPECIFIED
    evidence: list[Evidence] = Field(default_factory=list)

    @field_validator("statement_origin", mode="before")
    @classmethod
    def _default_statement_origin(cls, value: object) -> object:
        return _coerce_statement_origin(value)


class PaymentCondition(_StrictOutputModel):
    """Reimbursement rules, billing requirements, frequency limits, and payment restrictions."""

    payment_id: Optional[str] = None
    category: PaymentCategory = "not_specified"
    description: str = Field(..., min_length=1)
    billing_codes: list[str] = Field(default_factory=list)
    frequency_limit: str = NOT_SPECIFIED
    requirement_level: RequirementStrength = RequirementStrength.MANDATORY
    statement_origin: StatementOrigin = StatementOrigin.NOT_SPECIFIED
    evidence: list[Evidence] = Field(default_factory=list)

    @field_validator("statement_origin", mode="before")
    @classmethod
    def _default_statement_origin(cls, value: object) -> object:
        return _coerce_statement_origin(value)

    @field_validator("frequency_limit", mode="before")
    @classmethod
    def _default_freq(cls, value: object) -> str:
        return _coerce_not_specified(value)


class ManualReviewFlag(_StrictOutputModel):
    """Flags ambiguities, contradictions, missing evidence, or jurisdiction caveats."""

    flag_id: Optional[str] = None
    reason: ReviewFlagReason
    severity: AmbiguitySeverity = AmbiguitySeverity.MEDIUM
    field_path: str = NOT_SPECIFIED
    description: str = Field(..., min_length=1)
    conflicting_statements: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)

    @field_validator("field_path", mode="before")
    @classmethod
    def _default_field_path(cls, value: object) -> str:
        return _coerce_not_specified(value)


class ExtractionAuditMetadata(_StrictOutputModel):
    """Pipeline execution and grounding metadata for Module 2 and audit trails."""

    schema_version: str = "1.0.0"
    prompt_version: str = "1.0.0"
    model_name: str = NOT_SPECIFIED
    extracted_at_utc: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    caller_metadata_provided: bool = False
    evidence_grounded_count: int = Field(default=0, ge=0)
    evidence_exact_match_count: int = Field(default=0, ge=0)
    evidence_normalized_match_count: int = Field(default=0, ge=0)
    evidence_unverified_count: int = Field(default=0, ge=0)


class ExtractedPolicy(_StrictOutputModel):
    """Complete structured representation of an extracted healthcare insurance policy."""

    metadata: PolicyMetadata = Field(default_factory=PolicyMetadata)
    coverage: CoverageInformation = Field(default_factory=CoverageInformation)
    clinical_criteria: ClinicalCriteria = Field(default_factory=ClinicalCriteria)
    authorization: AuthorizationRequirements = Field(default_factory=AuthorizationRequirements)
    exclusions: list[Exclusion] = Field(default_factory=list)
    payment_conditions: list[PaymentCondition] = Field(default_factory=list)
    manual_review_flags: list[ManualReviewFlag] = Field(default_factory=list)
    requires_manual_review: bool = False
    extraction_audit: Optional[ExtractionAuditMetadata] = None
