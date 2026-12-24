"""Structured evaluation report builder for Module 6."""

from __future__ import annotations

from typing import Optional, Sequence

from policy_graph.graph_schema import EvidenceProvenanceRef
from rule_engine.rule_schema import (
    CaseInformation,
    EngineEvaluationReport,
    EvaluationStatus,
    PolicyEvaluationReport,
    RuleEvaluationResult,
    RuleValidationReport,
)


class EvaluationReporter:
    """Aggregates `RuleEvaluationResult`s into per-policy and engine-level reports."""

    def build_policy_report(
        self,
        policy_id: str,
        results: Sequence[RuleEvaluationResult],
    ) -> PolicyEvaluationReport:
        """Build a `PolicyEvaluationReport` without fabricating coverage approval."""
        satisfied = sum(
            1 for r in results if r.evaluation_status == EvaluationStatus.SATISFIED
        )
        not_satisfied = sum(
            1 for r in results if r.evaluation_status == EvaluationStatus.NOT_SATISFIED
        )
        partially_satisfied = sum(
            1
            for r in results
            if r.evaluation_status == EvaluationStatus.PARTIALLY_SATISFIED
        )
        insufficient = sum(
            1
            for r in results
            if r.evaluation_status == EvaluationStatus.INSUFFICIENT_INFORMATION
        )
        manual_review = sum(
            1
            for r in results
            if r.requires_manual_review
            or r.evaluation_status == EvaluationStatus.REQUIRES_MANUAL_REVIEW
        )

        missing_info: list[str] = []
        seen_missing: set[str] = set()
        ev_refs: list[EvidenceProvenanceRef] = []
        seen_ev_keys: set[tuple[str, Optional[int], str]] = set()

        for res in results:
            for item in res.missing_information:
                if item not in seen_missing:
                    seen_missing.add(item)
                    missing_info.append(item)
            for ref in res.supporting_evidence_references:
                key = (ref.evidence_id, ref.page_number, ref.quote)
                if key not in seen_ev_keys:
                    seen_ev_keys.add(key)
                    ev_refs.append(ref.model_copy(deep=True))

        return PolicyEvaluationReport(
            policy_id=policy_id,
            total_rules_evaluated=len(results),
            satisfied_rules=satisfied,
            not_satisfied_rules=not_satisfied,
            partially_satisfied_rules=partially_satisfied,
            insufficient_information_rules=insufficient,
            manual_review_rules=manual_review,
            results=list(results),
            missing_information=missing_info,
            evidence_and_provenance_references=ev_refs,
        )

    def build_engine_report(
        self,
        case: CaseInformation,
        policy_ids: Sequence[str],
        results_by_policy: dict[str, list[RuleEvaluationResult]],
        validation_report: Optional[RuleValidationReport] = None,
    ) -> EngineEvaluationReport:
        """Build the top-level `EngineEvaluationReport`."""
        policy_reports: list[PolicyEvaluationReport] = []
        total_rules = 0

        ordered_pids = list(policy_ids)
        for pid in results_by_policy:
            if pid not in ordered_pids:
                ordered_pids.append(pid)

        for pid in ordered_pids:
            pid_results = results_by_policy.get(pid, [])
            report = self.build_policy_report(pid, pid_results)
            policy_reports.append(report)
            total_rules += report.total_rules_evaluated

        return EngineEvaluationReport(
            case_id=case.case_id,
            policy_ids=ordered_pids,
            policy_reports=policy_reports,
            total_rules_evaluated=total_rules,
            rule_validation=validation_report,
        )
