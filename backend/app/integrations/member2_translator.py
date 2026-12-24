"""Conservative, deterministic translator from Member 2 Modules 1-7 outputs to M3 contracts.

Safeguards:
- Never weakens evidence verification: missing/incomplete/contradicted/unverified items
  are NEVER silently promoted to verified.
- Joins Member 1 provenance (`source_url`, `document_hash`, `effective_date`,
  `publication_date`, `retrieval_date`, `product_line`, `population`, `jurisdiction`)
  without silently discarding any field.
- Converts `"not_specified"` to `None` ONLY for nullable date fields. Never invents dates.
- Labels Member 2 NetworkX graphs honestly as `graph_source="networkx_adapter"` — never `"neo4j"`.
- Preserves `confidence_is_calibrated=False` everywhere.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any

from app.models.enums import (
    ApplicabilityStatus,
    ChangeType,
    ComparisonStatus,
    EvidenceVerificationStatus,
    SeveritySignal,
    VariationCategory,
    VariationVerificationStatus,
)
from app.schemas.integrations import (
    M1PolicyDocumentBundle,
    M1PolicyVersionPayload,
    M2ComparisonBundle,
    M2ComparisonCell,
    M2ComparisonRow,
    M2DetectedVariation,
    M2EvidenceVerification,
    M2PolicyVersionExtraction,
    M2VariationPolicyDetail,
)
from app.schemas.policy import RequirementChangeItem, StructuredDiffOut
from app.schemas.reasoning_graph import (
    GraphEdgeOut,
    GraphNodeOut,
    GraphNodePosition,
    ReasoningGraphOut,
)

NOT_SPECIFIED = "not_specified"

# Column tiers for deterministic React Flow {x, y} layout (left -> right).
_NODE_TYPE_MAP: dict[str, tuple[str, int]] = {
    "POLICY": ("policy", 0),
    "PROCEDURE": ("service", 1),
    "TREATMENT": ("service", 1),
    "CLINICAL_CONDITION": ("diagnosis", 2),
    "CLINICAL_METRIC": ("clinical_criterion", 2),
    "ELIGIBILITY_CRITERION": ("clinical_criterion", 2),
    "COVERAGE_REQUIREMENT": ("clinical_criterion", 2),
    "POLICY_STATEMENT": ("clinical_criterion", 2),
    "AUTHORIZATION_REQUIREMENT": ("prior_auth", 3),
    "EXCLUSION": ("exclusion", 3),
    "PAYMENT_CONDITION": ("payment_rule", 4),
    "EVIDENCE": ("evidence", 5),
}

_RELATIONSHIP_MAP: dict[str, str] = {
    "CONTAINS": "APPLIES_TO",
    "APPLIES_TO": "APPLIES_TO",
    "REQUIRES": "REQUIRES",
    "COVERS": "RESULTS_IN",
    "EXCLUDES": "EXCLUDES",
    "TREATS": "APPLIES_TO",
    "HAS_THRESHOLD": "LIMITS",
    "HAS_DURATION": "LIMITS",
    "REQUIRES_AUTHORIZATION": "REQUIRES",
    "SUPPORTED_BY": "SUPPORTS",
    "VERIFIED_BY": "SUPPORTS",
    "SEMANTICALLY_MATCHES": "APPLIES_TO",
    "PARTIALLY_MATCHES": "APPLIES_TO",
    "RELATED_TO": "APPLIES_TO",
    "DIFFERS_FROM": "APPLIES_TO",
    "UNRESOLVED_MATCH": "APPLIES_TO",
}

_DIFF_CATEGORY_MAP: dict[str, VariationCategory] = {
    "AUTHORIZATION_DIFFERENCE": VariationCategory.PRIOR_AUTHORIZATION,
    "COVERAGE_DIFFERENCE": VariationCategory.COVERAGE_ELIGIBILITY,
    "ELIGIBILITY_DIFFERENCE": VariationCategory.COVERAGE_ELIGIBILITY,
    "CLINICAL_REQUIREMENT_DIFFERENCE": VariationCategory.MEDICAL_NECESSITY,
    "THRESHOLD_DIFFERENCE": VariationCategory.MEDICAL_NECESSITY,
    "DURATION_DIFFERENCE": VariationCategory.MEDICAL_NECESSITY,
    "DOCUMENTATION_DIFFERENCE": VariationCategory.MEDICAL_NECESSITY,
    "EXCLUSION_DIFFERENCE": VariationCategory.EXCLUSIONS_RESTRICTIONS,
    "PAYMENT_DIFFERENCE": VariationCategory.CODING_PAYMENT_RULES,
    "SEMANTIC_DIFFERENCE": VariationCategory.MEDICAL_NECESSITY,
    "UNRESOLVED_DIFFERENCE": VariationCategory.MEDICAL_NECESSITY,
    "NO_MATERIAL_DIFFERENCE": VariationCategory.MEDICAL_NECESSITY,
}

_SEVERITY_MAP: dict[str, SeveritySignal] = {
    "CRITICAL": SeveritySignal.HIGH,
    "HIGH": SeveritySignal.HIGH,
    "MODERATE": SeveritySignal.MODERATE,
    "LOW": SeveritySignal.LOW,
    "UNDETERMINED": SeveritySignal.UNKNOWN,
}


def parse_nullable_iso_date(value: Any) -> date | None:
    """Convert `'not_specified'` / empty / null to None; parse ISO dates strictly without inventing."""
    if value is None:
        return None
    if isinstance(value, date):
        return value
    raw = str(value).strip()
    if not raw or raw.lower() == NOT_SPECIFIED:
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _enum_str(value: Any) -> str:
    if value is None:
        return ""
    return str(getattr(value, "value", value))


def index_m1_provenance(
    m1_bundles: list[M1PolicyDocumentBundle] | None,
) -> dict[tuple[str, str], tuple[M1PolicyDocumentBundle, M1PolicyVersionPayload]]:
    """Index Member 1 bundles by (policy_code, version_label) for lossless provenance joining."""
    index: dict[tuple[str, str], tuple[M1PolicyDocumentBundle, M1PolicyVersionPayload]] = {}
    if not m1_bundles:
        return index
    for bundle in m1_bundles:
        for version in bundle.versions:
            index[(bundle.policy_code, version.version_label)] = (bundle, version)
    return index


def build_provenance_block(
    *,
    policy_code: str,
    version_label: str,
    extracted_policy: dict[str, Any],
    m1_index: dict[tuple[str, str], tuple[M1PolicyDocumentBundle, M1PolicyVersionPayload]],
) -> dict[str, Any]:
    """Assemble all 10 critical provenance fields without silently discarding unknowns."""
    meta = extracted_policy.get("metadata") or {}
    pair = m1_index.get((policy_code, version_label))
    if pair is not None:
        bundle, ver = pair
        return {
            "provenance_join_status": "matched_m1_bundle",
            "policy_code": bundle.policy_code,
            "version_label": ver.version_label,
            "source_document_id": ver.source_document_id,
            "source_url": ver.source_url,
            "document_hash": ver.document_hash,
            "effective_date": ver.effective_date.isoformat(),
            "publication_date": ver.publication_date.isoformat() if ver.publication_date else None,
            "retrieval_date": ver.retrieval_date.isoformat(),
            "product_line": bundle.product_line,
            "population": bundle.population,
            "jurisdiction": bundle.jurisdiction,
            "payer_type": bundle.payer.payer_type.value,
            "medicare_reference_only": bool(meta.get("medicare_reference_only", False)),
        }

    eff_date = parse_nullable_iso_date(meta.get("effective_date"))
    return {
        "provenance_join_status": "missing_m1_bundle",
        "policy_code": policy_code,
        "version_label": version_label,
        "source_document_id": meta.get("source_document_name") or NOT_SPECIFIED,
        "source_url": None,
        "document_hash": None,
        "effective_date": eff_date.isoformat() if eff_date else None,
        "publication_date": None,
        "retrieval_date": None,
        "product_line": None,
        "population": None,
        "jurisdiction": None,
        "payer_type": _enum_str(meta.get("payer_type")) or None,
        "medicare_reference_only": bool(meta.get("medicare_reference_only", False)),
    }


def map_verification_status(
    *,
    m2_verification_status: Any | None,
    verified_in_source: bool | None,
    page_number: int | None,
    section_heading: str | None,
) -> tuple[EvidenceVerificationStatus, bool | None, bool | None, bool | None, str | None]:
    """Map Member 2 verification status to M3 conservatively without weakening checks."""
    ver = _enum_str(m2_verification_status).upper()
    has_section = bool(section_heading and section_heading.strip().lower() != NOT_SPECIFIED)
    has_location = page_number is not None and has_section

    if ver == "CONTRADICTED":
        return (
            EvidenceVerificationStatus.CONFLICTING,
            verified_in_source,
            False,
            False,
            "Member 2 marked claim CONTRADICTED against source evidence; requires human review.",
        )

    if ver == "INSUFFICIENT":
        if verified_in_source is False:
            return (
                EvidenceVerificationStatus.UNVERIFIED,
                False,
                False,
                False,
                "Quote was not matched verbatim in source document (unverified).",
            )
        return (
            EvidenceVerificationStatus.INCOMPLETE,
            verified_in_source,
            None,
            None,
            "Member 2 marked supporting evidence INSUFFICIENT.",
        )

    if ver == "PARTIALLY_SUPPORTED":
        return (
            EvidenceVerificationStatus.PARTIAL,
            verified_in_source,
            True if verified_in_source else None,
            False,
            "Member 2 marked PARTIALLY_SUPPORTED; semantic alignment or qualifiers need review.",
        )

    if ver == "SUPPORTED":
        if verified_in_source is True and has_location:
            return (
                EvidenceVerificationStatus.VERIFIED,
                True,
                True,
                True,
                "Verbatim quote matched with page/section and Member 2 SUPPORTED status.",
            )
        if verified_in_source is False:
            return (
                EvidenceVerificationStatus.UNVERIFIED,
                False,
                False,
                False,
                "Downgraded from SUPPORTED because verified_in_source=False.",
            )
        return (
            EvidenceVerificationStatus.INCOMPLETE,
            verified_in_source,
            True if verified_in_source else None,
            True,
            "Incomplete citation metadata (missing page_number or section_heading); cannot mark fully verified.",
        )

    # No Module 2 verification status supplied at all.
    if verified_in_source is False:
        return (
            EvidenceVerificationStatus.UNVERIFIED,
            False,
            False,
            None,
            "Unmatched quote without Member 2 verification report.",
        )
    return (
        EvidenceVerificationStatus.INCOMPLETE,
        verified_in_source,
        None,
        None,
        "Verification report missing; treated conservatively as incomplete.",
    )


def translate_version_diff(
    diff_report: dict[str, Any] | None,
    *,
    is_initial: bool = False,
) -> tuple[ChangeType, StructuredDiffOut]:
    """Translate a Member 2 DifferenceDetectionReport between two versions into M3 ChangeType/diff."""
    if is_initial:
        return ChangeType.INITIAL, StructuredDiffOut()

    if not diff_report:
        return ChangeType.WORDING_ONLY, StructuredDiffOut(
            has_requirement_changes=False,
            has_wording_changes=False,
            changed_requirements=[],
            wording_changes=[],
        )

    findings = list(diff_report.get("findings") or [])
    changed_requirements: list[RequirementChangeItem] = []
    wording_changes: list[str] = []
    has_material = False
    has_wording = False
    has_unresolved = False

    for finding in findings:
        outcome = _enum_str(finding.get("comparison_outcome")).upper()
        category = _enum_str(finding.get("difference_category")).upper()
        finding_id = str(finding.get("finding_id") or "finding")
        stmt_a = str(finding.get("original_statement_a") or "")
        stmt_b = str(finding.get("original_statement_b") or "")
        explanation = str(finding.get("explanation") or "")
        ev_ids = [
            str(ev["evidence_id"])
            for ev in (finding.get("supporting_evidence") or [])
            if ev.get("evidence_id")
        ]

        if outcome in ("CONFIRMED_CONTRADICTION", "MATERIAL_DIFFERENCE"):
            has_material = True
            changed_requirements.append(
                RequirementChangeItem(
                    field=finding_id,
                    label=category.replace("_", " ").title(),
                    previous_value=stmt_a,
                    new_value=stmt_b,
                    change_kind="modified",
                    impact_note=explanation or None,
                    evidence_ids=ev_ids,
                )
            )
        elif outcome in ("REQUIRES_MANUAL_REVIEW", "INSUFFICIENT_INFORMATION"):
            has_unresolved = True
            changed_requirements.append(
                RequirementChangeItem(
                    field=finding_id,
                    label=f"{category.replace('_', ' ').title()} (Needs Review)",
                    previous_value=stmt_a,
                    new_value=stmt_b,
                    change_kind="clarified",
                    impact_note=f"Outcome={outcome}. {explanation}".strip(),
                    evidence_ids=ev_ids,
                )
            )
        else:
            has_wording = True
            wording_changes.append(explanation or f"Non-material wording alignment ({finding_id}).")

    if (has_material or has_unresolved) and has_wording:
        change_type = ChangeType.MIXED
    elif has_material:
        change_type = ChangeType.REQUIREMENT_CHANGE
    elif has_unresolved:
        change_type = ChangeType.MIXED
    else:
        change_type = ChangeType.WORDING_ONLY

    return change_type, StructuredDiffOut(
        has_requirement_changes=has_material or has_unresolved,
        has_wording_changes=has_wording,
        changed_requirements=changed_requirements,
        wording_changes=wording_changes,
    )


def translate_extraction(
    *,
    extracted_policy: dict[str, Any],
    verification_report: dict[str, Any] | None = None,
    version_label: str | None = None,
    version_diff_report: dict[str, Any] | None = None,
    is_initial: bool = False,
    m1_index: dict[tuple[str, str], tuple[M1PolicyDocumentBundle, M1PolicyVersionPayload]]
    | None = None,
) -> M2PolicyVersionExtraction:
    """Translate a Member 2 ExtractedPolicy (+ optional VerificationReport) to M3 schema."""
    meta = extracted_policy.get("metadata") or {}
    policy_code = str(meta.get("policy_id") or NOT_SPECIFIED)
    ver_label = version_label or str(meta.get("policy_version") or "v1.0")
    if ver_label.lower() == NOT_SPECIFIED:
        ver_label = "v1.0"

    prov_block = build_provenance_block(
        policy_code=policy_code,
        version_label=ver_label,
        extracted_policy=extracted_policy,
        m1_index=m1_index or {},
    )
    source_url = prov_block["source_url"] or ""

    # Map statement/field verification statuses from Module 2 VerificationReport.
    ver_by_ev_id: dict[str, Any] = {}
    ver_by_field: dict[str, Any] = {}
    if verification_report:
        for res in verification_report.get("results") or []:
            status = res.get("verification_status")
            field_path = res.get("field_path")
            if field_path:
                ver_by_field[str(field_path)] = status
            for match in res.get("evidence_matches") or []:
                ev_id = match.get("evidence_id")
                if ev_id:
                    ver_by_ev_id[str(ev_id)] = (status, match.get("verified_in_source"))

    evidence_items: list[M2EvidenceVerification] = []
    seen_ev_ids: set[str] = set()

    def _collect_evidence(ev_list: list[dict[str, Any]], field_path: str) -> None:
        for idx, ev in enumerate(ev_list, start=1):
            raw_id = str(ev.get("evidence_id") or f"ev-{policy_code}-{ver_label}-{len(seen_ev_ids) + idx}")
            if raw_id in seen_ev_ids:
                continue
            seen_ev_ids.add(raw_id)

            raw_page = ev.get("page_number")
            page_num = (
                int(raw_page)
                if isinstance(raw_page, int) and not isinstance(raw_page, bool) and raw_page >= 1
                else None
            )
            section = ev.get("section")
            section_heading = (
                None if not section or str(section).strip().lower() == NOT_SPECIFIED else str(section)
            )
            verified_flag = ev.get("verified_in_source")
            m2_status = ver_by_field.get(field_path)
            if raw_id in ver_by_ev_id:
                m2_status, match_verified = ver_by_ev_id[raw_id]
                if match_verified is not None:
                    verified_flag = match_verified

            status, q_exists, q_match, sem_support, notes = map_verification_status(
                m2_verification_status=m2_status,
                verified_in_source=verified_flag,
                page_number=page_num,
                section_heading=section_heading,
            )

            evidence_items.append(
                M2EvidenceVerification(
                    evidence_id=raw_id,
                    policy_code=policy_code,
                    version_label=ver_label,
                    source_document_id=str(
                        prov_block["source_document_id"]
                        or ev.get("source_document_name")
                        or NOT_SPECIFIED
                    ),
                    source_url=source_url,
                    page_number=page_num,
                    section_heading=section_heading,
                    excerpt_text=str(ev.get("text") or "").strip() or "[Missing excerpt text]",
                    field_path=field_path,
                    quote_exists=q_exists,
                    quote_to_field_match=q_match,
                    semantic_support=sem_support,
                    verification_status=status,
                    verification_notes=notes,
                )
            )

    _collect_evidence(list(meta.get("evidence") or []), "metadata.evidence")
    coverage = extracted_policy.get("coverage") or {}
    _collect_evidence(list(coverage.get("evidence") or []), "coverage.evidence")
    for i, c in enumerate(coverage.get("conditions") or []):
        _collect_evidence(list(c.get("evidence") or []), f"coverage.conditions[{i}]")
    for i, c in enumerate(coverage.get("medical_necessity_requirements") or []):
        _collect_evidence(
            list(c.get("evidence") or []), f"coverage.medical_necessity_requirements[{i}]"
        )
    cc = extracted_policy.get("clinical_criteria") or {}
    _collect_evidence(
        list(cc.get("symptom_duration_evidence") or []), "clinical_criteria.symptom_duration"
    )
    for key in (
        "required_symptoms",
        "required_diagnoses",
        "previous_treatments_required",
        "thresholds_and_measurements",
        "other_eligibility_requirements",
    ):
        for i, item in enumerate(cc.get(key) or []):
            _collect_evidence(list(item.get("evidence") or []), f"clinical_criteria.{key}[{i}]")
    auth = extracted_policy.get("authorization") or {}
    _collect_evidence(list(auth.get("evidence") or []), "authorization.evidence")
    for key in ("conditions", "documentation_requirements", "exceptions"):
        for i, item in enumerate(auth.get(key) or []):
            _collect_evidence(list(item.get("evidence") or []), f"authorization.{key}[{i}]")
    for i, excl in enumerate(extracted_policy.get("exclusions") or []):
        _collect_evidence(list(excl.get("evidence") or []), f"exclusions[{i}]")
    for i, pay in enumerate(extracted_policy.get("payment_conditions") or []):
        _collect_evidence(list(pay.get("evidence") or []), f"payment_conditions[{i}]")

    _, structured_diff = translate_version_diff(version_diff_report, is_initial=is_initial)

    snapshot: dict[str, Any] = {
        "coverage_status": _enum_str(coverage.get("status")) or NOT_SPECIFIED,
        "prior_authorization": _enum_str(auth.get("required")) or NOT_SPECIFIED,
        "symptom_duration": cc.get("symptom_duration") or NOT_SPECIFIED,
        "effective_date": prov_block["effective_date"],
        "requires_manual_review": bool(extracted_policy.get("requires_manual_review", False)),
        "medicare_reference_only": bool(meta.get("medicare_reference_only", False)),
        "confidence_is_calibrated": False,
        "_provenance": prov_block,
    }

    return M2PolicyVersionExtraction(
        policy_code=policy_code,
        version_label=ver_label,
        structured_snapshot=snapshot,
        structured_diff=structured_diff,
        normalized_entities=[],
        rule_outputs=[],
        evidence_items=evidence_items,
        neo4j_graph_id=f"networkx-ref-{policy_code.lower()}-{ver_label.replace('.', '-')}",
    )


def translate_comparison_report(
    *,
    diff_report: dict[str, Any],
    comparison_key: str,
    title: str,
    service_category: str,
    procedure_codes: list[str] | None = None,
    baseline_policy_code: str | None = None,
    baseline_label: str = "No directly applicable Medicare baseline identified",
    applicability_aligned: bool = True,
    applicability_notes: str = "",
    payer_name_by_policy: dict[str, str] | None = None,
    version_by_policy: dict[str, str] | None = None,
    is_mock: bool = False,
) -> M2ComparisonBundle:
    """Translate Member 2's DifferenceDetectionReport into M3 M2ComparisonBundle conservatively."""
    payer_map = payer_name_by_policy or {}
    version_map = version_by_policy or {}
    policy_codes = list(diff_report.get("policy_ids") or [])

    rows: list[M2ComparisonRow] = []
    variations: list[M2DetectedVariation] = []

    for finding in diff_report.get("findings") or []:
        finding_id = str(finding.get("finding_id") or "")
        raw_cat = _enum_str(finding.get("difference_category")).upper()
        outcome = _enum_str(finding.get("comparison_outcome")).upper()
        severity_raw = _enum_str(finding.get("severity")).upper()
        ver_a = _enum_str(finding.get("verification_status_a")).upper()
        ver_b = _enum_str(finding.get("verification_status_b")).upper()
        needs_manual = bool(finding.get("requires_manual_review", False))
        supporting_ev = list(finding.get("supporting_evidence") or [])
        ev_ids = [str(ev["evidence_id"]) for ev in supporting_ev if ev.get("evidence_id")]
        all_ev_matched = bool(supporting_ev) and all(
            ev.get("verified_in_source") is True for ev in supporting_ev
        )

        # Strict safeguard: ONLY fully SUPPORTED + source-matched material/contradiction findings
        # without manual-review flags become `verified` variations eligible for Insight Engine.
        if (
            outcome in ("CONFIRMED_CONTRADICTION", "MATERIAL_DIFFERENCE")
            and ver_a == "SUPPORTED"
            and ver_b == "SUPPORTED"
            and not needs_manual
            and all_ev_matched
        ):
            var_verification = VariationVerificationStatus.VERIFIED
        elif (
            needs_manual
            or outcome == "REQUIRES_MANUAL_REVIEW"
            or ver_a in ("PARTIALLY_SUPPORTED", "CONTRADICTED")
            or ver_b in ("PARTIALLY_SUPPORTED", "CONTRADICTED")
        ):
            var_verification = VariationVerificationStatus.NEEDS_REVIEW
        else:
            var_verification = VariationVerificationStatus.UNVERIFIED

        row_status = (
            ComparisonStatus.COMPARABLE
            if (
                outcome == "NON_MATERIAL_DIFFERENCE"
                and raw_cat == "NO_MATERIAL_DIFFERENCE"
                and not needs_manual
            )
            else ComparisonStatus.UNKNOWN
            if var_verification == VariationVerificationStatus.UNVERIFIED
            else ComparisonStatus.DIFFERENT
        )

        pol_a = str(finding.get("policy_a_id") or NOT_SPECIFIED)
        pol_b = str(finding.get("policy_b_id") or NOT_SPECIFIED)
        stmt_a = str(finding.get("original_statement_a") or "")
        stmt_b = str(finding.get("original_statement_b") or "")
        mapped_cat = _DIFF_CATEGORY_MAP.get(raw_cat, VariationCategory.MEDICAL_NECESSITY)

        rows.append(
            M2ComparisonRow(
                criterion_key=finding_id,
                criterion_label=raw_cat.replace("_", " ").title(),
                category=mapped_cat,
                row_status=row_status,
                cells=[
                    M2ComparisonCell(
                        policy_code=pol_a,
                        payer_name=payer_map.get(pol_a, pol_a),
                        status=row_status,
                        normalized_value=str(finding.get("normalized_statement_a") or stmt_a),
                        display_summary=stmt_a,
                        evidence_ids=ev_ids,
                        notes=finding.get("explanation"),
                    ),
                    M2ComparisonCell(
                        policy_code=pol_b,
                        payer_name=payer_map.get(pol_b, pol_b),
                        status=row_status,
                        normalized_value=str(finding.get("normalized_statement_b") or stmt_b),
                        display_summary=stmt_b,
                        evidence_ids=ev_ids,
                        notes=finding.get("explanation"),
                    ),
                ],
            )
        )

        if raw_cat == "NO_MATERIAL_DIFFERENCE" and outcome == "NON_MATERIAL_DIFFERENCE":
            continue

        ctx = finding.get("comparison_context") or {}
        pop_comparable = bool(ctx.get("population_comparable", True))
        app_status = (
            ApplicabilityStatus.ALIGNED
            if (applicability_aligned and pop_comparable)
            else ApplicabilityStatus.PARTIAL
            if pop_comparable
            else ApplicabilityStatus.MISMATCH
        )

        variations.append(
            M2DetectedVariation(
                variation_key=f"m2-{finding_id.replace('::', '-').lower()}",
                service_reference=service_category,
                criterion_key=finding_id,
                category=mapped_cat,
                title=f"{raw_cat.replace('_', ' ').title()}: {finding.get('explanation', '')[:180]}",
                description=str(finding.get("explanation") or ""),
                severity_signal=_SEVERITY_MAP.get(severity_raw, SeveritySignal.UNKNOWN),
                applicability_status=app_status,
                verification_status=var_verification,
                policy_details=[
                    M2VariationPolicyDetail(
                        payer_name=payer_map.get(pol_a, pol_a),
                        policy_code=pol_a,
                        version_label=version_map.get(pol_a, "v1.0"),
                        value=stmt_a,
                        status=row_status,
                        evidence_ids=ev_ids,
                    ),
                    M2VariationPolicyDetail(
                        payer_name=payer_map.get(pol_b, pol_b),
                        policy_code=pol_b,
                        version_label=version_map.get(pol_b, "v1.0"),
                        value=stmt_b,
                        status=row_status,
                        evidence_ids=ev_ids,
                    ),
                ],
                evidence_ids=ev_ids,
                rule_engine_flag=f"M2_{raw_cat}_{outcome}",
            )
        )

    return M2ComparisonBundle(
        comparison_key=comparison_key,
        title=title,
        service_category=service_category,
        procedure_codes=list(procedure_codes or []),
        baseline_policy_code=baseline_policy_code,
        baseline_label=baseline_label,
        compared_policy_codes=policy_codes,
        applicability_aligned=applicability_aligned,
        applicability_notes=applicability_notes
        or str(diff_report.get("disclaimer") or "Translated from Member 2 DifferenceDetectionReport."),
        criteria_matrix=rows,
        variations=variations,
        is_mock=is_mock,
    )


def translate_serialized_graph(
    *,
    serialized_graph: dict[str, Any],
    policy_id: str,
    policy_code: str,
    payer_name: str,
    version_label: str | None = None,
    neo4j_graph_id: str | None = None,
    is_mock: bool = False,
) -> ReasoningGraphOut:
    """Convert Member 2's NetworkX SerializedPolicyGraph into M3 React Flow ReasoningGraphOut.

    Always sets `graph_source="networkx_adapter"` (never claims Neo4j persistence).
    Drops dangling edges cleanly while recording them in `provenance_note`.
    """
    raw_nodes = [n for n in (serialized_graph.get("nodes") or []) if isinstance(n, dict)]
    raw_rels = list(serialized_graph.get("relationships") or [])

    # Deterministic layered placement grouped by mapped column tier, sorted by node_id.
    columns: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for node in sorted(raw_nodes, key=lambda n: str(n.get("node_id") or "")):
        raw_type = _enum_str(node.get("node_type")).upper()
        _, col_idx = _NODE_TYPE_MAP.get(raw_type, ("clinical_criterion", 2))
        columns[col_idx].append(node)

    nodes_out: list[GraphNodeOut] = []
    valid_node_ids: set[str] = set()
    x_step = 280.0
    y_step = 135.0

    for col_idx in sorted(columns.keys()):
        col_nodes = columns[col_idx]
        for row_idx, node in enumerate(col_nodes):
            nid = str(node.get("node_id") or f"node-{col_idx}-{row_idx}")
            valid_node_ids.add(nid)
            raw_type = _enum_str(node.get("node_type")).upper()
            mapped_type, _ = _NODE_TYPE_MAP.get(raw_type, ("clinical_criterion", col_idx))

            ev_refs = list(node.get("evidence_references") or [])
            ev_ids = [str(ref["evidence_id"]) for ref in ev_refs if ref.get("evidence_id")]
            ver_status = _enum_str(node.get("verification_status")) or None

            nodes_out.append(
                GraphNodeOut(
                    id=nid,
                    node_type=mapped_type,  # type: ignore[arg-type]
                    label=str(node.get("display_name") or nid),
                    subtitle=node.get("normalized_name") or raw_type.replace("_", " ").title(),
                    position=GraphNodePosition(x=col_idx * x_step + 40.0, y=row_idx * y_step + 40.0),
                    status=ver_status,
                    metadata={
                        "m2_node_type": raw_type,
                        "source_policy_id": node.get("source_policy_id"),
                        "statement_id": node.get("statement_id"),
                        "concept_id": node.get("concept_id"),
                        "confidence_is_calibrated": False,
                        "requires_manual_review": bool(node.get("requires_manual_review", False)),
                        "review_reasons": list(node.get("review_reasons") or []),
                        "attributes": dict(node.get("attributes") or {}),
                    },
                    evidence_ids=ev_ids,
                )
            )

    edges_out: list[GraphEdgeOut] = []
    dropped_edges: list[str] = []
    for rel in sorted(
        raw_rels,
        key=lambda r: str(r.get("relationship_id") or "") if isinstance(r, dict) else "",
    ):
        if not isinstance(rel, dict):
            dropped_edges.append("non-dict-edge")
            continue
        rid = str(rel.get("relationship_id") or "")
        src = str(rel.get("source_node_id") or "")
        tgt = str(rel.get("target_node_id") or "")
        if not rid or src not in valid_node_ids or tgt not in valid_node_ids:
            dropped_edges.append(rid or f"{src}->{tgt}")
            continue
        raw_rel = _enum_str(rel.get("relationship_type")).upper()
        mapped_rel = _RELATIONSHIP_MAP.get(raw_rel, "APPLIES_TO")
        edges_out.append(
            GraphEdgeOut(
                id=rid,
                source=src,
                target=tgt,
                relationship=mapped_rel,  # type: ignore[arg-type]
                label=raw_rel,
                metadata={
                    "m2_relationship_type": raw_rel,
                    "explanation": rel.get("explanation"),
                    "confidence_is_calibrated": False,
                    "requires_manual_review": bool(rel.get("requires_manual_review", False)),
                },
            )
        )

    note_parts = [
        "Served from Member 2 NetworkX SerializedPolicyGraph via networkx_adapter "
        "(live Neo4j persistence not connected)."
    ]
    if not nodes_out:
        note_parts.append("Graph contains 0 nodes (empty graph).")
    if dropped_edges:
        note_parts.append(
            f"Dropped {len(dropped_edges)} malformed/dangling edge(s): "
            f"{', '.join(dropped_edges[:5])}."
        )

    return ReasoningGraphOut(
        policy_id=policy_id,
        policy_code=policy_code,
        payer_name=payer_name,
        version_label=version_label,
        neo4j_graph_id=neo4j_graph_id or f"networkx-ref-{policy_code.lower()}",
        graph_source="networkx_adapter",
        nodes=nodes_out,
        edges=edges_out,
        provenance_note=" ".join(note_parts),
        is_mock=is_mock,
    )
