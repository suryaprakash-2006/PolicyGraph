"""Verification reporting and end-to-end EvidenceVerifier orchestrator for Module 2."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Optional

from extraction.policy_extractor import ChatCompletionsClientProtocol, ExtractorConfig
from schemas.policy_schema import (
    NOT_SPECIFIED,
    ExtractedPolicy,
    PolicyDocumentInput,
    StatementOrigin,
)
from verification.contradiction_checker import ContradictionChecker
from verification.evidence_matcher import EvidenceMatcher, _normalize_whitespace
from verification.semantic_verifier import SemanticVerifier
from verification.verification_classifier import VerificationClassifier
from verification.verification_prompt import VERIFICATION_PROMPT_VERSION
from verification.verification_schema import (
    ExtractedStatementRecord,
    VerificationReport,
    VerificationResult,
    VerificationStatus,
    VerificationSummary,
)


def extract_verifiable_statements(extracted_policy: ExtractedPolicy) -> list[ExtractedStatementRecord]:
    """Flatten `ExtractedPolicy` items into uniform `ExtractedStatementRecord` entries."""
    records: list[ExtractedStatementRecord] = []

    for idx, cond in enumerate(extracted_policy.coverage.conditions, start=1):
        records.append(
            ExtractedStatementRecord(
                statement_id=cond.condition_id or f"COV-COND-{idx:03d}",
                field_path=f"coverage.conditions[{idx - 1}]",
                category="coverage_condition",
                statement_text=cond.statement,
                requirement_level=cond.requirement_level,
                statement_origin=cond.statement_origin,
                evidence=list(cond.evidence),
                needs_manual_review=cond.needs_manual_review,
                review_note=cond.review_note,
            )
        )

    for idx, cond in enumerate(extracted_policy.coverage.medical_necessity_requirements, start=1):
        records.append(
            ExtractedStatementRecord(
                statement_id=cond.condition_id or f"MED-NEC-{idx:03d}",
                field_path=f"coverage.medical_necessity_requirements[{idx - 1}]",
                category="medical_necessity",
                statement_text=cond.statement,
                requirement_level=cond.requirement_level,
                statement_origin=cond.statement_origin,
                evidence=list(cond.evidence),
                needs_manual_review=cond.needs_manual_review,
                review_note=cond.review_note,
            )
        )

    cc = extracted_policy.clinical_criteria
    criteria_groups = [
        (cc.required_symptoms, "SYMP", "clinical_criteria.required_symptoms", "clinical_symptom"),
        (cc.required_diagnoses, "DIAG", "clinical_criteria.required_diagnoses", "clinical_diagnosis"),
        (
            cc.previous_treatments_required,
            "TX",
            "clinical_criteria.previous_treatments_required",
            "previous_treatment",
        ),
        (
            cc.other_eligibility_requirements,
            "ELIG",
            "clinical_criteria.other_eligibility_requirements",
            "other_eligibility",
        ),
    ]
    for items, prefix, base_path, category in criteria_groups:
        for idx, item in enumerate(items, start=1):
            records.append(
                ExtractedStatementRecord(
                    statement_id=item.criterion_id or f"{prefix}-{idx:03d}",
                    field_path=f"{base_path}[{idx - 1}]",
                    category=category,
                    statement_text=item.description,
                    requirement_level=item.requirement_level,
                    statement_origin=item.statement_origin,
                    evidence=list(item.evidence),
                )
            )

    if cc.symptom_duration != NOT_SPECIFIED:
        records.append(
            ExtractedStatementRecord(
                statement_id="DUR-001",
                field_path="clinical_criteria.symptom_duration",
                category="symptom_duration",
                statement_text=f"Required symptom duration: {cc.symptom_duration}",
                statement_origin=(
                    StatementOrigin.EXPLICIT
                    if cc.symptom_duration_evidence
                    else StatementOrigin.NOT_SPECIFIED
                ),
                evidence=list(cc.symptom_duration_evidence),
            )
        )

    for idx, th in enumerate(cc.thresholds_and_measurements, start=1):
        records.append(
            ExtractedStatementRecord(
                statement_id=th.threshold_id or f"THRESH-{idx:03d}",
                field_path=f"clinical_criteria.thresholds_and_measurements[{idx - 1}]",
                category="clinical_threshold",
                statement_text=f"{th.metric_name}: {th.raw_expression}",
                requirement_level=th.requirement_level,
                statement_origin=th.statement_origin,
                evidence=list(th.evidence),
                threshold_operator=th.operator,
                threshold_value=th.value,
                threshold_unit=th.unit,
                threshold_raw_expression=th.raw_expression,
            )
        )

    auth = extracted_policy.authorization
    auth_groups = [
        (auth.conditions, "AUTH-COND", "authorization.conditions", "authorization_condition"),
        (
            auth.documentation_requirements,
            "AUTH-DOC",
            "authorization.documentation_requirements",
            "authorization_documentation",
        ),
        (auth.exceptions, "AUTH-EXC", "authorization.exceptions", "authorization_exception"),
    ]
    for items, prefix, base_path, category in auth_groups:
        for idx, item in enumerate(items, start=1):
            records.append(
                ExtractedStatementRecord(
                    statement_id=item.condition_id or f"{prefix}-{idx:03d}",
                    field_path=f"{base_path}[{idx - 1}]",
                    category=category,
                    statement_text=item.statement,
                    requirement_level=item.requirement_level,
                    statement_origin=item.statement_origin,
                    evidence=list(item.evidence),
                    needs_manual_review=item.needs_manual_review,
                    review_note=item.review_note,
                )
            )

    for idx, excl in enumerate(extracted_policy.exclusions, start=1):
        records.append(
            ExtractedStatementRecord(
                statement_id=excl.exclusion_id or f"EXCL-{idx:03d}",
                field_path=f"exclusions[{idx - 1}]",
                category="exclusion",
                statement_text=excl.description,
                statement_origin=excl.statement_origin,
                evidence=list(excl.evidence),
            )
        )

    for idx, pay in enumerate(extracted_policy.payment_conditions, start=1):
        records.append(
            ExtractedStatementRecord(
                statement_id=pay.payment_id or f"PAY-{idx:03d}",
                field_path=f"payment_conditions[{idx - 1}]",
                category="payment_condition",
                statement_text=pay.description,
                requirement_level=pay.requirement_level,
                statement_origin=pay.statement_origin,
                evidence=list(pay.evidence),
            )
        )

    return records


class VerificationReporter:
    """Assembles structured, serializable `VerificationReport` outputs."""

    def build_report(
        self,
        extracted_policy: ExtractedPolicy,
        results: list[VerificationResult],
        model_name: str = NOT_SPECIFIED,
    ) -> VerificationReport:
        supported = sum(1 for r in results if r.verification_status == VerificationStatus.SUPPORTED)
        partial = sum(
            1 for r in results if r.verification_status == VerificationStatus.PARTIALLY_SUPPORTED
        )
        contradicted = sum(
            1 for r in results if r.verification_status == VerificationStatus.CONTRADICTED
        )
        insufficient = sum(
            1 for r in results if r.verification_status == VerificationStatus.INSUFFICIENT
        )
        manual_review = sum(1 for r in results if r.requires_manual_review)

        all_matches = [m for r in results for m in r.evidence_matches]
        exact_matches = sum(1 for m in all_matches if m.match_type == "exact")
        norm_matches = sum(1 for m in all_matches if m.match_type == "normalized_whitespace")
        unmatched = sum(1 for m in all_matches if m.match_type == "unmatched")
        duplicates = sum(1 for m in all_matches if m.is_duplicate)
        discrepancies = sum(len(r.contradictions) for r in results)

        summary = VerificationSummary(
            total_statements=len(results),
            supported_count=supported,
            partially_supported_count=partial,
            contradicted_count=contradicted,
            insufficient_count=insufficient,
            manual_review_count=manual_review,
            exact_evidence_matches=exact_matches,
            normalized_evidence_matches=norm_matches,
            unmatched_evidence_quotes=unmatched,
            duplicate_evidence_quotes=duplicates,
            total_discrepancies=discrepancies,
        )

        warnings: list[str] = []
        if extracted_policy.metadata.medicare_reference_only:
            warnings.append(
                "Policy references Medicare LCD/NCD for background only; CMS guidance is not "
                "automatically binding on commercial payers."
            )
        for flag in extracted_policy.manual_review_flags:
            warnings.append(f"[{flag.reason.value}] {flag.field_path}: {flag.description}")

        meta = extracted_policy.metadata
        return VerificationReport(
            prompt_version=VERIFICATION_PROMPT_VERSION,
            policy_id=meta.policy_id,
            payer_name=meta.payer_name,
            procedure_name=meta.procedure_name,
            source_document_name=meta.source_document_name,
            model_name=model_name,
            summary=summary,
            results=results,
            policy_level_warnings=warnings,
        )

    @staticmethod
    def to_json(report: VerificationReport, indent: int = 2) -> str:
        """Serialize a `VerificationReport` to formatted JSON."""
        return report.model_dump_json(indent=indent)

    @staticmethod
    def save_report(report: VerificationReport, output_path: Path, indent: int = 2) -> Path:
        """Write a `VerificationReport` JSON file to disk."""
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(report.model_dump_json(indent=indent), encoding="utf-8")
        return output_path


class EvidenceVerifier:
    """Module 2 orchestrator verifying Module 1 `ExtractedPolicy` statements against source text."""

    def __init__(
        self,
        config: Optional[ExtractorConfig] = None,
        client: Optional[ChatCompletionsClientProtocol] = None,
        env_file: Optional[str] = None,
        matcher: Optional[EvidenceMatcher] = None,
        semantic_verifier: Optional[SemanticVerifier] = None,
        contradiction_checker: Optional[ContradictionChecker] = None,
        classifier: Optional[VerificationClassifier] = None,
        reporter: Optional[VerificationReporter] = None,
    ) -> None:
        self.matcher = matcher or EvidenceMatcher()
        self.semantic_verifier = semantic_verifier or SemanticVerifier(
            config=config,
            client=client,
            env_file=env_file,
        )
        self.contradiction_checker = contradiction_checker or ContradictionChecker()
        self.classifier = classifier or VerificationClassifier()
        self.reporter = reporter or VerificationReporter()

    def verify_policy(
        self,
        extracted_policy: ExtractedPolicy,
        original_document: PolicyDocumentInput | str,
    ) -> VerificationReport:
        """Verify every extracted statement in `extracted_policy` against `original_document`."""
        doc_input = self.matcher.normalize_document(original_document)
        formatted_source = doc_input.to_formatted_text()
        statements = extract_verifiable_statements(extracted_policy)

        cross_counts: Counter[str] = Counter(
            _normalize_whitespace(ev.text)
            for stmt in statements
            for ev in stmt.evidence
        )

        results: list[VerificationResult] = []
        for stmt in statements:
            matches = self.matcher.match_evidence_list(
                evidence_items=stmt.evidence,
                original_document=doc_input,
                cross_statement_counts=cross_counts,
            )

            surrounding_context = self._extract_context_window(formatted_source, matches)
            semantic_result, llm_discrepancies = self.semantic_verifier.verify_statement(
                statement_id=stmt.statement_id,
                statement_text=stmt.statement_text,
                evidence_matches=matches,
                category=stmt.category,
                requirement_level=stmt.requirement_level.value,
                statement_origin=stmt.statement_origin.value,
                surrounding_context=surrounding_context,
            )

            contradictions = self.contradiction_checker.check(
                statement_id=stmt.statement_id,
                statement_text=stmt.statement_text,
                evidence_matches=matches,
                requirement_level=stmt.requirement_level,
                llm_discrepancies=llm_discrepancies,
            )

            decision = self.classifier.classify(
                evidence_matches=matches,
                semantic_result=semantic_result,
                contradictions=contradictions,
                statement_origin=stmt.statement_origin,
                needs_manual_review=stmt.needs_manual_review,
                review_note=stmt.review_note,
            )

            page_numbers = sorted(
                {m.page_number for m in matches if m.page_number is not None}
            )
            sections: list[str] = []
            for m in matches:
                if m.section != NOT_SPECIFIED and m.section not in sections:
                    sections.append(m.section)

            results.append(
                VerificationResult(
                    statement_id=stmt.statement_id,
                    field_path=stmt.field_path,
                    category=stmt.category,
                    extracted_statement=stmt.statement_text,
                    statement_origin=stmt.statement_origin,
                    verification_status=decision.verification_status,
                    original_evidence_quotes=[m.original_quote for m in matches],
                    evidence_matches=matches,
                    evidence_match=matches[0] if matches else None,
                    semantic_result=semantic_result,
                    contradictions=contradictions,
                    page_numbers=page_numbers,
                    sections=sections,
                    confidence_score=semantic_result.confidence_score,
                    confidence_is_calibrated=False,
                    requires_manual_review=decision.requires_manual_review,
                    review_reasons=decision.review_reasons,
                )
            )

        return self.reporter.build_report(
            extracted_policy=extracted_policy,
            results=results,
            model_name=self.semantic_verifier.config.model,
        )

    @staticmethod
    def _extract_context_window(
        formatted_source: str,
        matches: list[EvidenceMatchResult],
        window_chars: int = 250,
    ) -> Optional[str]:
        """Return a short surrounding text slice around the first exact match, if available."""
        for m in matches:
            if m.char_start is not None and m.char_end is not None:
                start = max(0, m.char_start - window_chars)
                end = min(len(formatted_source), m.char_end + window_chars)
                return formatted_source[start:end]
        return None
