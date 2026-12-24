"""Section-aware, page-aware document chunker and deduplicating merger for large payer policies.

Preserves policy code, version label, source SHA-256 hash, page ranges, and section
headings (carrying headings forward onto continuation pages). Never silently drops
content: filtered non-substantive chunks are retained in `skipped_chunks` with an
explicit `exclusion_reason`.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from schemas.policy_schema import (
    NOT_SPECIFIED,
    AmbiguitySeverity,
    AuthorizationRequiredStatus,
    AuthorizationRequirements,
    ClinicalCriteria,
    CoverageInformation,
    CoverageStatus,
    Evidence,
    ExtractedPolicy,
    ExtractionAuditMetadata,
    ManualReviewFlag,
    PolicyDocumentInput,
    PolicyInputMetadata,
    PolicyMetadata,
    PolicySectionChunk,
    ReviewFlagReason,
)

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\[])")

# Headings clearly representing boilerplate / bibliography / revision logs that can be
# skipped safely (while recording the explicit exclusion reason). Unclassified headings
# are ALWAYS kept so substantive coverage language is never dropped silently.
_DEFAULT_SKIP_HEADING_PATTERNS: tuple[tuple[str, str], ...] = (
    ("clinical evidence", "clinical_evidence_literature_review"),
    ("references", "reference_bibliography"),
    ("bibliography", "reference_bibliography"),
    ("policy history/revision information", "revision_history_boilerplate"),
    ("policy history", "revision_history_boilerplate"),
    ("revision history", "revision_history_boilerplate"),
    ("instructions for use", "copyright_instructions_boilerplate"),
    ("table of contents", "table_of_contents_only"),
    ("description of services", "background_description_only"),
    ("u.s. food and drug administration", "fda_background_only"),
)

# Headings prioritized as substantive policy content (always retained even if mixed).
_SUBSTANTIVE_HEADING_KEYWORDS: tuple[str, ...] = (
    "coverage rationale",
    "coverage criteria",
    "coverage indications",
    "medical necessity",
    "indications",
    "limitations",
    "exclusions",
    "non-covered",
    "prior authorization",
    "authorization",
    "documentation",
    "definitions",
    "benefit considerations",
    "applicable codes",
    "billing",
    "coding",
    "frequency",
    "policy summary",
    "item/service description",
    "decision summary",
)


class ChunkingConfig(BaseModel):
    """Configurable parameters for section/page-aware policy chunking."""

    max_chars: int = Field(default=10_000, ge=200)
    overlap_chars: int = Field(default=400, ge=0)
    min_chunk_chars: int = Field(default=25, ge=1)
    include_relevant_only: bool = True
    skip_heading_patterns: tuple[str, ...] = ()
    max_substantive_chunks: int | None = Field(default=None, ge=1)


class PolicyChunk(BaseModel):
    """A single section- and page-aware chunk carrying full source provenance."""

    chunk_id: str
    policy_code: str
    version_label: str
    source_document_hash: str
    page_start: int | None = None
    page_end: int | None = None
    section_headings: list[str] = Field(default_factory=list)
    text: str
    char_count: int
    token_estimate: int
    included: bool = True
    exclusion_reason: str | None = None
    segments: list[PolicySectionChunk] = Field(default_factory=list)

    def to_document_input(self, base_metadata: PolicyInputMetadata) -> PolicyDocumentInput:
        """Convert this chunk into a Module 1 `PolicyDocumentInput` preserving page/section markers."""
        if self.segments:
            return PolicyDocumentInput(metadata=base_metadata, sections=self.segments)
        heading = " / ".join(self.section_headings) if self.section_headings else None
        return PolicyDocumentInput(
            metadata=base_metadata,
            sections=[
                PolicySectionChunk(
                    section_heading=heading,
                    page_number=self.page_start,
                    page_range=(
                        f"{self.page_start}-{self.page_end}"
                        if self.page_start and self.page_end and self.page_end != self.page_start
                        else None
                    ),
                    text=self.text,
                )
            ],
        )


class ChunkingResult(BaseModel):
    """Full chunking audit output with both included and explicitly skipped chunks."""

    policy_code: str
    version_label: str
    source_document_hash: str
    chunks: list[PolicyChunk] = Field(default_factory=list)
    skipped_chunks: list[PolicyChunk] = Field(default_factory=list)
    total_chars_input: int = 0
    total_chars_included: int = 0
    total_chars_skipped: int = 0


def _estimate_tokens(char_count: int) -> int:
    return max(1, (char_count + 3) // 4) if char_count > 0 else 0


def _classify_heading(heading: str | None, config: ChunkingConfig) -> tuple[bool, str | None]:
    """Decide whether a heading should be kept or skipped, always returning a reason if skipped."""
    if not config.include_relevant_only or not heading:
        return True, None
    lowered = heading.strip().lower()
    if any(kw in lowered for kw in _SUBSTANTIVE_HEADING_KEYWORDS):
        return True, None
    for pat in config.skip_heading_patterns:
        if pat.lower() in lowered:
            return False, f"custom_skip:{pat}"
    for pat, reason in _DEFAULT_SKIP_HEADING_PATTERNS:
        if pat in lowered:
            return False, reason
    return True, None


def _is_table_row(line: str) -> bool:
    stripped = line.strip()
    return stripped.count("|") >= 2 or "\t" in stripped


def _split_long_block(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    """Split text into pieces <= max_chars without cutting sentences or table rows when avoidable."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    # Prefer splitting by paragraph -> line (keeps table rows intact) -> sentence -> hard slice.
    units: list[str] = []
    for para in re.split(r"\n{2,}", cleaned):
        para = para.strip()
        if not para:
            continue
        if len(para) <= max_chars:
            units.append(para)
            continue
        lines = para.splitlines()
        if len(lines) > 1 and (any(_is_table_row(ln) for ln in lines) or all(len(ln) <= max_chars for ln in lines)):
            for ln in lines:
                ln_s = ln.strip()
                if ln_s:
                    units.append(ln_s)
            continue
        sentences = _SENTENCE_SPLIT_RE.split(para)
        for sent in sentences:
            sent = sent.strip()
            if not sent:
                continue
            if len(sent) <= max_chars:
                units.append(sent)
            else:
                # Hard fallback only if a single sentence exceeds max_chars.
                step = max(1, max_chars - min(overlap_chars, max_chars // 4))
                for start in range(0, len(sent), step):
                    piece = sent[start : start + max_chars].strip()
                    if piece:
                        units.append(piece)

    pieces: list[str] = []
    current: list[str] = []
    current_len = 0

    for unit in units:
        sep = "\n" if current else ""
        if current and current_len + len(sep) + len(unit) > max_chars:
            chunk_text = "\n".join(current).strip()
            if chunk_text:
                pieces.append(chunk_text)
            # Carry trailing complete units within overlap_chars (never mid-row/mid-sentence).
            overlap_units: list[str] = []
            ov_len = 0
            if overlap_chars > 0:
                for prev in reversed(current):
                    if ov_len + len(prev) > overlap_chars:
                        break
                    overlap_units.insert(0, prev)
                    ov_len += len(prev) + 1
            current = overlap_units
            current_len = sum(len(u) for u in current) + max(0, len(current) - 1)
            # Guard against infinite growth if overlap + single unit still exceeds max_chars.
            if current and current_len + 1 + len(unit) > max_chars:
                current = []
                current_len = 0
        current.append(unit)
        current_len += (1 if len(current) > 1 else 0) + len(unit)

    if current:
        tail = "\n".join(current).strip()
        if tail:
            pieces.append(tail)
    return pieces


def chunk_passages(
    passages: list[dict[str, Any]],
    *,
    policy_code: str,
    version_label: str,
    source_document_hash: str,
    config: ChunkingConfig | None = None,
) -> ChunkingResult:
    """Chunk ordered Member 1 passages into provenance-preserving LLM request chunks.

    Each passage dict expects: `extracted_text`, optional `page_number`, optional `section_heading`.
    Continuation pages lacking `section_heading` inherit the most recent non-empty heading.
    """
    cfg = config or ChunkingConfig()
    if not passages:
        return ChunkingResult(
            policy_code=policy_code,
            version_label=version_label,
            source_document_hash=source_document_hash,
        )

    total_input = 0
    active_heading: str | None = None
    grouped_segments: list[tuple[str | None, int | None, str, bool, str | None]] = []

    for passage in passages:
        raw_text = str(passage.get("extracted_text") or "").strip()
        if not raw_text:
            continue
        total_input += len(raw_text)
        raw_heading = passage.get("section_heading")
        if raw_heading and str(raw_heading).strip() and str(raw_heading).strip().lower() != NOT_SPECIFIED:
            active_heading = str(raw_heading).strip()
        page_num = passage.get("page_number")
        pno = page_num if isinstance(page_num, int) and not isinstance(page_num, bool) and page_num >= 1 else None
        keep, skip_reason = _classify_heading(active_heading, cfg)
        if len(raw_text) < cfg.min_chunk_chars and keep:
            keep = False
            skip_reason = "below_min_chunk_chars"
        grouped_segments.append((active_heading, pno, raw_text, keep, skip_reason))

    included_chunks: list[PolicyChunk] = []
    skipped_chunks: list[PolicyChunk] = []

    # Separate skipped segments explicitly without losing page/section records.
    kept_stream: list[tuple[str | None, int | None, str]] = []
    skip_idx = 0
    for heading, pno, text, keep, reason in grouped_segments:
        if not keep:
            skip_idx += 1
            skipped_chunks.append(
                PolicyChunk(
                    chunk_id=f"{policy_code}-{version_label}-skip-{skip_idx:03d}",
                    policy_code=policy_code,
                    version_label=version_label,
                    source_document_hash=source_document_hash,
                    page_start=pno,
                    page_end=pno,
                    section_headings=[heading] if heading else [],
                    text=text,
                    char_count=len(text),
                    token_estimate=_estimate_tokens(len(text)),
                    included=False,
                    exclusion_reason=reason or "filtered_non_substantive",
                    segments=[
                        PolicySectionChunk(
                            section_heading=heading,
                            page_number=pno,
                            text=text,
                        )
                    ],
                )
            )
        else:
            kept_stream.append((heading, pno, text))

    # Pack kept segments into chunks <= max_chars, keeping page/section metadata accurate.
    chunk_idx = 0
    buf_segs: list[PolicySectionChunk] = []
    buf_headings: list[str] = []
    buf_pages: list[int] = []
    buf_len = 0

    def _flush() -> None:
        nonlocal chunk_idx, buf_segs, buf_headings, buf_pages, buf_len
        if not buf_segs:
            return
        chunk_idx += 1
        combined_text = "\n\n".join(s.text for s in buf_segs).strip()
        included_chunks.append(
            PolicyChunk(
                chunk_id=f"{policy_code}-{version_label}-chunk-{chunk_idx:03d}",
                policy_code=policy_code,
                version_label=version_label,
                source_document_hash=source_document_hash,
                page_start=min(buf_pages) if buf_pages else None,
                page_end=max(buf_pages) if buf_pages else None,
                section_headings=list(dict.fromkeys(buf_headings)),
                text=combined_text,
                char_count=len(combined_text),
                token_estimate=_estimate_tokens(len(combined_text)),
                included=True,
                exclusion_reason=None,
                segments=list(buf_segs),
            )
        )
        # Preserve small trailing segment overlap when moving to next chunk.
        if cfg.overlap_chars > 0 and buf_segs and len(buf_segs[-1].text) <= cfg.overlap_chars:
            ov = buf_segs[-1]
            buf_segs = [ov]
            buf_headings = [ov.section_heading] if ov.section_heading else []
            buf_pages = [ov.page_number] if ov.page_number is not None else []
            buf_len = len(ov.text)
        else:
            buf_segs = []
            buf_headings = []
            buf_pages = []
            buf_len = 0

    for heading, pno, text in kept_stream:
        pieces = _split_long_block(text, cfg.max_chars, cfg.overlap_chars)
        for piece in pieces:
            sep_len = 2 if buf_segs else 0
            if buf_segs and buf_len + sep_len + len(piece) > cfg.max_chars:
                _flush()
            # Ensure a newly seeded overlap segment never pushes the next chunk over max_chars.
            if buf_segs and buf_len + 2 + len(piece) > cfg.max_chars:
                buf_segs = []
                buf_headings = []
                buf_pages = []
                buf_len = 0
            seg = PolicySectionChunk(section_heading=heading, page_number=pno, text=piece)
            buf_segs.append(seg)
            if heading:
                buf_headings.append(heading)
            if pno is not None:
                buf_pages.append(pno)
            buf_len += (2 if len(buf_segs) > 1 else 0) + len(piece)

    _flush()

    if cfg.max_substantive_chunks is not None and len(included_chunks) > cfg.max_substantive_chunks:
        overflow = included_chunks[cfg.max_substantive_chunks :]
        included_chunks = included_chunks[: cfg.max_substantive_chunks]
        for ov_chunk in overflow:
            skipped_chunks.append(
                ov_chunk.model_copy(
                    update={
                        "included": False,
                        "exclusion_reason": f"pilot_chunk_cap:{cfg.max_substantive_chunks}",
                    }
                )
            )

    return ChunkingResult(
        policy_code=policy_code,
        version_label=version_label,
        source_document_hash=source_document_hash,
        chunks=included_chunks,
        skipped_chunks=skipped_chunks,
        total_chars_input=total_input,
        total_chars_included=sum(c.char_count for c in included_chunks),
        total_chars_skipped=sum(c.char_count for c in skipped_chunks),
    )


def _norm_key(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _merge_evidence(existing: list[Evidence], incoming: list[Evidence]) -> list[Evidence]:
    seen = {(_norm_key(e.text), e.page_number) for e in existing}
    out = list(existing)
    for ev in incoming:
        k = (_norm_key(ev.text), ev.page_number)
        if k not in seen:
            seen.add(k)
            out.append(ev)
    return out


def merge_extracted_policies(
    policies: list[ExtractedPolicy],
    *,
    metadata_override: PolicyInputMetadata | None = None,
) -> ExtractedPolicy:
    """Merge chunk-level `ExtractedPolicy` objects into one deduplicated policy record."""
    if not policies:
        raise ValueError("merge_extracted_policies requires at least one ExtractedPolicy.")

    first_meta = policies[0].metadata
    proc_codes: list[str] = []
    for p in policies:
        for code in p.metadata.procedure_codes:
            c = code.strip()
            if c and c not in proc_codes:
                proc_codes.append(c)

    def _pick(field_name: str) -> str:
        if metadata_override and getattr(metadata_override, field_name, None):
            return str(getattr(metadata_override, field_name))
        for p in policies:
            val = getattr(p.metadata, field_name)
            if val and val != NOT_SPECIFIED:
                return str(val)
        return NOT_SPECIFIED

    payer_type = (
        metadata_override.payer_type
        if metadata_override and metadata_override.payer_type is not None
        else next(
            (p.metadata.payer_type for p in policies if p.metadata.payer_type.value != NOT_SPECIFIED),
            first_meta.payer_type,
        )
    )
    meta_ev: list[Evidence] = []
    for p in policies:
        meta_ev = _merge_evidence(meta_ev, p.metadata.evidence)

    merged_meta = PolicyMetadata(
        policy_id=_pick("policy_id"),
        payer_name=_pick("payer_name"),
        payer_type=payer_type,
        policy_title=_pick("policy_title"),
        procedure_name=_pick("procedure_name"),
        procedure_codes=proc_codes,
        policy_version=_pick("policy_version"),
        effective_date=_pick("effective_date"),
        source_document_name=_pick("source_document_name"),
        medicare_reference_only=any(p.metadata.medicare_reference_only for p in policies),
        evidence=meta_ev,
    )

    review_flags: list[ManualReviewFlag] = []
    seen_flags: set[tuple[str, str, str]] = set()
    for p in policies:
        for fl in p.manual_review_flags:
            fk = (fl.reason.value, fl.field_path, _norm_key(fl.description))
            if fk not in seen_flags:
                seen_flags.add(fk)
                review_flags.append(fl)

    # Coverage status reconciliation (flag disagreements rather than guessing).
    cov_statuses = [p.coverage.status for p in policies if p.coverage.status != CoverageStatus.NOT_SPECIFIED]
    unique_cov = list(dict.fromkeys(cov_statuses))
    if not unique_cov:
        cov_status = CoverageStatus.NOT_SPECIFIED
    elif len(unique_cov) == 1:
        cov_status = unique_cov[0]
    elif CoverageStatus.CONDITIONAL in unique_cov:
        cov_status = CoverageStatus.CONDITIONAL
        review_flags.append(
            ManualReviewFlag(
                reason=ReviewFlagReason.CONTRADICTORY,
                severity=AmbiguitySeverity.LOW,
                field_path="coverage.status",
                description=f"Multiple coverage statuses across chunks: {[s.value for s in unique_cov]}",
                conflicting_statements=[s.value for s in unique_cov],
            )
        )
    else:
        cov_status = CoverageStatus.NOT_SPECIFIED
        review_flags.append(
            ManualReviewFlag(
                reason=ReviewFlagReason.CONTRADICTORY,
                severity=AmbiguitySeverity.HIGH,
                field_path="coverage.status",
                description=f"Conflicting coverage statuses across chunks: {[s.value for s in unique_cov]}",
                conflicting_statements=[s.value for s in unique_cov],
            )
        )

    def _dedup_evidenced(items_lists: list[list[Any]], key_attr: str) -> list[Any]:
        merged: list[Any] = []
        idx_by_key: dict[str, int] = {}
        for lst in items_lists:
            for item in lst:
                k = _norm_key(getattr(item, key_attr))
                if k in idx_by_key:
                    pos = idx_by_key[k]
                    prev = merged[pos]
                    merged[pos] = prev.model_copy(
                        update={"evidence": _merge_evidence(prev.evidence, item.evidence)}
                    )
                else:
                    idx_by_key[k] = len(merged)
                    merged.append(item)
        return merged

    cov_conditions = _dedup_evidenced([p.coverage.conditions for p in policies], "statement")
    med_nec = _dedup_evidenced(
        [p.coverage.medical_necessity_requirements for p in policies], "statement"
    )
    cov_ev: list[Evidence] = []
    for p in policies:
        cov_ev = _merge_evidence(cov_ev, p.coverage.evidence)
    cov_summary = next((p.coverage.summary for p in policies if p.coverage.summary != NOT_SPECIFIED), NOT_SPECIFIED)

    req_symptoms = _dedup_evidenced([p.clinical_criteria.required_symptoms for p in policies], "description")
    req_diags = _dedup_evidenced([p.clinical_criteria.required_diagnoses for p in policies], "description")
    prev_tx = _dedup_evidenced([p.clinical_criteria.previous_treatments_required for p in policies], "description")
    other_elig = _dedup_evidenced([p.clinical_criteria.other_eligibility_requirements for p in policies], "description")

    # Threshold dedup by (metric_name, operator, value, unit).
    thresholds: list[Any] = []
    thr_idx: dict[tuple[str, str, str, str], int] = {}
    for p in policies:
        for thr in p.clinical_criteria.thresholds_and_measurements:
            tk = (_norm_key(thr.metric_name), thr.operator, _norm_key(thr.value), _norm_key(thr.unit))
            if tk in thr_idx:
                pos = thr_idx[tk]
                thresholds[pos] = thresholds[pos].model_copy(
                    update={"evidence": _merge_evidence(thresholds[pos].evidence, thr.evidence)}
                )
            else:
                thr_idx[tk] = len(thresholds)
                thresholds.append(thr)

    dur_ev: list[Evidence] = []
    for p in policies:
        dur_ev = _merge_evidence(dur_ev, p.clinical_criteria.symptom_duration_evidence)
    symp_dur = next(
        (p.clinical_criteria.symptom_duration for p in policies if p.clinical_criteria.symptom_duration != NOT_SPECIFIED),
        NOT_SPECIFIED,
    )

    auth_statuses = [
        p.authorization.required
        for p in policies
        if p.authorization.required != AuthorizationRequiredStatus.NOT_SPECIFIED
    ]
    unique_auth = list(dict.fromkeys(auth_statuses))
    if not unique_auth:
        auth_req = AuthorizationRequiredStatus.NOT_SPECIFIED
    elif len(unique_auth) == 1:
        auth_req = unique_auth[0]
    else:
        auth_req = AuthorizationRequiredStatus.CONDITIONAL
        review_flags.append(
            ManualReviewFlag(
                reason=ReviewFlagReason.CONTRADICTORY,
                severity=AmbiguitySeverity.MEDIUM,
                field_path="authorization.required",
                description=f"Multiple authorization statuses across chunks: {[s.value for s in unique_auth]}",
                conflicting_statements=[s.value for s in unique_auth],
            )
        )

    auth_ev: list[Evidence] = []
    for p in policies:
        auth_ev = _merge_evidence(auth_ev, p.authorization.evidence)
    auth_turnaround = next(
        (p.authorization.turnaround_or_validity for p in policies if p.authorization.turnaround_or_validity != NOT_SPECIFIED),
        NOT_SPECIFIED,
    )

    exclusions = _dedup_evidenced([p.exclusions for p in policies], "description")
    payments = _dedup_evidenced([p.payment_conditions for p in policies], "description")

    # Assign deterministic global sequential evidence IDs across merged policy.
    ev_seq = 0
    grounded = exact = norm = unverified = 0

    def _renumber(items: list[Evidence]) -> list[Evidence]:
        nonlocal ev_seq, grounded, exact, norm, unverified
        out: list[Evidence] = []
        for ev in items:
            ev_seq += 1
            if ev.verified_in_source is True:
                grounded += 1
                if ev.match_type == "exact":
                    exact += 1
                elif ev.match_type == "normalized_whitespace":
                    norm += 1
            elif ev.verified_in_source is False:
                unverified += 1
            out.append(ev.model_copy(update={"evidence_id": f"EV-{ev_seq:03d}"}))
        return out

    merged_meta = merged_meta.model_copy(update={"evidence": _renumber(merged_meta.evidence)})
    cov_conditions = [c.model_copy(update={"evidence": _renumber(c.evidence)}) for c in cov_conditions]
    med_nec = [c.model_copy(update={"evidence": _renumber(c.evidence)}) for c in med_nec]
    req_symptoms = [c.model_copy(update={"evidence": _renumber(c.evidence)}) for c in req_symptoms]
    req_diags = [c.model_copy(update={"evidence": _renumber(c.evidence)}) for c in req_diags]
    prev_tx = [c.model_copy(update={"evidence": _renumber(c.evidence)}) for c in prev_tx]
    other_elig = [c.model_copy(update={"evidence": _renumber(c.evidence)}) for c in other_elig]
    thresholds = [t.model_copy(update={"evidence": _renumber(t.evidence)}) for t in thresholds]
    auth_conds = [
        c.model_copy(update={"evidence": _renumber(c.evidence)})
        for c in _dedup_evidenced([p.authorization.conditions for p in policies], "statement")
    ]
    auth_docs = [
        c.model_copy(update={"evidence": _renumber(c.evidence)})
        for c in _dedup_evidenced([p.authorization.documentation_requirements for p in policies], "statement")
    ]
    auth_excs = [
        c.model_copy(update={"evidence": _renumber(c.evidence)})
        for c in _dedup_evidenced([p.authorization.exceptions for p in policies], "statement")
    ]
    exclusions = [e.model_copy(update={"evidence": _renumber(e.evidence)}) for e in exclusions]
    payments = [pay.model_copy(update={"evidence": _renumber(pay.evidence)}) for pay in payments]

    audit_model = next(
        (
            p.extraction_audit.model_name
            for p in policies
            if p.extraction_audit and p.extraction_audit.model_name != NOT_SPECIFIED
        ),
        NOT_SPECIFIED,
    )

    return ExtractedPolicy(
        metadata=merged_meta,
        coverage=CoverageInformation(
            status=cov_status,
            summary=cov_summary,
            conditions=cov_conditions,
            medical_necessity_requirements=med_nec,
            evidence=_renumber(cov_ev),
        ),
        clinical_criteria=ClinicalCriteria(
            required_symptoms=req_symptoms,
            required_diagnoses=req_diags,
            symptom_duration=symp_dur,
            symptom_duration_evidence=_renumber(dur_ev),
            previous_treatments_required=prev_tx,
            thresholds_and_measurements=thresholds,
            other_eligibility_requirements=other_elig,
        ),
        authorization=AuthorizationRequirements(
            required=auth_req,
            conditions=auth_conds,
            documentation_requirements=auth_docs,
            exceptions=auth_excs,
            turnaround_or_validity=auth_turnaround,
            evidence=_renumber(auth_ev),
        ),
        exclusions=exclusions,
        payment_conditions=payments,
        manual_review_flags=review_flags,
        requires_manual_review=any(p.requires_manual_review for p in policies) or bool(review_flags),
        extraction_audit=ExtractionAuditMetadata(
            model_name=audit_model,
            caller_metadata_provided=metadata_override is not None,
            evidence_grounded_count=grounded,
            evidence_exact_match_count=exact,
            evidence_normalized_match_count=norm,
            evidence_unverified_count=unverified,
        ),
    )
