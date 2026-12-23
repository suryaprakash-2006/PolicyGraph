from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel

from app.models.enums import EvidenceVerificationStatus


class EvidenceReferenceOut(BaseModel):
    id: str
    policy_id: str
    policy_code: str
    policy_title: str
    payer_name: str
    policy_version_id: str
    version_label: str
    effective_date: date
    source_document_id: str
    source_url: str
    page_number: int | None = None
    section_heading: str | None = None
    excerpt_text: str
    field_path: str | None = None
    quote_exists: bool | None = None
    quote_to_field_match: bool | None = None
    semantic_support: bool | None = None
    verification_status: EvidenceVerificationStatus
    verification_notes: str | None = None
    is_complete: bool
    warning_message: str | None = None
    is_mock: bool
    created_at: datetime
