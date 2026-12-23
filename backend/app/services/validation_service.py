from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.enums import MeasurementStatus, ValidationArea
from app.repositories.insight_repo import ValidationRepository
from app.schemas.validation import ValidationMetricOut, ValidationMetricsResponse


class ValidationService:
    def __init__(self, db: Session) -> None:
        self.repo = ValidationRepository(db)

    def list_metrics(self, *, area: str | None = None) -> ValidationMetricsResponse:
        rows = self.repo.list_metrics(area=area)
        items = [
            ValidationMetricOut(
                id=r.id,
                metric_key=r.metric_key,
                area=ValidationArea(r.area),
                metric_name=r.metric_name,
                metric_value=r.metric_value,
                unit=r.unit,
                sample_size=r.sample_size,
                measurement_status=MeasurementStatus(r.measurement_status),
                notes=r.notes,
                measured_at=r.measured_at,
                is_mock=r.is_mock,
            )
            for r in rows
        ]
        return ValidationMetricsResponse(
            items=items,
            total=len(items),
            measured_count=sum(
                1 for i in items if i.measurement_status == MeasurementStatus.MEASURED
            ),
            not_yet_measured_count=sum(
                1
                for i in items
                if i.measurement_status == MeasurementStatus.NOT_YET_MEASURED
            ),
            mock_placeholder_count=sum(
                1
                for i in items
                if i.measurement_status == MeasurementStatus.MOCK_PLACEHOLDER
            ),
        )
