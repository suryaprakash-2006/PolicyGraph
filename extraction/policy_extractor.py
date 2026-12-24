"""Groq-powered LLM policy extraction service for PolicyGraph Sentinel Module 1."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass
from typing import Any, Literal, Optional, Protocol

import groq
from dotenv import load_dotenv
from groq import Groq
from pydantic import ValidationError

from extraction.extraction_prompt import (
    PROMPT_VERSION,
    build_extraction_messages,
    build_repair_messages,
)
from schemas.policy_schema import (
    NOT_SPECIFIED,
    AmbiguitySeverity,
    Evidence,
    EvidenceMatchType,
    ExtractedPolicy,
    ExtractionAuditMetadata,
    ManualReviewFlag,
    PolicyDocumentInput,
    PolicyInputMetadata,
    ReviewFlagReason,
    StatementOrigin,
)

logger = logging.getLogger(__name__)

ResponseFormatMode = Literal["auto", "json_schema", "json_object"]


class PolicyExtractionError(Exception):
    """Base exception for Module 1 extraction failures."""


class PolicyConfigurationError(PolicyExtractionError):
    """Raised when required configuration or credentials are missing/invalid."""


class PolicyLLMAPIError(PolicyExtractionError):
    """Raised when Groq API calls fail after exhausting retries."""


class PolicyValidationError(PolicyExtractionError):
    """Raised when LLM output cannot be parsed or validated against ExtractedPolicy."""


class ChatCompletionsClientProtocol(Protocol):
    """Minimal structural protocol matching `groq.Groq` for dependency injection and testing."""

    chat: Any


@dataclass(frozen=True)
class ExtractorConfig:
    """Configuration for `PolicyExtractor`, typically loaded from `.env`."""

    api_key: Optional[str] = None
    model: str = "llama-3.3-70b-versatile"
    temperature: float = 0.0
    response_format_mode: ResponseFormatMode = "auto"
    max_retries: int = 3
    timeout_seconds: float = 60.0
    max_tokens: int = 4096
    backoff_base_seconds: float = 1.0

    def __post_init__(self) -> None:
        if not (0.0 <= self.temperature <= 2.0):
            raise PolicyConfigurationError(
                f"GROQ_TEMPERATURE must be between 0.0 and 2.0, got {self.temperature}."
            )
        if self.max_retries < 1:
            raise PolicyConfigurationError(
                f"GROQ_MAX_RETRIES must be >= 1, got {self.max_retries}."
            )
        if self.timeout_seconds <= 0:
            raise PolicyConfigurationError(
                f"GROQ_TIMEOUT_SECONDS must be > 0, got {self.timeout_seconds}."
            )
        if self.max_tokens < 1:
            raise PolicyConfigurationError(
                f"GROQ_MAX_TOKENS must be >= 1, got {self.max_tokens}."
            )
        if self.response_format_mode not in ("auto", "json_schema", "json_object"):
            raise PolicyConfigurationError(
                f"GROQ_RESPONSE_FORMAT must be 'auto', 'json_schema', or 'json_object', "
                f"got {self.response_format_mode!r}."
            )

    @classmethod
    def from_env(cls, env_file: Optional[str] = None) -> "ExtractorConfig":
        """Load extractor configuration from environment variables and optional `.env` file."""
        load_dotenv(dotenv_path=env_file, override=False)

        def _parse_float(name: str, default: float) -> float:
            raw = os.getenv(name)
            if raw is None or not raw.strip():
                return default
            try:
                return float(raw)
            except ValueError as exc:
                raise PolicyConfigurationError(f"Invalid float for {name}: {raw!r}") from exc

        def _parse_int(name: str, default: int) -> int:
            raw = os.getenv(name)
            if raw is None or not raw.strip():
                return default
            try:
                return int(raw)
            except ValueError as exc:
                raise PolicyConfigurationError(f"Invalid integer for {name}: {raw!r}") from exc

        fmt_raw = (os.getenv("GROQ_RESPONSE_FORMAT") or "auto").strip().lower()
        return cls(
            api_key=os.getenv("GROQ_API_KEY"),
            model=(os.getenv("GROQ_MODEL") or "llama-3.3-70b-versatile").strip(),
            temperature=_parse_float("GROQ_TEMPERATURE", 0.0),
            response_format_mode=fmt_raw,  # type: ignore[arg-type]
            max_retries=_parse_int("GROQ_MAX_RETRIES", 3),
            timeout_seconds=_parse_float("GROQ_TIMEOUT_SECONDS", 60.0),
            max_tokens=_parse_int("GROQ_MAX_TOKENS", 4096),
        )


def _strip_markdown_fences(raw_text: str) -> str:
    """Remove surrounding markdown code fences if a model wraps JSON in ```json ... ```."""
    stripped = raw_text.strip()
    fence_match = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```$", stripped, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        return fence_match.group(1).strip()
    return stripped


def _parse_json_object(raw_content: str) -> dict[str, Any]:
    """Parse raw LLM output into a JSON dictionary."""
    if not raw_content or not raw_content.strip():
        raise json.JSONDecodeError("Empty LLM response", raw_content or "", 0)

    cleaned = _strip_markdown_fences(raw_content)
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError(f"Expected top-level JSON object, got {type(parsed).__name__}.")
    return parsed


def _build_response_format(mode: Literal["json_schema", "json_object"]) -> dict[str, Any]:
    """Build Groq `response_format` payload."""
    if mode == "json_schema":
        return {
            "type": "json_schema",
            "json_schema": {
                "name": "extracted_policy",
                "description": "Structured healthcare insurance policy extraction output.",
                "schema": ExtractedPolicy.model_json_schema(),
            },
        }
    return {"type": "json_object"}


def _is_response_format_unsupported_error(exc: Exception) -> bool:
    """Detect Groq 400 errors caused by a model not supporting `json_schema`."""
    message = str(exc).lower()
    return any(
        token in message
        for token in ("json_schema", "response_format", "structured output", "not supported")
    )


def _is_retryable_api_error(exc: Exception) -> bool:
    """Return True for transient Groq API / transport errors that merit retrying."""
    if isinstance(
        exc,
        (
            groq.APIConnectionError,
            groq.APITimeoutError,
            groq.RateLimitError,
            groq.InternalServerError,
        ),
    ):
        return True
    if isinstance(exc, groq.APIStatusError):
        status_code = getattr(exc, "status_code", None)
        return status_code in (408, 409, 429) or (isinstance(status_code, int) and status_code >= 500)
    return False


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class PolicyExtractor:
    """Extracts structured `ExtractedPolicy` JSON from unstructured healthcare policy text."""

    def __init__(
        self,
        config: Optional[ExtractorConfig] = None,
        client: Optional[ChatCompletionsClientProtocol] = None,
        env_file: Optional[str] = None,
    ) -> None:
        self.config = config or ExtractorConfig.from_env(env_file=env_file)
        if client is not None:
            self._client: ChatCompletionsClientProtocol = client
        else:
            api_key = (self.config.api_key or "").strip()
            if not api_key or api_key == "your_groq_api_key_here":
                raise PolicyConfigurationError(
                    "GROQ_API_KEY is missing or unconfigured. Set GROQ_API_KEY in your .env file "
                    "or environment variables."
                )
            self._client = Groq(
                api_key=api_key,
                timeout=self.config.timeout_seconds,
                max_retries=0,  # Retries are managed explicitly by PolicyExtractor.
            )
        self.last_usage: dict[str, int] | None = None

    def extract(
        self,
        policy_input: PolicyDocumentInput | str,
        metadata: Optional[PolicyInputMetadata] = None,
    ) -> ExtractedPolicy:
        """Run LLM extraction, validate with Pydantic, and ground evidence against source text."""
        if isinstance(policy_input, str):
            doc_input = PolicyDocumentInput(
                metadata=metadata or PolicyInputMetadata(),
                raw_text=policy_input,
            )
        else:
            doc_input = policy_input
            if metadata is not None:
                merged_meta = doc_input.metadata.model_dump(exclude_none=True)
                merged_meta.update(metadata.model_dump(exclude_none=True))
                doc_input = doc_input.model_copy(
                    update={"metadata": PolicyInputMetadata(**merged_meta)}
                )

        messages = build_extraction_messages(doc_input)
        active_format: Literal["json_schema", "json_object"] = (
            "json_object"
            if self.config.response_format_mode == "json_object"
            else "json_schema"
        )

        last_validation_error: Optional[Exception] = None
        last_api_error: Optional[Exception] = None

        for attempt in range(self.config.max_retries):
            try:
                raw_content = self._call_llm(messages=messages, response_format_mode=active_format)
            except groq.BadRequestError as exc:
                if (
                    self.config.response_format_mode == "auto"
                    and active_format == "json_schema"
                    and _is_response_format_unsupported_error(exc)
                ):
                    logger.warning(
                        "Model %s does not support json_schema response_format; "
                        "falling back to json_object.",
                        self.config.model,
                    )
                    active_format = "json_object"
                    if attempt < self.config.max_retries - 1:
                        continue
                raise PolicyLLMAPIError(f"Groq rejected request: {exc}") from exc
            except (groq.AuthenticationError, groq.PermissionDeniedError) as exc:
                raise PolicyConfigurationError(
                    f"Groq authentication/permission failed: {exc}"
                ) from exc
            except groq.GroqError as exc:
                last_api_error = exc
                if _is_retryable_api_error(exc) and attempt < self.config.max_retries - 1:
                    self._sleep_backoff(attempt)
                    continue
                raise PolicyLLMAPIError(
                    f"Groq API call failed after {attempt + 1} attempt(s): {exc}"
                ) from exc

            try:
                payload = _parse_json_object(raw_content)
                extracted = ExtractedPolicy.model_validate(payload)
                return self._post_process(extracted=extracted, doc_input=doc_input)
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                last_validation_error = exc
                logger.warning(
                    "Extraction validation failed on attempt %d/%d: %s",
                    attempt + 1,
                    self.config.max_retries,
                    exc,
                )
                if attempt < self.config.max_retries - 1:
                    messages = build_repair_messages(
                        previous_messages=messages,
                        invalid_response=raw_content,
                        error_detail=str(exc),
                    )
                    continue

        if last_validation_error is not None:
            raise PolicyValidationError(
                f"Failed to produce valid ExtractedPolicy JSON after {self.config.max_retries} "
                f"attempt(s): {last_validation_error}"
            ) from last_validation_error

        raise PolicyLLMAPIError(
            f"Extraction failed after {self.config.max_retries} attempt(s): {last_api_error}"
        )

    def _call_llm(
        self,
        messages: list[dict[str, str]],
        response_format_mode: Literal["json_schema", "json_object"],
    ) -> str:
        """Execute a single chat completion call against the Groq SDK."""
        response = self._client.chat.completions.create(
            model=self.config.model,
            messages=messages,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
            response_format=_build_response_format(response_format_mode),
        )
        usage = getattr(response, "usage", None)
        if usage is not None:
            self.last_usage = {
                "prompt_tokens": int(getattr(usage, "prompt_tokens", 0) or 0),
                "completion_tokens": int(getattr(usage, "completion_tokens", 0) or 0),
                "total_tokens": int(getattr(usage, "total_tokens", 0) or 0),
            }
        else:
            self.last_usage = None
        choices = getattr(response, "choices", None) or []
        if not choices:
            raise ValueError("Groq response contained no choices.")
        message = getattr(choices[0], "message", None)
        content = getattr(message, "content", None)
        if content is None:
            raise ValueError("Groq response choice contained null content.")
        return str(content)

    def _sleep_backoff(self, attempt: int) -> None:
        delay = self.config.backoff_base_seconds * (2**attempt)
        if delay > 0:
            time.sleep(delay)

    def _post_process(
        self,
        extracted: ExtractedPolicy,
        doc_input: PolicyDocumentInput,
    ) -> ExtractedPolicy:
        """Reconcile caller metadata, assign deterministic IDs, and ground evidence quotes."""
        formatted_source = doc_input.to_formatted_text()
        raw_source = doc_input.raw_text or formatted_source
        normalized_source = _normalize_whitespace(formatted_source)

        review_flags = list(extracted.manual_review_flags)

        # 1. Reconcile caller-provided metadata without silently hiding conflicts.
        caller_meta = doc_input.metadata
        caller_provided = any(
            v is not None for v in caller_meta.model_dump(exclude_none=True).values()
        )
        meta = extracted.metadata
        meta_updates: dict[str, Any] = {}
        for field_name in (
            "policy_id",
            "payer_name",
            "policy_title",
            "procedure_name",
            "policy_version",
            "effective_date",
            "source_document_name",
        ):
            caller_val = getattr(caller_meta, field_name)
            extracted_val = getattr(meta, field_name)
            if caller_val:
                if extracted_val == NOT_SPECIFIED:
                    meta_updates[field_name] = caller_val
                elif caller_val.strip().lower() != str(extracted_val).strip().lower():
                    review_flags.append(
                        ManualReviewFlag(
                            reason=ReviewFlagReason.METADATA_CONFLICT,
                            severity=AmbiguitySeverity.MEDIUM,
                            field_path=f"metadata.{field_name}",
                            description=(
                                f"Caller metadata '{caller_val}' differs from extracted value "
                                f"'{extracted_val}'."
                            ),
                            conflicting_statements=[caller_val, str(extracted_val)],
                        )
                    )
        if caller_meta.payer_type is not None:
            if meta.payer_type.value == NOT_SPECIFIED:
                meta_updates["payer_type"] = caller_meta.payer_type
            elif meta.payer_type != caller_meta.payer_type:
                review_flags.append(
                    ManualReviewFlag(
                        reason=ReviewFlagReason.METADATA_CONFLICT,
                        severity=AmbiguitySeverity.MEDIUM,
                        field_path="metadata.payer_type",
                        description=(
                            f"Caller payer_type '{caller_meta.payer_type.value}' differs from "
                            f"extracted '{meta.payer_type.value}'."
                        ),
                        conflicting_statements=[
                            caller_meta.payer_type.value,
                            meta.payer_type.value,
                        ],
                    )
                )

        if meta_updates:
            meta = meta.model_copy(update=meta_updates)
            extracted = extracted.model_copy(update={"metadata": meta})

        default_doc_name = meta.source_document_name

        # 2. Ground evidence quotes and assign stable IDs for Modules 2 and 5.
        ev_counter = 0
        grounded_count = 0
        exact_match_count = 0
        normalized_match_count = 0
        unverified_count = 0

        def _ground_evidence_list(
            items: list[Evidence],
            field_path: str,
        ) -> list[Evidence]:
            nonlocal ev_counter, grounded_count, exact_match_count, normalized_match_count, unverified_count
            updated: list[Evidence] = []
            for ev in items:
                ev_counter += 1
                ev_id = ev.evidence_id or f"EV-{ev_counter:03d}"
                doc_name = (
                    ev.source_document_name
                    if ev.source_document_name != NOT_SPECIFIED
                    else default_doc_name
                )
                quote = ev.text
                char_start: Optional[int] = None
                char_end: Optional[int] = None
                verified = False
                match_type: EvidenceMatchType = "unmatched"

                idx = formatted_source.find(quote)
                if idx != -1:
                    char_start = idx
                    char_end = idx + len(quote)
                    verified = True
                    match_type = "exact"
                    exact_match_count += 1
                    grounded_count += 1
                elif raw_source and raw_source != formatted_source and raw_source.find(quote) != -1:
                    # Exact substring in raw_source, but formatted_source offsets differ -> leave offsets None.
                    verified = True
                    match_type = "exact"
                    exact_match_count += 1
                    grounded_count += 1
                else:
                    norm_quote = _normalize_whitespace(quote)
                    if norm_quote and norm_quote in normalized_source:
                        # Normalized-only match: never report exact positional offsets.
                        char_start = None
                        char_end = None
                        verified = True
                        match_type = "normalized_whitespace"
                        normalized_match_count += 1
                        grounded_count += 1

                if not verified:
                    unverified_count += 1
                    review_flags.append(
                        ManualReviewFlag(
                            reason=ReviewFlagReason.MISSING_EVIDENCE,
                            severity=AmbiguitySeverity.MEDIUM,
                            field_path=field_path,
                            description=(
                                f"Evidence quote could not be matched verbatim in source text: "
                                f"{quote[:120]!r}"
                            ),
                            evidence=[
                                ev.model_copy(
                                    update={
                                        "evidence_id": ev_id,
                                        "source_document_name": doc_name,
                                        "char_start": None,
                                        "char_end": None,
                                        "verified_in_source": False,
                                        "match_type": "unmatched",
                                    }
                                )
                            ],
                        )
                    )

                updated.append(
                    ev.model_copy(
                        update={
                            "evidence_id": ev_id,
                            "source_document_name": doc_name,
                            "char_start": char_start,
                            "char_end": char_end,
                            "verified_in_source": verified,
                            "match_type": match_type,
                        }
                    )
                )
            return updated

        def _validate_item_evidence_and_origin(
            origin: StatementOrigin,
            grounded_evidence: list[Evidence],
            field_path: str,
            desc: str,
            needs_review: bool = False,
            review_note: Optional[str] = None,
        ) -> tuple[StatementOrigin, bool]:
            """Enforce missing-evidence flagging and statement-origin validation rules."""
            effective_origin = origin
            effective_needs_review = needs_review

            if len(grounded_evidence) == 0:
                effective_needs_review = True
                review_flags.append(
                    ManualReviewFlag(
                        reason=ReviewFlagReason.MISSING_EVIDENCE,
                        severity=AmbiguitySeverity.HIGH,
                        field_path=field_path,
                        description=f"Extracted item has no supporting evidence: {desc}",
                    )
                )
                if effective_origin == StatementOrigin.EXPLICIT:
                    effective_origin = StatementOrigin.INFERRED
                    review_flags.append(
                        ManualReviewFlag(
                            reason=ReviewFlagReason.INFERRED_CLAIM,
                            severity=AmbiguitySeverity.MEDIUM,
                            field_path=field_path,
                            description=(
                                f"Statement reclassified from 'explicit' to 'inferred' because "
                                f"supporting evidence is absent: {desc}"
                            ),
                        )
                    )

            if effective_origin == StatementOrigin.INFERRED and not (
                len(grounded_evidence) == 0 and origin == StatementOrigin.EXPLICIT
            ):
                effective_needs_review = True
                review_flags.append(
                    ManualReviewFlag(
                        reason=ReviewFlagReason.INFERRED_CLAIM,
                        severity=AmbiguitySeverity.LOW,
                        field_path=field_path,
                        description=f"Statement marked as inferred rather than explicit: {desc}",
                    )
                )
            elif effective_origin == StatementOrigin.NOT_SPECIFIED:
                effective_needs_review = True
                review_flags.append(
                    ManualReviewFlag(
                        reason=ReviewFlagReason.AMBIGUOUS,
                        severity=AmbiguitySeverity.MEDIUM,
                        field_path=field_path,
                        description=(
                            f"Statement origin classification is missing/uncertain ('not_specified'); "
                            f"cannot assume explicit support: {desc}"
                        ),
                    )
                )

            if needs_review:
                already_flagged_ambiguous = any(
                    f.field_path == field_path
                    and f.reason in (ReviewFlagReason.AMBIGUOUS, ReviewFlagReason.CONTRADICTORY)
                    for f in review_flags
                )
                if not already_flagged_ambiguous:
                    review_flags.append(
                        ManualReviewFlag(
                            reason=ReviewFlagReason.AMBIGUOUS,
                            severity=AmbiguitySeverity.MEDIUM,
                            field_path=field_path,
                            description=review_note
                            or f"Condition flagged as uncertain or ambiguous: {desc}",
                            evidence=grounded_evidence,
                        )
                    )

            return effective_origin, effective_needs_review

        # Ground metadata & coverage evidence
        meta = meta.model_copy(
            update={"evidence": _ground_evidence_list(meta.evidence, "metadata.evidence")}
        )

        cov_conditions = []
        for idx, cond in enumerate(extracted.coverage.conditions, start=1):
            path = f"coverage.conditions[{idx - 1}]"
            grounded_ev = _ground_evidence_list(cond.evidence, path)
            new_origin, new_needs_review = _validate_item_evidence_and_origin(
                origin=cond.statement_origin,
                grounded_evidence=grounded_ev,
                field_path=path,
                desc=cond.statement,
                needs_review=cond.needs_manual_review,
                review_note=cond.review_note,
            )
            cov_conditions.append(
                cond.model_copy(
                    update={
                        "condition_id": cond.condition_id or f"COV-COND-{idx:03d}",
                        "statement_origin": new_origin,
                        "needs_manual_review": new_needs_review,
                        "evidence": grounded_ev,
                    }
                )
            )

        med_nec = []
        for idx, cond in enumerate(extracted.coverage.medical_necessity_requirements, start=1):
            path = f"coverage.medical_necessity_requirements[{idx - 1}]"
            grounded_ev = _ground_evidence_list(cond.evidence, path)
            new_origin, new_needs_review = _validate_item_evidence_and_origin(
                origin=cond.statement_origin,
                grounded_evidence=grounded_ev,
                field_path=path,
                desc=cond.statement,
                needs_review=cond.needs_manual_review,
                review_note=cond.review_note,
            )
            med_nec.append(
                cond.model_copy(
                    update={
                        "condition_id": cond.condition_id or f"MED-NEC-{idx:03d}",
                        "statement_origin": new_origin,
                        "needs_manual_review": new_needs_review,
                        "evidence": grounded_ev,
                    }
                )
            )

        coverage = extracted.coverage.model_copy(
            update={
                "conditions": cov_conditions,
                "medical_necessity_requirements": med_nec,
                "evidence": _ground_evidence_list(extracted.coverage.evidence, "coverage.evidence"),
            }
        )

        def _process_criteria_list(
            items: list[Any],
            prefix: str,
            base_path: str,
        ) -> list[Any]:
            result = []
            for idx, item in enumerate(items, start=1):
                path = f"{base_path}[{idx - 1}]"
                grounded_ev = _ground_evidence_list(item.evidence, path)
                new_origin, _ = _validate_item_evidence_and_origin(
                    origin=item.statement_origin,
                    grounded_evidence=grounded_ev,
                    field_path=path,
                    desc=item.description,
                )
                result.append(
                    item.model_copy(
                        update={
                            "criterion_id": item.criterion_id or f"{prefix}-{idx:03d}",
                            "statement_origin": new_origin,
                            "evidence": grounded_ev,
                        }
                    )
                )
            return result

        cc = extracted.clinical_criteria
        thresholds = []
        for idx, th in enumerate(cc.thresholds_and_measurements, start=1):
            path = f"clinical_criteria.thresholds_and_measurements[{idx - 1}]"
            grounded_ev = _ground_evidence_list(th.evidence, path)
            new_origin, _ = _validate_item_evidence_and_origin(
                origin=th.statement_origin,
                grounded_evidence=grounded_ev,
                field_path=path,
                desc=th.raw_expression,
            )
            thresholds.append(
                th.model_copy(
                    update={
                        "threshold_id": th.threshold_id or f"THRESH-{idx:03d}",
                        "statement_origin": new_origin,
                        "evidence": grounded_ev,
                    }
                )
            )

        symptom_duration_ev = _ground_evidence_list(
            cc.symptom_duration_evidence, "clinical_criteria.symptom_duration_evidence"
        )
        if cc.symptom_duration != NOT_SPECIFIED and len(symptom_duration_ev) == 0:
            review_flags.append(
                ManualReviewFlag(
                    reason=ReviewFlagReason.MISSING_EVIDENCE,
                    severity=AmbiguitySeverity.HIGH,
                    field_path="clinical_criteria.symptom_duration",
                    description=(
                        f"Extracted symptom_duration '{cc.symptom_duration}' has no supporting evidence."
                    ),
                )
            )

        clinical_criteria = cc.model_copy(
            update={
                "required_symptoms": _process_criteria_list(
                    cc.required_symptoms, "SYMP", "clinical_criteria.required_symptoms"
                ),
                "required_diagnoses": _process_criteria_list(
                    cc.required_diagnoses, "DIAG", "clinical_criteria.required_diagnoses"
                ),
                "symptom_duration_evidence": symptom_duration_ev,
                "previous_treatments_required": _process_criteria_list(
                    cc.previous_treatments_required,
                    "TX",
                    "clinical_criteria.previous_treatments_required",
                ),
                "thresholds_and_measurements": thresholds,
                "other_eligibility_requirements": _process_criteria_list(
                    cc.other_eligibility_requirements,
                    "ELIG",
                    "clinical_criteria.other_eligibility_requirements",
                ),
            }
        )

        def _process_auth_list(items: list[Any], prefix: str, base_path: str) -> list[Any]:
            result = []
            for idx, item in enumerate(items, start=1):
                path = f"{base_path}[{idx - 1}]"
                grounded_ev = _ground_evidence_list(item.evidence, path)
                new_origin, new_needs_review = _validate_item_evidence_and_origin(
                    origin=item.statement_origin,
                    grounded_evidence=grounded_ev,
                    field_path=path,
                    desc=item.statement,
                    needs_review=item.needs_manual_review,
                    review_note=item.review_note,
                )
                result.append(
                    item.model_copy(
                        update={
                            "condition_id": item.condition_id or f"{prefix}-{idx:03d}",
                            "statement_origin": new_origin,
                            "needs_manual_review": new_needs_review,
                            "evidence": grounded_ev,
                        }
                    )
                )
            return result

        auth = extracted.authorization.model_copy(
            update={
                "conditions": _process_auth_list(
                    extracted.authorization.conditions, "AUTH-COND", "authorization.conditions"
                ),
                "documentation_requirements": _process_auth_list(
                    extracted.authorization.documentation_requirements,
                    "AUTH-DOC",
                    "authorization.documentation_requirements",
                ),
                "exceptions": _process_auth_list(
                    extracted.authorization.exceptions, "AUTH-EXC", "authorization.exceptions"
                ),
                "evidence": _ground_evidence_list(
                    extracted.authorization.evidence, "authorization.evidence"
                ),
            }
        )

        exclusions = []
        for idx, excl in enumerate(extracted.exclusions, start=1):
            path = f"exclusions[{idx - 1}]"
            grounded_ev = _ground_evidence_list(excl.evidence, path)
            new_origin, _ = _validate_item_evidence_and_origin(
                origin=excl.statement_origin,
                grounded_evidence=grounded_ev,
                field_path=path,
                desc=excl.description,
            )
            exclusions.append(
                excl.model_copy(
                    update={
                        "exclusion_id": excl.exclusion_id or f"EXCL-{idx:03d}",
                        "statement_origin": new_origin,
                        "evidence": grounded_ev,
                    }
                )
            )

        payment_conditions = []
        for idx, pay in enumerate(extracted.payment_conditions, start=1):
            path = f"payment_conditions[{idx - 1}]"
            grounded_ev = _ground_evidence_list(pay.evidence, path)
            new_origin, _ = _validate_item_evidence_and_origin(
                origin=pay.statement_origin,
                grounded_evidence=grounded_ev,
                field_path=path,
                desc=pay.description,
            )
            payment_conditions.append(
                pay.model_copy(
                    update={
                        "payment_id": pay.payment_id or f"PAY-{idx:03d}",
                        "statement_origin": new_origin,
                        "evidence": grounded_ev,
                    }
                )
            )

        final_flags = []
        for idx, flag in enumerate(review_flags, start=1):
            final_flags.append(
                flag.model_copy(
                    update={
                        "flag_id": flag.flag_id or f"FLAG-{idx:03d}",
                        # Avoid recursive flag generation for flag evidence; still assign ID/doc.
                        "evidence": [
                            ev.model_copy(
                                update={
                                    "evidence_id": ev.evidence_id or f"EV-FLAG-{idx}-{j}",
                                    "source_document_name": (
                                        ev.source_document_name
                                        if ev.source_document_name != NOT_SPECIFIED
                                        else default_doc_name
                                    ),
                                }
                            )
                            for j, ev in enumerate(flag.evidence, start=1)
                        ],
                    }
                )
            )

        any_condition_review = any(
            c.needs_manual_review
            for c in (
                coverage.conditions
                + coverage.medical_necessity_requirements
                + auth.conditions
                + auth.documentation_requirements
                + auth.exceptions
            )
        )
        requires_review = (
            extracted.requires_manual_review
            or len(final_flags) > 0
            or any_condition_review
        )

        audit = ExtractionAuditMetadata(
            prompt_version=PROMPT_VERSION,
            model_name=self.config.model,
            caller_metadata_provided=caller_provided,
            evidence_grounded_count=grounded_count,
            evidence_exact_match_count=exact_match_count,
            evidence_normalized_match_count=normalized_match_count,
            evidence_unverified_count=unverified_count,
        )

        return ExtractedPolicy(
            metadata=meta,
            coverage=coverage,
            clinical_criteria=clinical_criteria,
            authorization=auth,
            exclusions=exclusions,
            payment_conditions=payment_conditions,
            manual_review_flags=final_flags,
            requires_manual_review=requires_review,
            extraction_audit=audit,
        )
