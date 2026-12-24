from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "PolicyGraph Sentinel API"
    app_version: str = "0.1.0"
    app_env: str = "development"
    log_level: str = "INFO"
    api_prefix: str = "/api"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Primary canonical database: PostgreSQL (SQLAlchemy 2.x + psycopg3).
    # SQLite may only be supplied explicitly for isolated unit testing.
    database_url: str = (
        "postgresql+psycopg://policygraph:changeme_local_dev@localhost:5432/policygraph"
    )
    sql_echo: bool = False

    # Upstream integration adapter modes (Member 1 & Member 2)
    member1_adapter_mode: Literal["mock", "http", "file"] = "mock"
    member1_base_url: str = "http://localhost:8001"
    member1_timeout_seconds: float = 10.0
    member1_bundles_path: str = "../data/processed/m1_policy_bundles.json"

    member2_adapter_mode: Literal["mock", "http", "file"] = "mock"
    member2_base_url: str = "http://localhost:8002"
    member2_timeout_seconds: float = 10.0
    member2_outputs_dir: str = "../data/processed/member2"

    # Neo4j connection metadata (owned by Member 2; used only as reference metadata)
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_database: str = "neo4j"

    # Auto-seed mock adapter dataset on startup ONLY when DB is empty & in mock mode
    auto_seed_mock_data: bool = Field(default=False)

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_mock_mode(self) -> bool:
        return self.member1_adapter_mode == "mock" or self.member2_adapter_mode == "mock"

    @property
    def database_dialect(self) -> str:
        return self.database_url.split(":", 1)[0].split("+", 1)[0]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
