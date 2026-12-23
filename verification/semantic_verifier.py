"""Groq-powered semantic evidence verifier for PolicyGraph Sentinel Module 2."""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Literal, Optional

import groq
from groq import Groq
from pydantic import ValidationError

from extraction.policy_extractor import (
    ChatCompletionsClientProtocol,
    ExtractorConfig,
    PolicyConfigurationError,
    _is_response_format_unsupported_error,
    _is_retryable_api_error,
    _parse_json_object,
)
from verification.verification_prompt import (
    build_semantic_verification_messages,
    build_verification_repair_messages,
)
from verification.verification_schema import (
    ContradictionResult,
    EvidenceMatchResult,
    SemanticVerificationLLMResponse,
    SemanticVerificationResult,
    VerificationStatus,
)

logger = logging.getLogger(__name__)


class VerificationError(Exception):
    """Base exception for Module 2 verification failures."""


class VerificationConfigurationError(VerificationError):
    """Raised when Groq credentials or verifier configuration are missing/invalid."""


class VerificationLLMAPIError(VerificationError):
    """Raised when Groq API calls fail after exhausting retries."""


class VerificationValidationError(VerificationError):
    """Raised when LLM verification output fails JSON or Pydantic validation."""


def _build_verification_response_format(
    mode: Literal["json_schema", "json_object"],
) -> dict[str, Any]:
    if mode == "json_schema":
        return {
            "type": "json_schema",
            "json_schema": {
                "name": "semantic_verification_result",
                "description": "Structured claim-to-evidence semantic verification result.",
                "schema": SemanticVerificationLLMResponse.model_json_schema(),
            },
        }
    return {"type": "json_object"}


class SemanticVerifier:
    """Uses Groq LLM inference to verify whether matched evidence semantically supports a claim."""

    def __init__(
        self,
        config: Optional[ExtractorConfig] = None,
        client: Optional[ChatCompletionsClientProtocol] = None,
        env_file: Optional[str] = None,
    ) -> None:
        try:
            self.config = config or ExtractorConfig.from_env(env_file=env_file)
        except PolicyConfigurationError as exc:
            raise VerificationConfigurationError(str(exc)) from exc

        if client is not None:
            self._client: ChatCompletionsClientProtocol = client
        else:
            api_key = (self.config.api_key or "").strip()
            if not api_key or api_key == "your_groq_api_key_here":
                raise VerificationConfigurationError(
                    "GROQ_API_KEY is missing or unconfigured. Set GROQ_API_KEY in your .env file "
                    "or environment variables."
                )
            self._client = Groq(
                api_key=api_key,
                timeout=self.config.timeout_seconds,
                max_retries=0,
            )

    def verify_statement(
        self,
        statement_id: str,
        statement_text: str,
        evidence_matches: list[EvidenceMatchResult],
        category: str = "not_specified",
        requirement_level: str = "not_specified",
        statement_origin: str = "not_specified",
        surrounding_context: Optional[str] = None,
    ) -> tuple[SemanticVerificationResult, list[ContradictionResult]]:
        """Verify semantic support for one statement against matched evidence quotations."""
        verified_matches = [m for m in evidence_matches if m.verified_in_source]
        if not verified_matches:
            reason = (
                "No supporting evidence quotation was attached to this statement."
                if not evidence_matches
                else "Cited evidence quotation(s) could not be located in the original policy text."
            )
            return (
                SemanticVerificationResult(
                    statement_id=statement_id,
                    verification_status=VerificationStatus.INSUFFICIENT,
                    explanation=reason,
                    missing_points=[reason],
                    confidence_score=None,
                    confidence_is_calibrated=False,
                    requires_manual_review=True,
                ),
                [],
            )

        evidence_blocks: list[dict[str, object]] = [
            {
                "evidence_id": m.evidence_id or f"EV-{idx}",
                "quote": m.original_quote,
                "match_type": m.match_type,
                "page_number": m.page_number,
                "section": m.section,
            }
            for idx, m in enumerate(verified_matches, start=1)
        ]

        messages = build_semantic_verification_messages(
            statement_id=statement_id,
            statement_text=statement_text,
            category=category,
            requirement_level=requirement_level,
            statement_origin=statement_origin,
            evidence_blocks=evidence_blocks,
            surrounding_context=surrounding_context,
        )

        active_format: Literal["json_schema", "json_object"] = (
            "json_object"
            if self.config.response_format_mode == "json_object"
            else "json_schema"
        )

        last_validation_error: Optional[Exception] = None
        last_api_error: Optional[Exception] = None

        for attempt in range(self.config.max_retries):
            try:
                raw_content = self._call_llm(
                    messages=messages,
                    response_format_mode=active_format,
                )
            except groq.BadRequestError as exc:
                if (
                    self.config.response_format_mode == "auto"
                    and active_format == "json_schema"
                    and _is_response_format_unsupported_error(exc)
                ):
                    logger.warning(
                        "Model %s does not support json_schema response_format for verification; "
                        "falling back to json_object.",
                        self.config.model,
                    )
                    active_format = "json_object"
                    if attempt < self.config.max_retries - 1:
                        continue
                raise VerificationLLMAPIError("Groq rejected verification request.") from exc
            except (groq.AuthenticationError, groq.PermissionDeniedError) as exc:
                raise VerificationConfigurationError(
                    "Groq authentication/permission failed; verify GROQ_API_KEY configuration."
                ) from exc
            except groq.GroqError as exc:
                last_api_error = exc
                if _is_retryable_api_error(exc) and attempt < self.config.max_retries - 1:
                    self._sleep_backoff(attempt)
                    continue
                raise VerificationLLMAPIError(
                    f"Groq verification API call failed after {attempt + 1} attempt(s): "
                    f"{type(exc).__name__}"
                ) from exc

            try:
                payload = _parse_json_object(raw_content)
                llm_resp = SemanticVerificationLLMResponse.model_validate(payload)
                semantic_result = SemanticVerificationResult(
                    statement_id=statement_id,
                    verification_status=llm_resp.verification_status,
                    explanation=llm_resp.explanation,
                    supporting_points=llm_resp.supporting_points,
                    missing_points=llm_resp.missing_points,
                    conflicting_points=llm_resp.conflicting_points,
                    confidence_score=llm_resp.confidence_score,
                    confidence_is_calibrated=False,
                    requires_manual_review=llm_resp.requires_manual_review,
                    statement_origin_assessment=llm_resp.statement_origin_assessment,
                )
                llm_contradictions = [
                    ContradictionResult(
                        statement_id=statement_id,
                        discrepancy_type=item.discrepancy_type,
                        extracted_value=item.extracted_value,
                        evidence_value=item.evidence_value,
                        explanation=item.explanation,
                        severity=item.severity,
                        is_genuine_contradiction=item.is_genuine_contradiction,
                    )
                    for item in llm_resp.discrepancies
                ]
                return semantic_result, llm_contradictions
            except (json.JSONDecodeError, ValidationError, ValueError) as exc:
                last_validation_error = exc
                logger.warning(
                    "Verification response validation failed on attempt %d/%d: %s",
                    attempt + 1,
                    self.config.max_retries,
                    exc,
                )
                if attempt < self.config.max_retries - 1:
                    messages = build_verification_repair_messages(
                        previous_messages=messages,
                        invalid_response=raw_content,
                        error_detail=str(exc),
                    )
                    continue

        if last_validation_error is not None:
            raise VerificationValidationError(
                f"Failed to produce valid SemanticVerificationLLMResponse after "
                f"{self.config.max_retries} attempt(s): {last_validation_error}"
            ) from last_validation_error

        raise VerificationLLMAPIError(
            f"Verification failed after {self.config.max_retries} attempt(s): "
            f"{type(last_api_error).__name__ if last_api_error else 'unknown error'}"
        )

    def _call_llm(
        self,
        messages: list[dict[str, str]],
        response_format_mode: Literal["json_schema", "json_object"],
    ) -> str:
        response = self._client.chat.completions.create(
            model=self.config.model,
            messages=messages,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
            response_format=_build_verification_response_format(response_format_mode),
        )
        choices = getattr(response, "choices", None) or []
        if not choices:
            raise ValueError("Groq verification response contained no choices.")
        message = getattr(choices[0], "message", None)
        content = getattr(message, "content", None)
        if content is None:
            raise ValueError("Groq verification response choice contained null content.")
        return str(content)

    def _sleep_backoff(self, attempt: int) -> None:
        delay = self.config.backoff_base_seconds * (2**attempt)
        if delay > 0:
            time.sleep(delay)
