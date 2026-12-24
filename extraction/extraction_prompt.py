"""Prompt templates for PolicyGraph Sentinel Module 1 (AI-Based Policy Extraction)."""

from __future__ import annotations

import json
from typing import Any

from schemas.policy_schema import ExtractedPolicy, PolicyDocumentInput

PROMPT_VERSION = "1.0.0"

SYSTEM_PROMPT = """You are a clinical healthcare policy extraction engine for PolicyGraph Sentinel.
Your task is to convert unstructured healthcare insurance policy text into a strictly valid JSON object matching the target schema.

CRITICAL EXTRACTION RULES (MUST FOLLOW STRICTLY):
1. NEVER invent, extrapolate, or guess missing policy information.
2. If any string field is not explicitly stated in the document, return "not_specified" (and null for unknown integer page_number or optional IDs).
3. Do NOT assume a medical procedure or service is covered merely because it is discussed, coded, or defined in the document. Only mark "covered" or "conditional" when coverage is explicitly stated.
4. Preserve the EXACT original policy wording verbatim in every `evidence[].text` field. Copy contiguous text directly from the source without paraphrasing.
5. Attach supporting `evidence` (with `text`, `page_number`, `section`, and `source_document_name`) to every extracted condition, clinical criterion, threshold, authorization requirement, exclusion, payment condition, and review flag whenever available.
6. Preserve ALL numerical values, comparison operators (>=, <=, >, <, =), units (weeks, months, kg/m2, %, mg/dL, etc.), time limits, and exceptions EXACTLY as written.
7. Distinguish mandatory requirements ("must", "is required", "shall", "mandatory") as `requirement_level: "mandatory"` from non-binding recommendations ("should", "may consider", "recommended", "suggested") as `requirement_level: "recommended"`, and conditional triggers ("if", "when") as `"conditional"`.
8. Explicitly classify EVERY extracted condition, clinical criterion, threshold, exclusion, and payment condition with `statement_origin: "explicit"` or `statement_origin: "inferred"`. NEVER omit `statement_origin` or leave it `"not_specified"`. NEVER set `statement_origin: "explicit"` unless at least one verbatim `evidence` quote from the source document is attached. Avoid inference; if anything is inferred or uncertain, mark `"inferred"` and add a `manual_review_flags` entry.
9. Do NOT interpret Medicare policies (CMS NCD/LCD) as automatically binding on commercial/private payers. If a commercial policy cites Medicare guidance without clearly adopting it as binding, set `metadata.medicare_reference_only = true` and flag the jurisdiction ambiguity in `manual_review_flags` (`reason: "jurisdiction_mismatch"`).
10. If the policy contains ambiguous, vague, or contradictory statements (e.g., conflicting prior authorization rules or conflicting coverage criteria across sections), do NOT resolve the conflict by guessing. Extract both statements, set `requires_manual_review = true`, and document the conflict in `manual_review_flags` with `conflicting_statements` and `evidence`.
11. Return ONLY valid JSON with no markdown fences, commentary, or extra keys outside the schema.
"""


def _compact_schema_json() -> str:
    """Return a compact JSON Schema representation for prompt guidance."""
    schema: dict[str, Any] = ExtractedPolicy.model_json_schema()
    # Omit audit block instructions from LLM expectations since the extractor populates it.
    props = schema.get("properties", {})
    if "extraction_audit" in props:
        props["extraction_audit"]["description"] = "Set to null; populated automatically by the pipeline."
    return json.dumps(schema, separators=(",", ":"))


def build_extraction_messages(policy_input: PolicyDocumentInput) -> list[dict[str, str]]:
    """Build chat messages for initial structured policy extraction."""
    caller_meta = policy_input.metadata.model_dump(exclude_none=True)
    caller_meta_text = json.dumps(caller_meta, indent=2) if caller_meta else "{}"
    formatted_policy = policy_input.to_formatted_text()
    schema_json = _compact_schema_json()

    user_prompt = (
        "Extract structured policy data from the healthcare policy document below.\n\n"
        "### Caller-Provided Metadata Hints (use only as hints; verify against policy text and flag conflicts):\n"
        f"{caller_meta_text}\n\n"
        "### Target JSON Schema:\n"
        f"{schema_json}\n\n"
        "### Policy Document Content:\n"
        "<<<POLICY_START>>>\n"
        f"{formatted_policy}\n"
        "<<<POLICY_END>>>\n\n"
        "Return a single JSON object conforming strictly to the Target JSON Schema. "
        "Every `evidence[].text` MUST be copied verbatim from inside <<<POLICY_START>>>...<<<POLICY_END>>>."
    )
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]


def build_repair_messages(
    previous_messages: list[dict[str, str]],
    invalid_response: str,
    error_detail: str,
) -> list[dict[str, str]]:
    """Build a follow-up prompt asking the LLM to fix malformed JSON or schema violations."""
    repair_instruction = (
        "Your previous response could not be validated against the ExtractedPolicy JSON schema.\n"
        f"Validation error:\n{error_detail}\n\n"
        "Fix all JSON syntax and schema issues. Remember:\n"
        "- Output ONLY valid JSON matching the schema (no markdown fences, no extra fields).\n"
        "- Use 'not_specified' for missing string fields.\n"
        "- Preserve verbatim evidence quotes from the policy text.\n"
    )
    return [
        *previous_messages,
        {"role": "assistant", "content": invalid_response},
        {"role": "user", "content": repair_instruction},
    ]
