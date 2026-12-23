"""CLI script to explicitly populate PostgreSQL using Member 1 & Member 2 adapters.

Usage (from backend/):
    python -m scripts.seed_mock_data
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.integrations.member1_ingestion import get_member1_adapter
from app.integrations.member2_ai_engine import get_member2_adapter
from app.services.seed_service import load_from_adapters


def main() -> None:
    settings = get_settings()
    if not settings.is_mock_mode:
        print(
            "Warning: running adapter sync with live HTTP adapters "
            f"(M1={settings.member1_adapter_mode}, M2={settings.member2_adapter_mode})."
        )
    with SessionLocal() as db:
        summary = load_from_adapters(
            db,
            get_member1_adapter(settings),
            get_member2_adapter(settings),
            include_placeholder_validation_metrics=settings.is_mock_mode,
        )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
