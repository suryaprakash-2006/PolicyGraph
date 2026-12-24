from __future__ import annotations

from datetime import datetime
from typing import Any, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class DataModeInfo(BaseModel):
    member1_adapter: Literal["mock", "http", "file"]
    member2_adapter: Literal["mock", "http", "file"]
    mock_data_active: bool
    database_dialect: str
    disclaimer: str = (
        "Decision support for human review only. Policy variations do not establish "
        "fraud, confirmed overpayment, or financial loss."
    )


class HealthComponent(BaseModel):
    status: Literal["ok", "degraded", "unavailable", "mock"]
    detail: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str
    version: str
    timestamp: datetime
    database: HealthComponent
    member1_ingestion: HealthComponent
    member2_ai_engine: HealthComponent
    neo4j_graph_store: HealthComponent
    mock_data_active: bool


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Any = None
    timestamp: datetime


class ErrorResponse(BaseModel):
    error: ErrorDetail


class PaginatedResponse[T](BaseModel):
    items: list[T]
    total: int = Field(ge=0)
    limit: int = Field(ge=1)
    offset: int = Field(ge=0)
    mock_data_active: bool = False
