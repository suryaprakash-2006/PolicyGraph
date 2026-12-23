from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.entities import EvidenceReference
from app.models.enums import EvidenceVerificationStatus
from app.repositories.benchmark_repo import EvidenceRepository
from app.schemas.evidence import EvidenceReferenceOut


def build_evidence_out(ev: EvidenceReference) -> EvidenceReferenceOut:
    """Serialize an evidence reference with explicit completeness and verification warnings."""
    status = EvidenceVerificationStatus(ev.verification_status)
    has_location = ev.page_number is not None and bool(ev.section_heading)
    is_complete = has_location and status == EvidenceVerificationStatus.VERIFIED

    warning: str | None = None
    if status == EvidenceVerificationStatus.UNVERIFIED:
        warning = (
            "Unverified evidence: candidate citation failed quote-existence check. "
            "Do not use as sole support for benchmarking or review leads."
        )
    elif status == EvidenceVerificationStatus.INCOMPLETE:
        warning = (
            "Incomplete evidence: page reference missing or source excerpt truncated (e.g., OCR issue). "
            "Inspect original source document before relying on this passage."
        )
    elif status == EvidenceVerificationStatus.CONFLICTING:
        warning = (
            "Conflicting evidence: source document contains internally inconsistent statements. "
            "Requires human analyst resolution."
        )
    elif status == EvidenceVerificationStatus.PARTIAL:
        warning = (
            "Partial verification: quote exists, but semantic support for the mapped field is "
            "ambiguous or unconfirmed."
        )
    elif not has_location:
        warning = "Missing page number or section heading metadata."

    return EvidenceReferenceOut(
        id=ev.id,
        policy_id=ev.policy_id,
        policy_code=ev.policy.policy_code,
        policy_title=ev.policy.title,
        payer_name=ev.policy.payer.name,
        policy_version_id=ev.policy_version_id,
        version_label=ev.policy_version.version_label,
        effective_date=ev.policy_version.effective_date,
        source_document_id=ev.source_document_id,
        source_url=ev.source_url,
        page_number=ev.page_number,
        section_heading=ev.section_heading,
        excerpt_text=ev.excerpt_text,
        field_path=ev.field_path,
        quote_exists=ev.quote_exists,
        quote_to_field_match=ev.quote_to_field_match,
        semantic_support=ev.semantic_support,
        verification_status=status,
        verification_notes=ev.verification_notes,
        is_complete=is_complete,
        warning_message=warning,
        is_mock=ev.is_mock,
        created_at=ev.created_at,
    )


class EvidenceService:
    def __init__(self, db: Session) -> None:
        self.repo = EvidenceRepository(db)

    def get_evidence(self, evidence_id: str) -> EvidenceReferenceOut:
        ev = self.repo.get_by_id(evidence_id)
        if not ev:
            raise NotFoundError(f"Evidence reference '{evidence_id}' was not found.")
        return build_evidence_out(ev)

    def list_evidence(
        self,
        *,
        policy_id: str | None = None,
        verification_status: str | None = None,
        search: str | None = None,
    ) -> list[EvidenceReferenceOut]:
        rows = self.repo.list_evidence(
            policy_id=policy_id,
            verification_status=verification_status,
            search=search,
        )
        return [build_evidence_out(ev) for ev in rows]

    def get_many(self, evidence_ids: list[str]) -> list[EvidenceReferenceOut]:
        rows = self.repo.get_many_by_ids(evidence_ids)
        by_id = {ev.id: build_evidence_out(ev) for ev in rows}
        return [by_id[eid] for eid in evidence_ids if eid in by_id]
