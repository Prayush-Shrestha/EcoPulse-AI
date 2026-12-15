"""Persisted analytics snapshots.

The live analytics view is always computed from the stored energy readings and
the persisted forecast/anomaly history. A snapshot records the key totals at a
point in time so the Phase 5 analytics history can be listed and managed.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Identity,
    Numeric,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AnalyticsRecord(Base):
    """One saved summary of the live analytics view."""

    __tablename__ = "analytics_records"
    __table_args__ = (
        CheckConstraint(
            "total_observations >= 0",
            name="ck_analytics_records_total_observations_non_negative",
        ),
        CheckConstraint(
            "total_consumption_kwh >= 0",
            name="ck_analytics_records_total_consumption_non_negative",
        ),
        CheckConstraint(
            "average_consumption_kwh >= 0",
            name="ck_analytics_records_average_consumption_non_negative",
        ),
        CheckConstraint(
            "peak_consumption_kwh >= 0",
            name="ck_analytics_records_peak_consumption_non_negative",
        ),
        CheckConstraint(
            "forecast_count >= 0",
            name="ck_analytics_records_forecast_count_non_negative",
        ),
        CheckConstraint(
            "anomaly_count >= 0",
            name="ck_analytics_records_anomaly_count_non_negative",
        ),
        CheckConstraint(
            "anomaly_percentage >= 0 AND anomaly_percentage <= 100",
            name="ck_analytics_records_anomaly_percentage_range",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    )
    start_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=False),
        nullable=True,
        index=True,
    )
    end_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=False),
        nullable=True,
    )
    total_observations: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_consumption_kwh: Mapped[Decimal] = mapped_column(Numeric(18, 9), nullable=False)
    average_consumption_kwh: Mapped[Decimal] = mapped_column(Numeric(18, 9), nullable=False)
    peak_consumption_kwh: Mapped[Decimal] = mapped_column(Numeric(18, 9), nullable=False)
    forecast_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    anomaly_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    anomaly_percentage: Mapped[Decimal] = mapped_column(Numeric(8, 4), nullable=False)
    label: Mapped[str | None] = mapped_column(String(120), nullable=True)
