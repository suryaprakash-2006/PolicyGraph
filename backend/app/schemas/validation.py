from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel

from app.models.enums import MeasurementStatus, ValidationArea


class ValidationMetricOut(BaseModel):
    id: str
    metric_key: str
    area: ValidationArea
    metric_name: str
    metric_value: float | None = None
    unit: str
    sample_size: int | None = None
    measurement_status: MeasurementStatus
    notes: str
    measured_at: datetime | None = None
    is_mock: bool


class ValidationMetricsResponse(BaseModel):
    items: list[ValidationMetricOut]
    total: int
    measured_count: int
    not_yet_measured_count: int
    mock_placeholder_count: int
    evaluation_notice: str = (
        "No accuracy result is claimed until the manually labelled reference set "
        "(10-15 policies) is evaluated. Quote existence and semantic support are "
        "tracked as separate checks."
    )
