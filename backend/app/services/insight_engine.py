"""Deterministic, rule-based Payment Integrity Insight Engine.

Design guarantees:
1. Consumes ONLY verified structured PolicyVariations (verification_status == "verified").
2. Uses zero LLM inference — scoring and rationale templates are deterministic Python rules.
3. Produces a transparent point-by-point review-priority breakdown (0..100).
4. Enforces non-accusatory language guardrails (never claims fraud, confirmed overpayment,
   or quantified financial loss).
5. Always initializes leads as `pending_review` with an immutable ReviewStatus audit entry.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationRuleError
from app.models.entities import (
    EvidenceReference,
    PaymentIntegrityInsight,
    PolicyVariation,
    ReviewStatus,
)
from app.models.enums import (
    ALLOWED_REVIEW_TRANSITIONS,
    ApplicabilityStatus,
    EvidenceCompleteness,
    EvidenceVerificationStatus,
    ReviewPriority,
    ReviewStatusValue,
    SeveritySignal,
    VariationCategory,
    VariationVerificationStatus,
)
from app.repositories.benchmark_repo import EvidenceRepository
from app.repositories.insight_repo import InsightRepository
from app.schemas.payment_integrity import (
    InsightDetailOut,
    InsightPolicyRef,
    InsightsListOut,
    InsightStatusUpdateIn,
    InsightSummaryOut,
    PriorityBreakdown,
    PriorityComponent,
    ReviewStatusHistoryOut,
)
from app.services.evidence_service import build_evidence_out
from app.utils.terminology import assert_non_accusatory_language

ENGINE_VERSION = "deterministic_rule_engine_v1"

CATEGORY_IMPACT_POINTS: dict[str, tuple[int, str]] = {
    VariationCategory.CODING_PAYMENT_RULES.value: (
        28,
        "Coding/payment rule divergence can directly affect billing edit alignment.",
    ),
    VariationCategory.PRIOR_AUTHORIZATION.value: (
        26,
        "Prior authorization gate differences create pre-service vs post-service review gaps.",
    ),
    VariationCategory.MEDICAL_NECESSITY.value: (
        24,
        "Clinical necessity threshold differences affect when services qualify for coverage.",
    ),
    VariationCategory.FREQUENCY_UTILIZATION.value: (
        22,
        "Utilization cap differences affect repeat-service monitoring windows.",
    ),
    VariationCategory.EXCLUSIONS_RESTRICTIONS.value: (
        20,
        "Exclusion wording differences require verifying carve-outs and benefit boundaries.",
    ),
    VariationCategory.COVERAGE_ELIGIBILITY.value: (
        18,
        "Eligibility tiering differences vary access rules by setting or ordering specialty.",
    ),
}

SEVERITY_POINTS: dict[str, int] = {
    SeveritySignal.HIGH.value: 25,
    SeveritySignal.MODERATE.value: 15,
    SeveritySignal.LOW.value: 7,
    SeveritySignal.UNKNOWN.value: 5,
}

WHY_IT_MATTERS_TEMPLATES: dict[str, str] = {
    VariationCategory.PRIOR_AUTHORIZATION.value: (
        "When payers apply inconsistent prior authorization requirements or specialty waivers "
        "for comparable outpatient services, utilization-management controls and documentation "
        "expectations may differ prior to claim submission. Reviewing these differences helps "
        "analysts confirm whether policy controls align with the intended benefit design."
    ),
    VariationCategory.MEDICAL_NECESSITY.value: (
        "Different numeric or clinical prerequisite thresholds (such as conservative-care "
        "durations) can lead to inconsistent coverage determinations for similar patient "
        "presentations. Documenting the variance supports policy-alignment review and "
        "medical-necessity edit verification."
    ),
    VariationCategory.FREQUENCY_UTILIZATION.value: (
        "Divergent repeat-service caps or rolling time windows create different monitoring "
        "thresholds across payers. Analysts can review whether repeat encounters reflect "
        "documented new clinical episodes, policy-window differences, or edit-configuration gaps."
    ),
    VariationCategory.CODING_PAYMENT_RULES.value: (
        "Explicit same-day bundling or combined-code instructions in one policy that are absent "
        "or unclear in another can signal inconsistent claim-edit coverage. Analysts should verify "
        "whether coding edits and modifier rules are consistently documented and applied."
    ),
    VariationCategory.EXCLUSIONS_RESTRICTIONS.value: (
        "Asymmetric exclusions or numeric restrictions across comparable policies—especially when "
        "care settings differ—can cause misinterpretation during policy benchmarking or benefit "
        "configuration reviews."
    ),
    VariationCategory.COVERAGE_ELIGIBILITY.value: (
        "Different ordering-provider or setting-based eligibility tiers may produce varying "
        "coverage pathways for otherwise similar services. Verifying exact applicability helps "
        "separate intentional benefit design from unintended policy drift."
    ),
}

INVESTIGATION_QUESTIONS_BY_CATEGORY: dict[str, list[str]] = {
    VariationCategory.PRIOR_AUTHORIZATION.value: [
        "Does the policy waiver apply only to specific CPT codes, ordering specialties, or places of service?",
        "Are exemption criteria consistently implemented in pre-service portal workflows and published manuals?",
        "How does the applicable Medicare baseline treat pre-service vs post-payment documentation review?",
    ],
    VariationCategory.MEDICAL_NECESSITY.value: [
        "Did the effective date of the revised threshold precede or follow the review period of interest?",
        "Are exception pathways (such as urgent red-flag indications) identically scoped across compared policies?",
        "Are clinical documentation attestations clearly tied to the active policy version?",
    ],
    VariationCategory.FREQUENCY_UTILIZATION.value: [
        "Are rolling 12-month windows calculated identically across payers (calendar year vs date of service)?",
        "What documented clinical changes reset or exempt a patient from the numeric frequency limit?",
        "Are repeat-study edits aligned with the current version effective date?",
    ],
    VariationCategory.CODING_PAYMENT_RULES.value: [
        "Do payers without explicit text rely on external claim-edit sets (e.g., separate billing manuals or addenda)?",
        "Is guidance clear on combined-code submission versus separate component codes on the same date of service?",
        "Are professional (-26) and technical (-TC) modifier rules consistently referenced?",
    ],
    VariationCategory.EXCLUSIONS_RESTRICTIONS.value: [
        "Are compared policies operating within the same care setting, line of business, and jurisdiction?",
        "Do any internal footnotes or appendices conflict with the primary exclusion text?",
        "Is there a separate policy addendum addressing exceptions to the stated restriction?",
    ],
    VariationCategory.COVERAGE_ELIGIBILITY.value: [
        "What credentialing or network-participation criteria define the eligible ordering tier?",
        "Are commercial eligibility rules intentionally stricter or broader than applicable Medicare baselines?",
        "Are policy versions synchronized across member benefit summaries and provider manuals?",
    ],
}


@dataclass
class InsightGenerationReport:
    generated_count: int
    skipped_unverified_count: int
    already_existing_count: int
    skipped_keys: list[str]


def compute_evidence_completeness(
    evidence_records: list[EvidenceReference],
    referenced_ids: list[str],
) -> tuple[EvidenceCompleteness, float, list[str]]:
    """Evaluate evidence completeness and collect transparent limitation notes."""
    limitations: list[str] = []
    if not referenced_ids:
        return (
            EvidenceCompleteness.INCOMPLETE,
            0.0,
            ["No supporting evidence IDs are attached to this variation."],
        )

    found_ids = {ev.id for ev in evidence_records}
    missing_ids = [eid for eid in referenced_ids if eid not in found_ids]
    if missing_ids:
        limitations.append(
            f"Missing evidence reference record(s): {', '.join(missing_ids)}."
        )

    verified_complete = 0
    for ev in evidence_records:
        if (
            ev.verification_status == EvidenceVerificationStatus.VERIFIED.value
            and ev.page_number is not None
            and bool(ev.section_heading)
        ):
            verified_complete += 1
        elif ev.verification_status == EvidenceVerificationStatus.CONFLICTING.value:
            limitations.append(
                f"Evidence '{ev.id}' flags conflicting statements inside the source document."
            )
        elif ev.verification_status == EvidenceVerificationStatus.PARTIAL.value:
            limitations.append(
                f"Evidence '{ev.id}' has partial verification (semantic support uncertain)."
            )
        elif ev.verification_status == EvidenceVerificationStatus.INCOMPLETE.value:
            limitations.append(
                f"Evidence '{ev.id}' is incomplete (missing page or truncated excerpt)."
            )
        elif ev.verification_status == EvidenceVerificationStatus.UNVERIFIED.value:
            limitations.append(
                f"Evidence '{ev.id}' failed quote-existence verification."
            )

    ratio = round(verified_complete / max(len(referenced_ids), 1), 3)
    if ratio >= 0.999 and not missing_ids:
        return EvidenceCompleteness.COMPLETE, 1.0, limitations
    if ratio >= 0.5:
        return EvidenceCompleteness.PARTIAL, ratio, limitations
    return EvidenceCompleteness.INCOMPLETE, ratio, limitations


def compute_priority_breakdown(
    variation: PolicyVariation,
    completeness: EvidenceCompleteness,
    completeness_ratio: float,
) -> PriorityBreakdown:
    """Apply transparent, deterministic scoring rules (0..100)."""
    cat_pts, cat_note = CATEGORY_IMPACT_POINTS.get(variation.category, (15, "General variation category."))
    sev_pts = SEVERITY_POINTS.get(variation.severity_signal, 5)
    ev_pts = round(completeness_ratio * 20)

    if variation.applicability_status == ApplicabilityStatus.ALIGNED.value:
        app_pts = 15
        app_note = "Policies are aligned on setting, population, and jurisdiction."
    elif variation.applicability_status == ApplicabilityStatus.PARTIAL.value:
        app_pts = 8
        app_note = "Partial applicability alignment; setting or jurisdiction differences noted."
    elif variation.applicability_status == ApplicabilityStatus.MISMATCH.value:
        app_pts = 3
        app_note = "Applicability mismatch limits direct comparability."
    else:
        app_pts = 5
        app_note = "Applicability context partially unknown; confirm scope before acting."

    policy_count = len({d.get("policy_code") for d in (variation.policy_details or [])})
    breadth_pts = 10 if policy_count >= 3 else 6 if policy_count == 2 else 3

    components = [
        PriorityComponent(
            factor="Category Review Impact",
            points=cat_pts,
            max_points=30,
            rationale=cat_note,
        ),
        PriorityComponent(
            factor="Rule-Engine Severity Signal",
            points=sev_pts,
            max_points=25,
            rationale=f"Member 2 rule engine flagged severity='{variation.severity_signal}'.",
        ),
        PriorityComponent(
            factor="Evidence Completeness",
            points=ev_pts,
            max_points=20,
            rationale=(
                f"Evidence completeness is '{completeness.value}' "
                f"({round(completeness_ratio * 100)}% verified with page/section)."
            ),
        ),
        PriorityComponent(
            factor="Applicability Alignment",
            points=app_pts,
            max_points=15,
            rationale=app_note,
        ),
        PriorityComponent(
            factor="Cross-Payer Divergence Breadth",
            points=breadth_pts,
            max_points=10,
            rationale=f"Variation references {policy_count} distinct policy document(s).",
        ),
    ]

    total = max(0, min(100, sum(c.points for c in components)))
    if total >= 70:
        level = ReviewPriority.HIGH
    elif total >= 40:
        level = ReviewPriority.MEDIUM
    else:
        level = ReviewPriority.LOW

    return PriorityBreakdown(
        total_score=total,
        priority_level=level,
        components=components,
    )


class PaymentIntegrityInsightEngine:
    """Converts verified structured PolicyVariations into explainable auditor review leads."""

    def __init__(self, db: Session) -> None:
        self.db = db
        self.insight_repo = InsightRepository(db)
        self.evidence_repo = EvidenceRepository(db)

    def generate_for_verified_variations(
        self, variations: list[PolicyVariation]
    ) -> InsightGenerationReport:
        """Idempotently generate insights ONLY for verified variations."""
        generated = 0
        skipped = 0
        existing = 0
        skipped_keys: list[str] = []

        seq = (self.db.scalar(select(func.count(PaymentIntegrityInsight.id))) or 0) + 1

        for variation in variations:
            if variation.verification_status != VariationVerificationStatus.VERIFIED.value:
                skipped += 1
                skipped_keys.append(variation.variation_key)
                continue

            if self.insight_repo.get_by_variation_id(variation.id):
                existing += 1
                continue

            ev_ids = list(variation.evidence_ids or [])
            ev_records = self.evidence_repo.get_many_by_ids(ev_ids)
            completeness, ratio, limitations = compute_evidence_completeness(ev_records, ev_ids)
            breakdown = compute_priority_breakdown(variation, completeness, ratio)

            if variation.applicability_status != ApplicabilityStatus.ALIGNED.value:
                limitations.append(
                    f"Applicability status is '{variation.applicability_status}'; verify payer "
                    "scope, jurisdiction, and setting before treating policies as equivalent."
                )
            if variation.rule_engine_flag:
                limitations.append(
                    f"Generated deterministically from rule flag '{variation.rule_engine_flag}' "
                    "without asserting claim-level non-compliance."
                )

            why_it_matters = WHY_IT_MATTERS_TEMPLATES.get(
                variation.category,
                "Structured policy divergence merits structured human review to confirm scope and impact.",
            )
            questions = list(INVESTIGATION_QUESTIONS_BY_CATEGORY.get(variation.category, []))

            # Safety guardrail check against prohibited fraud/overpayment assertions.
            assert_non_accusatory_language(variation.title, context="title")
            assert_non_accusatory_language(variation.description, context="description")
            assert_non_accusatory_language(why_it_matters, context="why_it_may_matter")
            for idx, question in enumerate(questions):
                assert_non_accusatory_language(question, context=f"suggested_questions[{idx}]")

            payer_names: list[str] = []
            policy_refs: list[dict] = []
            seen_codes: set[str] = set()
            for detail in variation.policy_details or []:
                pname = detail["payer_name"]
                if pname not in payer_names:
                    payer_names.append(pname)
                pcode = detail["policy_code"]
                if pcode not in seen_codes:
                    seen_codes.add(pcode)
                    policy_refs.append(
                        {
                            "policy_id": detail["policy_id"],
                            "policy_code": pcode,
                            "payer_name": pname,
                            "version_label": detail["version_label"],
                        }
                    )

            insight = PaymentIntegrityInsight(
                id=f"ins-{variation.variation_key}",
                insight_code=f"PI-2026-{seq:04d}",
                variation_id=variation.id,
                payer_names=payer_names,
                policy_refs=policy_refs,
                service_reference=variation.service_reference,
                category=variation.category,
                title=variation.title,
                variation_description=variation.description,
                supporting_evidence_ids=ev_ids,
                why_it_may_matter=why_it_matters,
                suggested_questions=questions,
                unknowns_and_limitations=limitations,
                evidence_completeness=completeness.value,
                completeness_ratio=ratio,
                priority_score=breakdown.total_score,
                priority_level=breakdown.priority_level.value,
                priority_breakdown=breakdown.model_dump(mode="json"),
                current_status=ReviewStatusValue.PENDING_REVIEW.value,
                generated_by=ENGINE_VERSION,
                is_mock=variation.is_mock,
            )
            self.db.add(insight)
            self.db.flush()

            init_audit = ReviewStatus(
                insight_id=insight.id,
                previous_status=None,
                new_status=ReviewStatusValue.PENDING_REVIEW.value,
                reviewer_name="PolicyGraph Insight Engine",
                rationale=(
                    f"Initial lead generated deterministically from verified variation "
                    f"'{variation.variation_key}' (priority score {breakdown.total_score}/100)."
                ),
                action_source="system_init",
            )
            self.insight_repo.add_review_status(init_audit)
            seq += 1
            generated += 1

        self.db.flush()
        return InsightGenerationReport(
            generated_count=generated,
            skipped_unverified_count=skipped,
            already_existing_count=existing,
            skipped_keys=skipped_keys,
        )

    def _to_summary(self, row: PaymentIntegrityInsight) -> InsightSummaryOut:
        return InsightSummaryOut(
            id=row.id,
            insight_code=row.insight_code,
            variation_id=row.variation_id,
            payer_names=list(row.payer_names or []),
            policy_refs=[InsightPolicyRef(**ref) for ref in (row.policy_refs or [])],
            service_reference=row.service_reference,
            category=VariationCategory(row.category),
            title=row.title,
            variation_description=row.variation_description,
            supporting_evidence_ids=list(row.supporting_evidence_ids or []),
            evidence_completeness=EvidenceCompleteness(row.evidence_completeness),
            completeness_ratio=row.completeness_ratio,
            priority_score=row.priority_score,
            priority_level=ReviewPriority(row.priority_level),
            current_status=ReviewStatusValue(row.current_status),
            generated_by=row.generated_by,
            is_mock=row.is_mock,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    def list_insights(
        self,
        *,
        category: str | None = None,
        priority: str | None = None,
        status: str | None = None,
        evidence_completeness: str | None = None,
        payer: str | None = None,
        search: str | None = None,
    ) -> InsightsListOut:
        rows = self.insight_repo.list_insights(
            category=category,
            priority=priority,
            status=status,
            evidence_completeness=evidence_completeness,
            payer=payer,
            search=search,
        )
        items = [self._to_summary(r) for r in rows]
        pending_count = sum(
            1 for item in items if item.current_status == ReviewStatusValue.PENDING_REVIEW
        )
        high_count = sum(1 for item in items if item.priority_level == ReviewPriority.HIGH)
        return InsightsListOut(
            items=items,
            total=len(items),
            pending_count=pending_count,
            high_priority_count=high_count,
            mock_data_active=any(item.is_mock for item in items),
        )

    def get_insight_detail(self, insight_id_or_code: str) -> InsightDetailOut:
        row = self.insight_repo.get_by_id(insight_id_or_code)
        if not row:
            raise NotFoundError(f"Payment integrity insight '{insight_id_or_code}' was not found.")

        ev_ids = list(row.supporting_evidence_ids or [])
        ev_records = self.evidence_repo.get_many_by_ids(ev_ids)
        ev_by_id = {ev.id: build_evidence_out(ev) for ev in ev_records}
        ordered_ev = [ev_by_id[eid] for eid in ev_ids if eid in ev_by_id]

        history = [
            ReviewStatusHistoryOut(
                id=h.id,
                insight_id=h.insight_id,
                previous_status=ReviewStatusValue(h.previous_status)
                if h.previous_status
                else None,
                new_status=ReviewStatusValue(h.new_status),
                reviewer_name=h.reviewer_name,
                rationale=h.rationale,
                action_source=h.action_source,
                created_at=h.created_at,
            )
            for h in row.review_history
        ]

        summary = self._to_summary(row)
        return InsightDetailOut(
            **summary.model_dump(),
            why_it_may_matter=row.why_it_may_matter,
            suggested_questions=list(row.suggested_questions or []),
            unknowns_and_limitations=list(row.unknowns_and_limitations or []),
            priority_breakdown=PriorityBreakdown.model_validate(row.priority_breakdown),
            supporting_evidence=ordered_ev,
            review_history=history,
        )

    def update_status(
        self, insight_id_or_code: str, payload: InsightStatusUpdateIn
    ) -> InsightDetailOut:
        row = self.insight_repo.get_by_id(insight_id_or_code)
        if not row:
            raise NotFoundError(f"Payment integrity insight '{insight_id_or_code}' was not found.")

        current = ReviewStatusValue(row.current_status)
        target = payload.new_status

        if current == target:
            raise ValidationRuleError(
                f"Insight '{row.insight_code}' is already in status '{current.value}'."
            )
        allowed = ALLOWED_REVIEW_TRANSITIONS.get(current, set())
        if target not in allowed:
            raise ValidationRuleError(
                f"Invalid review status transition from '{current.value}' to '{target.value}'.",
                details={"allowed_transitions": sorted(s.value for s in allowed)},
            )

        row.current_status = target.value
        audit_row = ReviewStatus(
            insight_id=row.id,
            previous_status=current.value,
            new_status=target.value,
            reviewer_name=payload.reviewer_name.strip(),
            rationale=payload.rationale.strip(),
            action_source="analyst_ui",
        )
        self.insight_repo.add_review_status(audit_row)
        self.db.commit()
        self.db.refresh(row)
        return self.get_insight_detail(row.id)
