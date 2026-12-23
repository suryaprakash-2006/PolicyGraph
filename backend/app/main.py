from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select

from app.api.router import api_router
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.integrations.member1_ingestion import get_member1_adapter
from app.integrations.member2_ai_engine import get_member2_adapter
from app.models.entities import Policy
from app.services.seed_service import load_from_adapters

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging(settings.log_level)
    logger.info(
        "Starting %s v%s (db=%s, member1=%s, member2=%s)",
        settings.app_name,
        settings.app_version,
        settings.database_dialect,
        settings.member1_adapter_mode,
        settings.member2_adapter_mode,
    )
    if settings.auto_seed_mock_data and settings.is_mock_mode:
        try:
            with SessionLocal() as db:
                existing = db.scalar(select(func.count(Policy.id))) or 0
                if existing == 0:
                    load_from_adapters(
                        db,
                        get_member1_adapter(settings),
                        get_member2_adapter(settings),
                    )
        except Exception as exc:  # pragma: no cover - startup resilience when DB offline
            logger.warning("Skipping auto-seed on startup: %s", exc)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Evidence-backed healthcare payer policy benchmarking, version tracking, "
            "Policy Reasoning Graph gateway, and deterministic Payment Integrity review API. "
            "Decision support for human review only — outputs do not establish fraud, "
            "confirmed overpayment, or financial loss."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
        allow_headers=["*"],
    )

    register_exception_handlers(application)
    application.include_router(api_router, prefix=settings.api_prefix)
    return application


app = create_app()
