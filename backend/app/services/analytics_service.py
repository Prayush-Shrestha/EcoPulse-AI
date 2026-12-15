"""Application-level analytics composed from real stored records."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from app.core.errors import (
    InsufficientHistoryError,
    ModelUnavailableError,
    NotFoundError,
    PredictionError,
)
from app.ml.inference import FORECAST_ROLLING_WINDOWS
from app.ml.model_loader import ModelRegistry, get_model_registry
from app.models.analytics import AnalyticsRecord
from app.repositories.analytics_repository import AnalyticsRepository
from app.repositories.anomaly_repository import AnomalyRepository
from app.repositories.energy_repository import EnergyRepository
from app.repositories.forecast_repository import ForecastRepository
from app.schemas.analytics import (
    AdvancedPatternsResponse,
    AnalyticsHistoryResponse,
    AnalyticsOverviewResponse,
    AnalyticsRecordResponse,
    AnalyticsWindow,
    AnomalyInsightsResponse,
    AnomalyOverview,
    ComparisonResponse,
    ConsumptionPatternsResponse,
    EnergyOverview,
    ForecastOverview,
    ForecastPerformanceResponse,
    HourlyPatternPoint,
    InsightsResponse,
    MonthlyPatternPoint,
    RecommendationsResponse,
    WeekdayPatternPoint,
)
from app.schemas.energy import EnergyAggregatePoint
from app.services import advanced_analytics
from app.services.energy_service import _expected_observations
from app.services.forecast_evaluation import (
    prediction_frame,
    series_points,
)

DAY_NAMES = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]
MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


class AnalyticsService:
    def __init__(
        self,
        db: Session,
        registry: ModelRegistry | None = None,
    ) -> None:
        self.db = db
        self.energy_repository = EnergyRepository(db)
        self.forecast_repository = ForecastRepository(db)
        self.anomaly_repository = AnomalyRepository(db)
        self.analytics_repository = AnalyticsRepository(db)
        self.registry = registry or get_model_registry()

    def overview(self) -> AnalyticsOverviewResponse:
        summary = self.energy_repository.summary(start=None, end=None)
        hourly_rows, _ = self.energy_repository.aggregate(
            granularity="hour",
            start=None,
            end=None,
            limit=48,
            offset=0,
            descending=True,
        )
        daily_rows, _ = self.energy_repository.aggregate(
            granularity="day",
            start=None,
            end=None,
            limit=30,
            offset=0,
            descending=True,
        )

        def build_points(rows: list[tuple], granularity: str) -> list[EnergyAggregatePoint]:
            points = []
            for period_start, consumption, count in reversed(rows):
                expected = _expected_observations(granularity, period_start)
                points.append(
                    EnergyAggregatePoint(
                        period_start=period_start,
                        consumption_kwh=consumption,
                        observation_count=count,
                        expected_observations=expected,
                        is_complete=count == expected,
                    )
                )
            return points

        forecast = self.forecast_repository.overview()
        anomaly = self.anomaly_repository.overview()

        return AnalyticsOverviewResponse(
            energy=EnergyOverview(
                start_timestamp=summary["start_timestamp"],
                end_timestamp=summary["end_timestamp"],
                total_observations=summary["total_observations"],
                total_consumption_kwh=summary["total_consumption_kwh"],
                average_consumption_kwh=summary["average_consumption_kwh"],
                peak_consumption_kwh=summary["maximum_consumption_kwh"],
            ),
            forecast=ForecastOverview(**forecast),
            anomaly=AnomalyOverview(**anomaly),
            hourly_trend=build_points(hourly_rows, "hour"),
            daily_trend=build_points(daily_rows, "day"),
        )

    def persist_snapshot(
        self,
        *,
        label: str | None = None,
    ) -> tuple[AnalyticsOverviewResponse, AnalyticsRecord]:
        """Compute the live overview and save a summary record."""

        overview = self.overview()
        record = self.analytics_repository.create(
            start_timestamp=overview.energy.start_timestamp,
            end_timestamp=overview.energy.end_timestamp,
            total_observations=overview.energy.total_observations,
            total_consumption_kwh=overview.energy.total_consumption_kwh,
            average_consumption_kwh=overview.energy.average_consumption_kwh,
            peak_consumption_kwh=overview.energy.peak_consumption_kwh,
            forecast_count=overview.forecast.total_predictions,
            anomaly_count=overview.anomaly.total_anomalies,
            anomaly_percentage=overview.anomaly.anomaly_percentage,
            label=label,
        )
        self.db.commit()
        self.db.refresh(record)
        return overview, record

    def history(self, *, limit: int, offset: int) -> AnalyticsHistoryResponse:
        rows, total = self.analytics_repository.list_history(
            limit=limit,
            offset=offset,
        )
        return AnalyticsHistoryResponse(
            items=[AnalyticsRecordResponse.model_validate(row) for row in rows],
            total=total,
            limit=limit,
            offset=offset,
        )

    def get_record(self, record_id: int) -> AnalyticsRecordResponse:
        record = self.analytics_repository.get(record_id)
        if record is None:
            raise NotFoundError("Analytics record not found.")
        return AnalyticsRecordResponse.model_validate(record)

    def update_record(
        self,
        record_id: int,
        *,
        label: str | None,
    ) -> AnalyticsRecordResponse:
        record = self.analytics_repository.get(record_id)
        if record is None:
            raise NotFoundError("Analytics record not found.")
        self.analytics_repository.update(record, {"label": label})
        self.db.commit()
        self.db.refresh(record)
        return AnalyticsRecordResponse.model_validate(record)

    def delete_record(self, record_id: int) -> None:
        record = self.analytics_repository.get(record_id)
        if record is None:
            raise NotFoundError("Analytics record not found.")
        self.analytics_repository.delete(record)
        self.db.commit()

    def consumption_patterns(self) -> ConsumptionPatternsResponse:
        return ConsumptionPatternsResponse(
            hourly=[
                HourlyPatternPoint(
                    hour=hour,
                    average_consumption_kwh=average,
                    observation_count=count,
                )
                for hour, average, count in self.energy_repository.hourly_pattern()
            ],
            weekday=[
                WeekdayPatternPoint(
                    day_of_week=day,
                    day_name=DAY_NAMES[day],
                    average_consumption_kwh=average,
                    observation_count=count,
                )
                for day, average, count in self.energy_repository.weekday_pattern()
            ],
            monthly=[
                MonthlyPatternPoint(
                    month=month,
                    month_name=MONTH_NAMES[month - 1],
                    average_consumption_kwh=average,
                    observation_count=count,
                )
                for month, average, count in self.energy_repository.monthly_pattern()
            ],
        )

    # ------------------------------------------------------------------
    # Phase 7 advanced analytics
    # ------------------------------------------------------------------

    def _summary(self) -> dict:
        return self.energy_repository.summary(start=None, end=None)

    def _pattern_payload(self) -> dict:
        summary = self._summary()
        hourly_rows: list[tuple[datetime, float, int]] = []
        if summary["end_timestamp"] is not None:
            hourly_rows = self.energy_repository.hourly_totals(
                start=summary["end_timestamp"] - timedelta(days=30),
                end=summary["end_timestamp"],
            )
        return advanced_analytics.build_patterns(
            daily_rows=self.energy_repository.daily_totals(),
            hourly_rows=hourly_rows,
            dataset_start=summary["start_timestamp"],
            dataset_end=summary["end_timestamp"],
        )

    def advanced_patterns(self) -> AdvancedPatternsResponse:
        payload = self._pattern_payload()
        return AdvancedPatternsResponse(
            generated_at=datetime.now(UTC),
            **payload,
        )

    def _backtest_payload(self, hours: int) -> dict:
        artifact = self.registry.require_forecast()
        latest = self.energy_repository.latest_complete_hour()
        if latest is None:
            raise InsufficientHistoryError(
                "No complete clock-hour is available in PostgreSQL."
            )

        end = pd.Timestamp(latest).floor("h")
        start = end - timedelta(hours=hours - 1)
        history_start = start - timedelta(hours=max(FORECAST_ROLLING_WINDOWS))
        rows = self.energy_repository.hourly_totals(
            start=history_start.to_pydatetime(),
            end=end.to_pydatetime(),
        )
        complete = [
            (stamp, value)
            for stamp, value, count in rows
            if count == 60
        ]
        if not complete:
            raise InsufficientHistoryError(
                "No complete hourly history is available for a backtest."
            )

        series = pd.Series(
            [value for _, value in complete],
            index=pd.DatetimeIndex([stamp for stamp, _ in complete]),
            dtype="float64",
        ).sort_index()
        full_index = pd.date_range(series.index.min(), series.index.max(), freq="h")
        series = series.reindex(full_index)

        frame = prediction_frame(
            series,
            artifact.feature_names,
            start=start,
            end=end,
        )
        if frame.empty:
            raise InsufficientHistoryError(
                "Not enough complete hourly history exists to evaluate the saved model."
            )

        predictions = artifact.predict(frame[artifact.feature_names])
        if not np.isfinite(predictions).all():
            raise PredictionError("The forecasting model returned non-finite values.")

        actual = frame["actual_kwh"].to_numpy(dtype=float)
        metrics = advanced_analytics.forecast_metrics(actual, predictions)
        timestamps = [pd.Timestamp(value) for value in frame["target_timestamp"]]
        points = series_points(timestamps, actual, predictions)
        actual_total = float(actual.sum())
        predicted_total = float(predictions.sum())
        evaluated_hours = int(len(frame))

        metadata = artifact.metadata
        saved_metrics = {
            key: value
            for key, value in (metadata.get("test_metrics") or {}).items()
            if isinstance(value, (int, float, str))
        }
        model = {
            "name": artifact.name,
            "version": artifact.version,
            "model_type": artifact.model_type,
            "feature_count": len(artifact.feature_names),
            "saved_test_metrics": saved_metrics,
        }

        return {
            "model": model,
            "method": "one_step_ahead_backtest",
            "evaluation": {
                "window_start": timestamps[0].to_pydatetime(),
                "window_end": timestamps[-1].to_pydatetime(),
                "requested_hours": hours,
                "evaluated_hours": evaluated_hours,
                "skipped_hours": max(0, hours - evaluated_hours),
                "history_hours_used": int(series.notna().sum()),
            },
            "metrics": metrics,
            "actual_total_kwh": actual_total,
            "predicted_total_kwh": predicted_total,
            "difference_percent": advanced_analytics.percentage_change(
                predicted_total, actual_total
            ),
            "series": points,
            "persisted_forecast": self._persisted_forecast_payload(),
            "notes": [
                "Metrics come from a live one-step-ahead backtest of the saved Random "
                "Forest over complete hours in PostgreSQL.",
                "Each prediction uses only actual hours that precede its target; no "
                "future value leaks into the features.",
                "The model is reused unchanged; no new forecasting algorithm is introduced.",
                "MAPE and the within-10% share exclude zero actual values, where a "
                "percentage error is undefined.",
            ],
        }

    def _persisted_forecast_payload(self) -> dict:
        records, total = self.forecast_repository.list_history(
            model_name=None,
            forecast_horizon=None,
            start=None,
            end=None,
            limit=20_000,
            offset=0,
        )
        horizons = sorted({record.forecast_horizon for record in records})
        latest_generated = records[0].created_at if records else None
        empty_metrics = advanced_analytics.forecast_metrics([], [])

        if not records:
            return {
                "available": False,
                "total_records": total,
                "evaluated_records": 0,
                "horizons": [],
                "latest_generated_at": None,
                "metrics": empty_metrics,
                "reason": "No forecast has been persisted yet.",
            }

        # Newest runs come first. Keep one prediction per target/model/version
        # so repeated runs cannot overweight the same clock-hour.
        deduped: dict[tuple, object] = {}
        for record in records:
            key = (
                record.forecast_timestamp,
                record.model_name,
                record.model_version,
            )
            deduped.setdefault(key, record)

        timestamps = [record.forecast_timestamp for record in deduped.values()]
        actual_by_hour: dict[datetime, float] = {}
        if timestamps:
            rows = self.energy_repository.hourly_totals(
                start=min(timestamps),
                end=max(timestamps),
            )
            actual_by_hour = {
                stamp: value for stamp, value, count in rows if count == 60
            }

        pairs = [
            (
                record.forecast_timestamp,
                actual_by_hour[record.forecast_timestamp],
                record.predicted_energy_kwh,
            )
            for record in deduped.values()
            if record.forecast_timestamp in actual_by_hour
        ]
        pairs.sort(key=lambda item: item[0])
        actual = [float(item[1]) for item in pairs]
        predicted = [float(item[2]) for item in pairs]
        metrics = advanced_analytics.forecast_metrics(actual, predicted)
        return {
            "available": bool(pairs),
            "total_records": total,
            "evaluated_records": len(pairs),
            "horizons": horizons,
            "latest_generated_at": latest_generated,
            "metrics": metrics,
            "reason": (
                None
                if pairs
                else "No persisted forecast timestamp overlaps a complete actual clock-hour."
            ),
        }

    def _safe_backtest_payload(self, hours: int) -> dict | None:
        try:
            return self._backtest_payload(hours)
        except (ModelUnavailableError, InsufficientHistoryError, PredictionError):
            return None

    def comparison(self) -> ComparisonResponse:
        summary = self._summary()
        payload = advanced_analytics.build_comparison(
            daily_rows=self.energy_repository.daily_totals(),
            actual_vs_predicted=self._safe_backtest_payload(72),
            dataset_start=summary["start_timestamp"],
            dataset_end=summary["end_timestamp"],
        )
        return ComparisonResponse(
            generated_at=datetime.now(UTC),
            **payload,
        )

    def _anomaly_payload(self) -> dict:
        records = self.anomaly_repository.list_all()
        rows = [
            {
                "observation_timestamp": record.observation_timestamp,
                "energy_consumption_kwh": float(record.energy_consumption_kwh),
                "anomaly_score": float(record.anomaly_score),
                "is_anomaly": bool(record.is_anomaly),
                "severity": record.severity,
                "detected_at": record.detected_at,
            }
            for record in records
        ]
        summary = self._summary()
        model_info = None
        try:
            artifact = self.registry.require_anomaly()
            model_info = {
                "name": artifact.name,
                "version": artifact.version,
                "model_type": artifact.model_type,
            }
        except ModelUnavailableError:
            model_info = None

        return advanced_analytics.build_anomaly_insights(
            records=rows,
            baseline_average_kwh=summary["average_consumption_kwh"],
            dataset_end=summary["end_timestamp"],
            detection_method=records[0].detection_method if records else None,
            model_info=model_info,
        )

    def anomaly_insights(self) -> AnomalyInsightsResponse:
        return AnomalyInsightsResponse(
            generated_at=datetime.now(UTC),
            **self._anomaly_payload(),
        )

    def insights(self) -> InsightsResponse:
        patterns_payload = self._pattern_payload()
        summary = self._summary()
        forecast_payload = self._safe_backtest_payload(72)
        comparison_payload = advanced_analytics.build_comparison(
            daily_rows=self.energy_repository.daily_totals(),
            actual_vs_predicted=forecast_payload,
            dataset_start=summary["start_timestamp"],
            dataset_end=summary["end_timestamp"],
        )
        anomaly_payload = self._anomaly_payload()
        items = advanced_analytics.build_insights(
            patterns=patterns_payload,
            comparison=comparison_payload,
            anomaly=anomaly_payload,
            forecast=forecast_payload,
        )
        return InsightsResponse(
            generated_at=datetime.now(UTC),
            window=AnalyticsWindow(**patterns_payload["window"]),
            insights=items,
            notes=[
                "Insights are deterministic rules over the same PostgreSQL-derived "
                "analytics; no language model is used.",
                "Each insight lists the exact numbers and period behind it.",
                "A missing percentage means the comparison was mathematically "
                "undefined or the period was incomplete.",
                "Daily rules use every complete day; peak and low-hour rules use "
                "complete clock-hours from the most recent 30 days.",
            ],
        )

    def recommendations(self) -> RecommendationsResponse:
        patterns_payload = self._pattern_payload()
        summary = self._summary()
        forecast_payload = self._safe_backtest_payload(72)
        comparison_payload = advanced_analytics.build_comparison(
            daily_rows=self.energy_repository.daily_totals(),
            actual_vs_predicted=forecast_payload,
            dataset_start=summary["start_timestamp"],
            dataset_end=summary["end_timestamp"],
        )
        anomaly_payload = self._anomaly_payload()
        items = advanced_analytics.build_recommendations(
            patterns=patterns_payload,
            comparison=comparison_payload,
            anomaly=anomaly_payload,
            forecast=forecast_payload,
        )
        return RecommendationsResponse(
            generated_at=datetime.now(UTC),
            recommendations=items,
            notes=[
                "Recommendations are deterministic rules over the same computed analytics.",
                "Priority reflects the size of the observed deviation, not a financial impact.",
                "No monetary savings or percentage reductions are estimated.",
            ],
        )

    def forecast_performance(self, *, hours: int) -> ForecastPerformanceResponse:
        return ForecastPerformanceResponse(
            generated_at=datetime.now(UTC),
            **self._backtest_payload(hours),
        )
