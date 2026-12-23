from __future__ import annotations

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.integrations.member1_ingestion import Member1IngestionAdapter, get_member1_adapter
from app.integrations.member2_ai_engine import Member2AIEngineAdapter, get_member2_adapter


def get_m1_adapter(settings: Settings = Depends(get_settings)) -> Member1IngestionAdapter:
    return get_member1_adapter(settings)


def get_m2_adapter(settings: Settings = Depends(get_settings)) -> Member2AIEngineAdapter:
    return get_member2_adapter(settings)
