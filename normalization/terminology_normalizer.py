"""Medical terminology normalization engine for PolicyGraph Sentinel Module 3."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal, Optional

from schemas.policy_schema import NOT_SPECIFIED, ExtractedPolicy, StatementOrigin
from verification.verification_reporter import extract_verifiable_statements
from verification.verification_schema import (
    VerificationReport,
    VerificationResult,
    VerificationStatus,
)
from normalization.normalization_schema import (
    CertaintyStatus,
    NormalizationMethod,
    NormalizationSummary,
    NormalizedPolicyResult,
    NormalizedStatement,
    NormalizedTermMapping,
    PreservedClinicalFeatures,
)
from normalization.terminology_resources import (
    CompiledTerminologyIndex,
    JsonFileTerminologyResource,
    TermLookupMatch,
    TerminologyResource,
    build_default_medical_terminology_resource,
)

_THRESHOLD_RE = re.compile(
    r"(?:(?:>=|<=|>|<|=|at\s+least|more\s+than|greater\s+than|less\s+than|fewer\s+than|up\s+to)\s*)?"
    r"(?<![A-Za-z])\d+(?:\.\d+)?(?:/\d+)?"
    r"(?:\s*(?:%|kg/m\^?2|mg/dl|mmhg|days?|weeks?|months?|years?|points?|vas))?",
    flags=re.IGNORECASE,
)

_NEGATION_RE = re.compile(
    r"\b(?:not\s+required|non-?covered|not|never|no|none|neither|nor|without|excluded|contraindicated|waived)\b",
    flags=re.IGNORECASE,
)

_MANDATORY_RE = re.compile(
    r"\b(?:must|shall|is\s+required|are\s+required|mandatory|required\s+to)\b",
    flags=re.IGNORECASE,
)

_PERMISSIVE_RE = re.compile(
    r"\b(?:may\s+be\s+considered|may\s+consider|may\s+be\s+covered|may(?!\s+not\b)|should|recommended|suggested|optional)\b",
    flags=re.IGNORECASE,
)

_CONDITIONAL_RE = re.compile(
    r"\b(?:only\s+if|only\s+when|when\s+clinically\s+indicated|provided\s+that|subject\s+to|conditionally|when|if)\b",
    flags=re.IGNORECASE,
)

_EXCEPTION_RE = re.compile(
    r"\b(?:unless|except(?:\s+for|\s+when)?|waived\s+for|exempt)\b",
    flags=re.IGNORECASE,
)


_CLASSIFICATION_ORDINAL_RE = re.compile(
    r"\b(?:type|stage|grade|class)\s+\d+\b",
    flags=re.IGNORECASE,
)


def _extract_clinical_features(text: str) -> PreservedClinicalFeatures:
    """Extract structural clinical constraints (thresholds, negation, modality, conditionals)."""
    threshold_source = _CLASSIFICATION_ORDINAL_RE.sub(" ", text)
    thresholds = [m.group(0).strip() for m in _THRESHOLD_RE.finditer(threshold_source)]
    negations = [m.group(0).strip().lower() for m in _NEGATION_RE.finditer(text)]

    # Mask negative auth phrases before modality check so "not required" isn't counted mandatory.
    masked_for_modality = re.sub(r"\bnot\s+required\b", " ", text, flags=re.IGNORECASE)
    has_mandatory = bool(_MANDATORY_RE.search(masked_for_modality))
    has_permissive = bool(_PERMISSIVE_RE.search(masked_for_modality))
    if has_mandatory and has_permissive:
        modality: Literal["mandatory", "permissive", "mixed", "not_specified"] = "mixed"
    elif has_mandatory:
        modality = "mandatory"
    elif has_permissive:
        modality = "permissive"
    else:
        modality = "not_specified"

    conditionals = [m.group(0).strip().lower() for m in _CONDITIONAL_RE.finditer(text)]
    exceptions = [m.group(0).strip().lower() for m in _EXCEPTION_RE.finditer(text)]

    return PreservedClinicalFeatures(
        thresholds_and_numbers=thresholds,
        negation_markers=negations,
        requirement_modality=modality,
        conditional_markers=conditionals,
        exception_markers=exceptions,
        semantics_preserved=True,
    )


def _features_match(a: PreservedClinicalFeatures, b: PreservedClinicalFeatures) -> bool:
    return (
        a.thresholds_and_numbers == b.thresholds_and_numbers
        and a.negation_markers == b.negation_markers
        and a.requirement_modality == b.requirement_modality
        and a.conditional_markers == b.conditional_markers
        and a.exception_markers == b.exception_markers
    )


class TerminologyNormalizer:
    """Normalizes healthcare policy medical terminology while preserving clinical semantics."""

    def __init__(
        self,
        resources: Optional[list[TerminologyResource]] = None,
        include_default_resource: bool = True,
        external_json_paths: Optional[list[Path]] = None,
    ) -> None:
        self._resources: list[TerminologyResource] = []
        if include_default_resource:
            self._resources.append(build_default_medical_terminology_resource())
        if resources:
            self._resources.extend(resources)
        if external_json_paths:
            for path in external_json_paths:
                self._resources.append(JsonFileTerminologyResource(path))
        self._rebuild_index()

    def register_resource(self, resource: TerminologyResource) -> None:
        """Register an additional terminology dictionary/resource and recompile lookup index."""
        self._resources.append(resource)
        self._rebuild_index()

    def load_json_resource(self, path: Path, name: Optional[str] = None) -> None:
        """Load an external JSON terminology resource and recompile lookup index."""
        self.register_resource(JsonFileTerminologyResource(path=path, name=name))

    def _rebuild_index(self) -> None:
        self._index = CompiledTerminologyIndex.from_resources(self._resources)
        keys = sorted(
            self._index.matches_by_key.keys(),
            key=lambda k: (-len(k), k),
        )
        if keys:
            escaped = "|".join(re.escape(k) for k in keys)
            self._term_pattern: Optional[re.Pattern[str]] = re.compile(
                rf"(?<![A-Za-z0-9_])({escaped})(?![A-Za-z0-9_])",
                flags=re.IGNORECASE,
            )
        else:
            self._term_pattern = None

    def normalize_term(self, term: str) -> NormalizedTermMapping:
        """Normalize a standalone medical term or abbreviation."""
        stripped = term.strip()
        if not stripped:
            raise ValueError("Cannot normalize an empty term.")

        candidates = self._index.matches_by_key.get(stripped.lower(), [])
        if not candidates:
            return NormalizedTermMapping(
                original_term=stripped,
                normalized_term=stripped,
                concept_id=None,
                normalization_method=NormalizationMethod.NO_CHANGE,
                certainty_status=CertaintyStatus.UNMAPPED,
                confidence_score=None,
                confidence_is_calibrated=False,
                requires_manual_review=False,
            )

        candidate = candidates[0]
        if candidate.require_uppercase and not stripped.isupper():
            return NormalizedTermMapping(
                original_term=stripped,
                normalized_term=stripped,
                concept_id=None,
                normalization_method=NormalizationMethod.NO_CHANGE,
                certainty_status=CertaintyStatus.UNMAPPED,
                confidence_score=None,
                confidence_is_calibrated=False,
                requires_manual_review=False,
            )

        return self._build_mapping_from_lookup(
            matched_text=stripped,
            candidate=candidate,
            char_start=0,
            char_end=len(stripped),
        )

    def normalize_text(
        self,
        statement_text: str,
        statement_id: str = NOT_SPECIFIED,
        field_path: str = NOT_SPECIFIED,
        category: str = NOT_SPECIFIED,
        code_hints: Optional[list[str]] = None,
    ) -> NormalizedStatement:
        """Normalize medical terminology in a clinical policy statement while preserving meaning."""
        original_features = _extract_clinical_features(statement_text)
        if not self._term_pattern:
            return NormalizedStatement(
                statement_id=statement_id,
                field_path=field_path,
                category=category,
                original_statement=statement_text,
                normalized_statement=statement_text,
                code_hints=list(code_hints or []),
                certainty_status=CertaintyStatus.EXACT,
                preserved_features=original_features,
            )

        mappings: list[NormalizedTermMapping] = []
        replacements: list[tuple[int, int, str]] = []
        review_reasons: list[str] = []

        for match in self._term_pattern.finditer(statement_text):
            matched_text = match.group(1)
            start, end = match.start(1), match.end(1)
            candidates = self._index.matches_by_key.get(matched_text.lower(), [])
            if not candidates:
                continue
            candidate = candidates[0]

            if candidate.require_uppercase and not matched_text.isupper():
                continue

            # Guard lowercase/unit "ms" preceded by a number (milliseconds).
            if matched_text.lower() == "ms" and re.search(r"\d\s*$", statement_text[:start]):
                continue

            mapping = self._build_mapping_from_lookup(
                matched_text=matched_text,
                candidate=candidate,
                char_start=start,
                char_end=end,
            )

            # Check if replacing this span would preserve clinical invariants.
            if (
                not mapping.requires_manual_review
                and mapping.normalized_term != matched_text
            ):
                tentative = (
                    statement_text[:start] + mapping.normalized_term + statement_text[end:]
                )
                if not _features_match(original_features, _extract_clinical_features(tentative)):
                    mapping = mapping.model_copy(
                        update={
                            "normalized_term": matched_text,
                            "concept_id": None,
                            "normalization_method": NormalizationMethod.UNRESOLVED_AMBIGUOUS,
                            "certainty_status": CertaintyStatus.UNCERTAIN,
                            "confidence_score": None,
                            "requires_manual_review": True,
                            "review_reason": (
                                f"Skipped normalizing '{matched_text}' because replacement "
                                f"would alter preserved clinical constraints."
                            ),
                        }
                    )

            mappings.append(mapping)
            if mapping.requires_manual_review and mapping.review_reason:
                review_reasons.append(mapping.review_reason)
            elif mapping.normalized_term != matched_text:
                replacements.append((start, end, mapping.normalized_term))

        normalized_text = self._apply_replacements(statement_text, replacements)
        post_features = _extract_clinical_features(normalized_text)
        preserved = _features_match(original_features, post_features)
        if not preserved:
            # Safety fallback: revert text changes if combined replacements altered clinical semantics.
            normalized_text = statement_text
            post_features = original_features.model_copy(update={"semantics_preserved": False})
            review_reasons.append(
                "Combined terminology replacements altered clinical constraints; original text preserved."
            )

        has_uncertain = any(m.certainty_status == CertaintyStatus.UNCERTAIN for m in mappings)
        requires_review = has_uncertain or not preserved or any(
            m.requires_manual_review for m in mappings
        )

        if has_uncertain or not preserved:
            stmt_certainty = CertaintyStatus.UNCERTAIN
        elif any(m.certainty_status == CertaintyStatus.HIGH for m in mappings):
            stmt_certainty = CertaintyStatus.HIGH
        else:
            stmt_certainty = CertaintyStatus.EXACT

        concept_ids: list[str] = []
        for m in mappings:
            if m.concept_id and m.concept_id not in concept_ids:
                concept_ids.append(m.concept_id)

        return NormalizedStatement(
            statement_id=statement_id,
            field_path=field_path,
            category=category,
            original_statement=statement_text,
            normalized_statement=normalized_text,
            term_mappings=mappings,
            concept_ids=concept_ids,
            code_hints=list(code_hints or []),
            certainty_status=stmt_certainty,
            requires_manual_review=requires_review,
            review_reasons=self._dedupe_list(review_reasons),
            preserved_features=post_features,
        )

    def normalize_policy(
        self,
        extracted_policy: ExtractedPolicy,
        verification_report: Optional[VerificationReport] = None,
    ) -> NormalizedPolicyResult:
        """Normalize terminology across Module 1's `ExtractedPolicy` without mutating inputs.

        Preserves original Module 1 statements, evidence, and Module 2 verification results.
        """
        policy_copy = extracted_policy.model_copy(deep=True)
        report_copy = (
            verification_report.model_copy(deep=True) if verification_report is not None else None
        )

        verification_by_key: dict[tuple[str, str], VerificationResult] = {}
        verification_by_id: dict[str, VerificationResult] = {}
        if report_copy is not None:
            for vr in report_copy.results:
                verification_by_key[(vr.statement_id, vr.field_path)] = vr
                verification_by_id.setdefault(vr.statement_id, vr)

        code_hints_by_path = self._collect_code_hints(policy_copy)

        # Normalize procedure name cleanly without altering ExtractedPolicy.
        orig_proc = policy_copy.metadata.procedure_name
        if orig_proc and orig_proc != NOT_SPECIFIED:
            proc_norm = self.normalize_text(
                statement_text=orig_proc,
                statement_id="META-PROC",
                field_path="metadata.procedure_name",
                category="procedure",
            )
            norm_proc_name = proc_norm.normalized_statement
            proc_mappings = proc_norm.term_mappings
        else:
            norm_proc_name = NOT_SPECIFIED
            proc_mappings = []

        statements_records = extract_verifiable_statements(policy_copy)
        normalized_statements: list[NormalizedStatement] = []

        for rec in statements_records:
            norm_stmt = self.normalize_text(
                statement_text=rec.statement_text,
                statement_id=rec.statement_id,
                field_path=rec.field_path,
                category=rec.category,
                code_hints=code_hints_by_path.get(rec.field_path, []),
            )

            ver_result = verification_by_key.get(
                (rec.statement_id, rec.field_path)
            ) or verification_by_id.get(rec.statement_id)

            reasons = list(norm_stmt.review_reasons)
            needs_review = norm_stmt.requires_manual_review

            if rec.needs_manual_review:
                needs_review = True
                reasons.append(rec.review_note or "Flagged for manual review during extraction.")
            if rec.statement_origin in (StatementOrigin.INFERRED, StatementOrigin.NOT_SPECIFIED):
                needs_review = True
                reasons.append(
                    f"Statement origin is '{rec.statement_origin.value}'; requires manual review."
                )
            if ver_result is not None:
                if ver_result.requires_manual_review:
                    needs_review = True
                    reasons.extend(ver_result.review_reasons)
                elif ver_result.verification_status in (
                    VerificationStatus.CONTRADICTED,
                    VerificationStatus.INSUFFICIENT,
                    VerificationStatus.PARTIALLY_SUPPORTED,
                ):
                    needs_review = True
                    reasons.append(
                        f"Module 2 verification status is {ver_result.verification_status.value}."
                    )

            normalized_statements.append(
                norm_stmt.model_copy(
                    update={
                        "requires_manual_review": needs_review,
                        "review_reasons": self._dedupe_list(reasons),
                        "statement_origin": rec.statement_origin,
                        "requirement_level": rec.requirement_level,
                        "evidence": list(rec.evidence),
                        "verification_status": (
                            ver_result.verification_status if ver_result is not None else None
                        ),
                        "verification_result": ver_result,
                    }
                )
            )

        all_mappings = proc_mappings + [
            m for s in normalized_statements for m in s.term_mappings
        ]
        abbrev_count = sum(
            1
            for m in all_mappings
            if m.normalization_method == NormalizationMethod.ABBREVIATION_EXPANSION
        )
        synonym_count = sum(
            1
            for m in all_mappings
            if m.normalization_method
            in (NormalizationMethod.SYNONYM_MAPPING, NormalizationMethod.EXTERNAL_RESOURCE)
        )
        uncertain_count = sum(
            1 for m in all_mappings if m.certainty_status == CertaintyStatus.UNCERTAIN
        )
        changed_count = sum(
            1
            for m in all_mappings
            if m.normalization_method
            in (
                NormalizationMethod.ABBREVIATION_EXPANSION,
                NormalizationMethod.SYNONYM_MAPPING,
                NormalizationMethod.EXTERNAL_RESOURCE,
                NormalizationMethod.EXACT_CANONICAL,
            )
        )
        unique_concepts = {m.concept_id for m in all_mappings if m.concept_id}

        summary = NormalizationSummary(
            total_statements=len(normalized_statements),
            total_terms_normalized=changed_count,
            abbreviations_expanded=abbrev_count,
            synonyms_mapped=synonym_count,
            uncertain_terms_count=uncertain_count,
            manual_review_count=sum(1 for s in normalized_statements if s.requires_manual_review),
            unique_concepts_identified=len(unique_concepts),
        )

        return NormalizedPolicyResult(
            policy_id=policy_copy.metadata.policy_id,
            payer_name=policy_copy.metadata.payer_name,
            original_procedure_name=orig_proc,
            normalized_procedure_name=norm_proc_name,
            procedure_term_mappings=proc_mappings,
            procedure_codes=list(policy_copy.metadata.procedure_codes),
            summary=summary,
            statements=normalized_statements,
            extracted_policy=policy_copy,
            verification_report=report_copy,
        )

    def _build_mapping_from_lookup(
        self,
        matched_text: str,
        candidate: TermLookupMatch,
        char_start: int,
        char_end: int,
    ) -> NormalizedTermMapping:
        if candidate.is_ambiguous:
            meanings = list(candidate.candidate_meanings)
            reason = candidate.ambiguity_reason or (
                f"Term '{matched_text}' is ambiguous across multiple clinical concepts: "
                f"{', '.join(meanings)}."
            )
            return NormalizedTermMapping(
                original_term=matched_text,
                normalized_term=matched_text,
                concept_id=None,
                category=candidate.category,
                normalization_method=NormalizationMethod.UNRESOLVED_AMBIGUOUS,
                certainty_status=CertaintyStatus.UNCERTAIN,
                confidence_score=None,
                confidence_is_calibrated=False,
                requires_manual_review=True,
                review_reason=reason,
                candidate_meanings=meanings,
                resource_name=candidate.resource_name,
                char_start=char_start,
                char_end=char_end,
            )

        canonical = candidate.canonical_term or matched_text
        if matched_text.lower() == canonical.lower():
            method = NormalizationMethod.EXACT_CANONICAL
            certainty = CertaintyStatus.EXACT
            score = 1.0
        elif candidate.is_abbreviation:
            method = NormalizationMethod.ABBREVIATION_EXPANSION
            certainty = CertaintyStatus.HIGH
            score = 0.95
        elif candidate.resource_name != "default_medical_lexicon":
            method = NormalizationMethod.EXTERNAL_RESOURCE
            certainty = CertaintyStatus.HIGH
            score = 0.9
        else:
            method = NormalizationMethod.SYNONYM_MAPPING
            certainty = CertaintyStatus.HIGH
            score = 0.92

        return NormalizedTermMapping(
            original_term=matched_text,
            normalized_term=canonical,
            concept_id=candidate.concept_id,
            category=candidate.category,
            normalization_method=method,
            certainty_status=certainty,
            confidence_score=score,
            confidence_is_calibrated=False,
            requires_manual_review=False,
            resource_name=candidate.resource_name,
            char_start=char_start,
            char_end=char_end,
        )

    @staticmethod
    def _apply_replacements(text: str, replacements: list[tuple[int, int, str]]) -> str:
        if not replacements:
            return text
        parts: list[str] = []
        cursor = 0
        for start, end, repl in sorted(replacements, key=lambda item: item[0]):
            if start < cursor:
                continue
            parts.append(text[cursor:start])
            parts.append(repl)
            cursor = end
        parts.append(text[cursor:])
        return "".join(parts)

    @staticmethod
    def _collect_code_hints(extracted_policy: ExtractedPolicy) -> dict[str, list[str]]:
        hints: dict[str, list[str]] = {}
        cc = extracted_policy.clinical_criteria
        for items, base_path in (
            (cc.required_symptoms, "clinical_criteria.required_symptoms"),
            (cc.required_diagnoses, "clinical_criteria.required_diagnoses"),
            (cc.previous_treatments_required, "clinical_criteria.previous_treatments_required"),
            (cc.other_eligibility_requirements, "clinical_criteria.other_eligibility_requirements"),
        ):
            for idx, item in enumerate(items):
                if item.code_hints:
                    hints[f"{base_path}[{idx}]"] = list(item.code_hints)
        for idx, pay in enumerate(extracted_policy.payment_conditions):
            if pay.billing_codes:
                hints[f"payment_conditions[{idx}]"] = list(pay.billing_codes)
        return hints

    @staticmethod
    def _dedupe_list(items: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for item in items:
            if item not in seen:
                seen.add(item)
                out.append(item)
        return out
