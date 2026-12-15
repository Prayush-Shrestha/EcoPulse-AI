"""PostgreSQL persistence for analytics snapshots."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.analytics import AnalyticsRecord


class AnalyticsRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        start_timestamp: datetime | None,
        end_timestamp: datetime | None,
        total_observations: int,
        total_consumption_kwh: float,
        average_consumption_kwh: float,
        peak_consumption_kwh: float,
        forecast_count: int,
        anomaly_count: int,
        anomaly_percentage: float,
        label: str | None,
    ) -> AnalyticsRecord:
        record = AnalyticsRecord(
            start_timestamp=start_timestamp,
            end_timestamp=end_timestamp,
            total_observations=total_observations,
            total_consumption_kwh=total_consumption_kwh,
            average_consumption_kwh=average_consumption_kwh,
            peak_consumption_kwh=peak_consumption_kwh,
            forecast_count=forecast_count,
            anomaly_count=anomaly_count,
            anomaly_percentage=anomaly_percentage,
            label=label,
        )
        self.db.add(record)
        self.db.flush()
        return record

    def get(self, record_id: int) -> AnalyticsRecord | None:
        return self.db.get(AnalyticsRecord, record_id)

    def list_history(
        self,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[AnalyticsRecord], int]:
        statement = select(AnalyticsRecord)
        total = int(
            self.db.scalar(select(func.count()).select_from(statement.subquery())) or 0
        )
        rows = self.db.scalars(
            statement.order_by(
                AnalyticsRecord.created_at.desc(),
                AnalyticsRecord.id.desc(),
            )
            .offset(offset)
            .limit(limit)
        ).all()
        return list(rows), total

    def update(self, record: AnalyticsRecord, changes: dict[str, Any]) -> AnalyticsRecord:
        for field, value in changes.items():
            setattr(record, field, value)
        self.db.flush()
        return record

    def delete(self, record: AnalyticsRecord) -> None:
        self.db.delete(record)
        self.db.flush()
