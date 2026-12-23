from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.entities import (
    EvidenceReference,
    Payer,
    PaymentIntegrityInsight,
    Policy,
    PolicyComparison,
    PolicyVariation,
    PolicyVersion,
)
from app.models.enums import (
    ApplicabilityStatus,
    ComparisonStatus,
    EvidenceVerificationStatus,
    PayerType,
    ReviewPriority,
    ReviewStatusValue,
    SeveritySignal,
    VariationCategory,
    VariationVerificationStatus,
)
from app.repositories.benchmark_repo import BenchmarkRepository
from app.repositories.insight_repo import InsightRepository
from app.schemas.benchmark import (
    BenchmarkCompareOut,
    BenchmarkOverviewOut,
    CategoryCount,
    ComparisonCellOut,
    ComparisonPolicyColumn,
    ComparisonRowOut,
    PolicyVariationOut,
    PriorityCount,
    StatusCount,
    VariationPolicyDetail,
    VariationsListOut,
)

CATEGORY_LABELS: dict[str, str] = {
    VariationCategory.PRIOR_AUTHORIZATION.value: "Prior Authorization",
    VariationCategory.COVERAGE_ELIGIBILITY.value: "Coverage Eligibility",
    VariationCategory.MEDICAL_NECESSITY.value: "Medical Necessity",
    VariationCategory.FREQUENCY_UTILIZATION.value: "Frequency & Utilization",
    VariationCategory.EXCLUSIONS_RESTRICTIONS.value: "Exclusions & Restrictions",
    VariationCategory.CODING_PAYMENT_RULES.value: "Coding & Payment Rules",
}


class BenchmarkService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.bench_repo = BenchmarkRepository(db)
        self.insight_repo = InsightRepository(db)

    def get_overview(self) -> BenchmarkOverviewOut:
        payer_count = self.db.scalar(select(func.count(Payer.id))) or 0
        commercial_count = (
            self.db.scalar(
                select(func.count(Payer.id)).where(Payer.payer_type == PayerType.COMMERCIAL.value)
            )
            or 0
        )
        medicare_count = (
            self.db.scalar(
                select(func.count(Payer.id)).where(Payer.payer_type == PayerType.MEDICARE.value)
            )
            or 0
        )
        policy_count = self.db.scalar(select(func.count(Policy.id))) or 0
        version_count = self.db.scalar(select(func.count(PolicyVersion.id))) or 0
        comparison_count = self.db.scalar(select(func.count(PolicyComparison.id))) or 0
        variation_count = self.db.scalar(select(func.count(PolicyVariation.id))) or 0
        verified_var_count = (
            self.db.scalar(
                select(func.count(PolicyVariation.id)).where(
                    PolicyVariation.verification_status
                    == VariationVerificationStatus.VERIFIED.value
                )
            )
            or 0
        )
        insight_count = self.db.scalar(select(func.count(PaymentIntegrityInsight.id))) or 0
        pending_count = (
            self.db.scalar(
                select(func.count(PaymentIntegrityInsight.id)).where(
                    PaymentIntegrityInsight.current_status
                    == ReviewStatusValue.PENDING_REVIEW.value
                )
            )
            or 0
        )
        high_count = (
            self.db.scalar(
                select(func.count(PaymentIntegrityInsight.id)).where(
                    PaymentIntegrityInsight.priority_level == ReviewPriority.HIGH.value
                )
            )
            or 0
        )
        evidence_count = self.db.scalar(select(func.count(EvidenceReference.id))) or 0
        incomplete_ev_count = (
            self.db.scalar(
                select(func.count(EvidenceReference.id)).where(
                    EvidenceReference.verification_status
                    != EvidenceVerificationStatus.VERIFIED.value
                )
            )
            or 0
        )

        mock_active = bool(
            self.db.scalar(select(func.count(Policy.id)).where(Policy.is_mock.is_(True))) or 0
        )

        cat_counts_map = dict(self.bench_repo.count_variations_by_category())
        variations_by_category = [
            CategoryCount(
                category=cat.value,
                label=CATEGORY_LABELS[cat.value],
                count=cat_counts_map.get(cat.value, 0),
            )
            for cat in VariationCategory
        ]

        prio_map = dict(self.insight_repo.count_by_priority())
        insights_by_priority = [
            PriorityCount(priority=p.value, count=prio_map.get(p.value, 0))
            for p in ReviewPriority
        ]

        status_map = dict(self.insight_repo.count_by_status())
        insights_by_status = [
            StatusCount(status=s.value, count=status_map.get(s.value, 0))
            for s in ReviewStatusValue
        ]

        comparisons = self.bench_repo.list_comparisons()
        aligned_count = sum(1 for c in comparisons if c.applicability_aligned)
        with_baseline_count = sum(1 for c in comparisons if c.baseline_policy_id is not None)

        return BenchmarkOverviewOut(
            payer_count=int(payer_count),
            commercial_payer_count=int(commercial_count),
            medicare_baseline_count=int(medicare_count),
            policy_count=int(policy_count),
            policy_version_count=int(version_count),
            comparison_count=int(comparison_count),
            variation_count=int(variation_count),
            verified_variation_count=int(verified_var_count),
            insight_count=int(insight_count),
            pending_review_count=int(pending_count),
            high_priority_count=int(high_count),
            evidence_reference_count=int(evidence_count),
            incomplete_evidence_count=int(incomplete_ev_count),
            variations_by_category=variations_by_category,
            insights_by_priority=insights_by_priority,
            insights_by_status=insights_by_status,
            applicability_summary={
                "total_comparisons": len(comparisons),
                "aligned_comparisons": aligned_count,
                "partial_or_misaligned": len(comparisons) - aligned_count,
                "with_medicare_baseline": with_baseline_count,
                "without_medicare_baseline": len(comparisons) - with_baseline_count,
            },
            mock_data_active=mock_active,
        )

    def compare_policies(
        self,
        *,
        comparison_id: str | None = None,
        service_category: str | None = None,
        payer_ids: list[str] | None = None,
    ) -> BenchmarkCompareOut:
        comparison = self.bench_repo.get_comparison(
            comparison_id=comparison_id,
            service_category=service_category,
        )
        if not comparison:
            raise NotFoundError("No matching policy comparison was found.")

        all_comparisons = self.bench_repo.list_comparisons()
        available = [
            {
                "id": c.id,
                "comparison_key": c.comparison_key,
                "title": c.title,
                "service_category": c.service_category,
            }
            for c in all_comparisons
        ]

        policies = self.bench_repo.get_policies_by_ids(list(comparison.compared_policy_ids or []))
        policy_by_id = {p.id: p for p in policies}

        ordered_policies = [
            policy_by_id[pid]
            for pid in (comparison.compared_policy_ids or [])
            if pid in policy_by_id
        ]
        if payer_ids:
            allowed = set(payer_ids)
            filtered = [p for p in ordered_policies if p.payer_id in allowed]
            if filtered:
                ordered_policies = filtered

        allowed_policy_ids = {p.id for p in ordered_policies}
        columns: list[ComparisonPolicyColumn] = []
        for p in ordered_policies:
            cur = next((v for v in p.versions if v.is_current), p.versions[0] if p.versions else None)
            columns.append(
                ComparisonPolicyColumn(
                    policy_id=p.id,
                    policy_code=p.policy_code,
                    payer_id=p.payer_id,
                    payer_name=p.payer.name,
                    payer_type=p.payer.payer_type,
                    version_label=cur.version_label if cur else None,
                    effective_date=cur.effective_date.isoformat() if cur else None,
                    jurisdiction=p.jurisdiction,
                    product_line=p.product_line,
                )
            )

        rows_out: list[ComparisonRowOut] = []
        counts = {"comparable": 0, "different": 0, "unknown": 0}
        for raw_row in comparison.criteria_matrix or []:
            cells_out = [
                ComparisonCellOut(
                    policy_id=cell["policy_id"],
                    payer_name=cell["payer_name"],
                    status=ComparisonStatus(cell["status"]),
                    normalized_value=cell["normalized_value"],
                    display_summary=cell["display_summary"],
                    evidence_ids=list(cell.get("evidence_ids") or []),
                    notes=cell.get("notes"),
                )
                for cell in raw_row.get("cells", [])
                if cell["policy_id"] in allowed_policy_ids
            ]
            # Recompute row status cleanly for the currently selected payer subset.
            statuses = {c.status for c in cells_out}
            if ComparisonStatus.UNKNOWN in statuses and len(statuses) == 1:
                row_status = ComparisonStatus.UNKNOWN
            elif ComparisonStatus.DIFFERENT in statuses or len({c.normalized_value for c in cells_out if c.status != ComparisonStatus.UNKNOWN}) > 1:
                row_status = ComparisonStatus.DIFFERENT
            elif ComparisonStatus.UNKNOWN in statuses:
                row_status = ComparisonStatus.UNKNOWN
            else:
                row_status = ComparisonStatus.COMPARABLE

            counts[row_status.value] += 1
            rows_out.append(
                ComparisonRowOut(
                    criterion_key=raw_row["criterion_key"],
                    criterion_label=raw_row["criterion_label"],
                    category=VariationCategory(raw_row["category"]),
                    row_status=row_status,
                    cells=cells_out,
                )
            )

        return BenchmarkCompareOut(
            comparison_id=comparison.id,
            comparison_key=comparison.comparison_key,
            title=comparison.title,
            service_category=comparison.service_category,
            procedure_codes=list(comparison.procedure_codes or []),
            baseline_policy_id=comparison.baseline_policy_id,
            baseline_label=comparison.baseline_label,
            applicability_aligned=comparison.applicability_aligned,
            applicability_notes=comparison.applicability_notes,
            columns=columns,
            rows=rows_out,
            summary_counts=counts,
            available_comparisons=available,
            is_mock=comparison.is_mock,
        )

    def list_variations(
        self,
        *,
        comparison_id: str | None = None,
        category: str | None = None,
        verification_status: str | None = None,
        search: str | None = None,
    ) -> VariationsListOut:
        rows = self.bench_repo.list_variations(
            comparison_id=comparison_id,
            category=category,
            verification_status=verification_status,
            search=search,
        )
        items: list[PolicyVariationOut] = []
        verified_count = 0
        for var in rows:
            if var.verification_status == VariationVerificationStatus.VERIFIED.value:
                verified_count += 1
            items.append(
                PolicyVariationOut(
                    id=var.id,
                    comparison_id=var.comparison_id,
                    variation_key=var.variation_key,
                    service_reference=var.service_reference,
                    criterion_key=var.criterion_key,
                    category=VariationCategory(var.category),
                    title=var.title,
                    description=var.description,
                    severity_signal=SeveritySignal(var.severity_signal),
                    applicability_status=ApplicabilityStatus(var.applicability_status),
                    verification_status=VariationVerificationStatus(var.verification_status),
                    policy_details=[
                        VariationPolicyDetail(
                            payer_name=d["payer_name"],
                            policy_id=d["policy_id"],
                            policy_code=d["policy_code"],
                            version_label=d["version_label"],
                            value=d["value"],
                            status=ComparisonStatus(d["status"]),
                            evidence_ids=list(d.get("evidence_ids") or []),
                        )
                        for d in (var.policy_details or [])
                    ],
                    evidence_ids=list(var.evidence_ids or []),
                    rule_engine_flag=var.rule_engine_flag,
                    linked_insight_id=var.insight.id if var.insight else None,
                    is_mock=var.is_mock,
                )
            )
        return VariationsListOut(
            items=items,
            total=len(items),
            verified_count=verified_count,
            unverified_or_review_count=len(items) - verified_count,
            mock_data_active=any(item.is_mock for item in items),
        )
