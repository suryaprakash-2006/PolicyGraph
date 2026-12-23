from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Force explicit SQLite in-memory unit-test fallback (never used in production).
os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["MEMBER1_ADAPTER_MODE"] = "mock"
os.environ["MEMBER2_ADAPTER_MODE"] = "mock"
os.environ["AUTO_SEED_MOCK_DATA"] = "false"

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.integrations.member1_ingestion import MockMember1IngestionAdapter
from app.integrations.member2_ai_engine import MockMember2AIEngineAdapter
from app.main import create_app
from app.services.seed_service import load_from_adapters

get_settings.cache_clear()


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = TestingSession()
    try:
        load_from_adapters(
            session,
            MockMember1IngestionAdapter(),
            MockMember2AIEngineAdapter(),
            include_placeholder_validation_metrics=True,
        )
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> TestClient:
    app = create_app()

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
