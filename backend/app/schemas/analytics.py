"""Analytics response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Pagination
from app.schemas.energy import EnergyAggregatePoint


class EnergyOverview(BaseModel):
    start_timestamp: datetime | None
    end_timestamp: datetime | None
    total_observations: int = Field(ge=0)
    total_consumption_kwh: float = Field(ge=0)
    average_consumption_kwh: float = Field(ge=0)
    peak_consumption_kwh: float = Field(ge=0)


class ForecastOverview(BaseModel):
    total_predictions: int = Field(ge=0)
    models: list[str]
    latest_forecast_timestamp: datetime | None
    latest_generated_at: datetime | None


class AnomalyOverview(BaseModel):
    total_observations: int = Field(ge=0)
    total_anomalies: int = Field(ge=0)
    anomaly_percentage: float = Field(ge=0, le=100)
    latest_detected_at: datetime | None


class AnalyticsOverviewResponse(BaseModel):
    energy: EnergyOverview
    forecast: ForecastOverview
    anomaly: AnomalyOverview
    hourly_trend: list[EnergyAggregatePoint]
    daily_trend: list[EnergyAggregatePoint]


class HourlyPatternPoint(BaseModel):
    hour: int = Field(ge=0, le=23)
    average_consumption_kwh: float = Field(ge=0)
    observation_count: int = Field(ge=0)


class WeekdayPatternPoint(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    day_name: str
    average_consumption_kwh: float = Field(ge=0)
    observation_count: int = Field(ge=0)


class MonthlyPatternPoint(BaseModel):
    month: int = Field(ge=1, le=12)
    month_name: str
    average_consumption_kwh: float = Field(ge=0)
    observation_count: int = Field(ge=0)


class ConsumptionPatternsResponse(BaseModel):
    hourly: list[HourlyPatternPoint]
    weekday: list[WeekdayPatternPoint]
    monthly: list[MonthlyPatternPoint]


class AnalyticsSnapshotRequest(BaseModel):
    """Optional label for a saved analytics snapshot."""

    label: str | None = Field(
        default=None,
        max_length=120,
        description="Short human-readable label, for example 'Weekly review'.",
    )

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"label": "Weekly review"}]}
    )


class AnalyticsRecordUpdate(BaseModel):
    """Editable fields on a saved analytics snapshot."""

    label: str | None = Field(
        default=None,
        max_length=120,
        description="Replacement label; null clears the label.",
    )

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"label": "Reviewed by operations"}]}
    )


class AnalyticsRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    start_timestamp: datetime | None
    end_timestamp: datetime | None
    total_observations: int = Field(ge=0)
    total_consumption_kwh: float = Field(ge=0)
    average_consumption_kwh: float = Field(ge=0)
    peak_consumption_kwh: float = Field(ge=0)
    forecast_count: int = Field(ge=0)
    anomaly_count: int = Field(ge=0)
    anomaly_percentage: float = Field(ge=0, le=100)
    label: str | None


class AnalyticsHistoryResponse(Pagination):
    items: list[AnalyticsRecordResponse]


# ---------------------------------------------------------------------------
# Phase 7 advanced analytics
# ---------------------------------------------------------------------------

ChangeDirection = Literal["increase", "decrease", "unchanged", "unavailable"]
TrendDirection = Literal["increase", "decrease", "stable", "unavailable"]
InsightSeverity = Literal["info", "positive", "warning", "critical"]
InsightCategory = Literal[
    "comparison",
    "trend",
    "peak",
    "low",
    "pattern",
    "anomaly",
    "forecast",
]
RecommendationPriority = Literal["high", "medium", "low"]
RecommendationCategory = Literal[
    "peak",
    "high_usage",
    "anomaly",
    "forecast",
    "pattern",
    "monitoring",
]


class AnalyticsWindow(BaseModel):
    start_timestamp: datetime | None
    end_timestamp: datetime | None
    complete_days: int = Field(ge=0)
    evaluated_hours: int = Field(ge=0)


class DailyConsumptionPoint(BaseModel):
    date: datetime
    consumption_kwh: float = Field(ge=0)
    deviation_from_mean_percent: float | None
    z_score: float | None


class WeeklyConsumptionPoint(BaseModel):
    week_start: datetime
    week_end: datetime
    consumption_kwh: float = Field(ge=0)
    average_daily_kwh: float = Field(ge=0)
    days_count: int = Field(ge=0, le=7)


class MonthlyConsumptionPoint(BaseModel):
    month_start: datetime
    consumption_kwh: float = Field(ge=0)
    average_daily_kwh: float = Field(ge=0)
    days_count: int = Field(ge=0, le=31)


class HourProfilePoint(BaseModel):
    hour: int = Field(ge=0, le=23)
    average_consumption_kwh: float = Field(ge=0)
    share_percent: float = Field(ge=0, le=100)
    sample_count: int = Field(ge=0)


class WeekdayProfilePoint(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    day_name: str
    average_daily_kwh: float = Field(ge=0)
    sample_count: int = Field(ge=0)
    difference_from_overall_percent: float | None


class CalendarMonthProfilePoint(BaseModel):
    month: int = Field(ge=1, le=12)
    month_name: str
    average_daily_kwh: float = Field(ge=0)
    sample_days: int = Field(ge=0)
    difference_from_overall_percent: float | None


class DailyPeriodPoint(BaseModel):
    period_start: datetime
    consumption_kwh: float = Field(ge=0)
    deviation_from_mean_percent: float | None
    z_score: float | None


class UnusualIncreasePoint(BaseModel):
    date: datetime
    previous_date: datetime
    consumption_kwh: float = Field(ge=0)
    previous_consumption_kwh: float = Field(ge=0)
    change_kwh: float
    change_percent: float | None
    z_score: float


class WeekdayConsistencyPoint(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    day_name: str
    average_daily_kwh: float = Field(ge=0)
    occurrences: int = Field(ge=0)
    above_average_share_percent: float = Field(ge=0, le=100)
    difference_from_overall_percent: float | None


class TrendSummary(BaseModel):
    slope_kwh_per_day: float | None
    change_percent: float | None
    direction: TrendDirection
    sample_days: int = Field(ge=0)


class PatternSummary(BaseModel):
    average_daily_kwh: float = Field(ge=0)
    median_daily_kwh: float = Field(ge=0)
    std_daily_kwh: float = Field(ge=0)
    coefficient_of_variation_percent: float | None
    minimum_daily: DailyPeriodPoint | None
    maximum_daily: DailyPeriodPoint | None
    average_hourly_kwh: float | None
    peak_hour: HourProfilePoint | None
    low_hour: HourProfilePoint | None
    weekday_average_kwh: float | None
    weekend_average_kwh: float | None
    weekend_vs_weekday_percent: float | None
    trend_last_30_days: TrendSummary
    trend_all_days: TrendSummary


class SeasonalSummary(BaseModel):
    highest_month: CalendarMonthProfilePoint | None
    lowest_month: CalendarMonthProfilePoint | None
    spread_percent: float | None


class AdvancedPatternsResponse(BaseModel):
    generated_at: datetime
    window: AnalyticsWindow
    summary: PatternSummary
    daily: list[DailyConsumptionPoint]
    weekly: list[WeeklyConsumptionPoint]
    monthly: list[MonthlyConsumptionPoint]
    hourly_profile: list[HourProfilePoint]
    weekday_profile: list[WeekdayProfilePoint]
    calendar_month_profile: list[CalendarMonthProfilePoint]
    peak_periods: list[DailyPeriodPoint]
    low_periods: list[DailyPeriodPoint]
    unusual_increases: list[UnusualIncreasePoint]
    weekday_consistency: list[WeekdayConsistencyPoint]
    seasonal: SeasonalSummary
    notes: list[str]


class PeriodComparison(BaseModel):
    available: bool
    current_period_start: datetime | None
    current_period_end: datetime | None
    previous_period_start: datetime | None
    previous_period_end: datetime | None
    current_kwh: float | None
    previous_kwh: float | None
    change_kwh: float | None
    change_percent: float | None
    direction: ChangeDirection
    reason: str | None = None


class HistoricalAverageComparison(BaseModel):
    available: bool
    current_period_start: datetime | None
    current_period_end: datetime | None
    current_kwh: float | None
    historical_average_kwh: float | None
    historical_median_kwh: float | None
    difference_kwh: float | None
    change_percent: float | None
    direction: ChangeDirection
    sample_days: int = Field(ge=0)
    reason: str | None = None


class ActualVsPredictedComparison(BaseModel):
    available: bool
    actual_kwh: float | None
    predicted_kwh: float | None
    difference_kwh: float | None
    change_percent: float | None
    direction: ChangeDirection
    sample_hours: int = Field(ge=0)
    window_start: datetime | None
    window_end: datetime | None
    model_name: str | None
    model_version: str | None
    reason: str | None = None


class ComparisonResponse(BaseModel):
    generated_at: datetime
    day: PeriodComparison
    week: PeriodComparison
    month: PeriodComparison
    historical_average: HistoricalAverageComparison
    actual_vs_predicted: ActualVsPredictedComparison
    notes: list[str]


class InsightEvidence(BaseModel):
    label: str
    value: str


class InsightItem(BaseModel):
    id: str
    category: InsightCategory
    severity: InsightSeverity
    title: str
    description: str
    evidence: list[InsightEvidence]
    period: str
    metric_value: float | None


class InsightsResponse(BaseModel):
    generated_at: datetime
    window: AnalyticsWindow
    insights: list[InsightItem]
    notes: list[str]


class RecommendationItem(BaseModel):
    id: str
    category: RecommendationCategory
    priority: RecommendationPriority
    title: str
    description: str
    reason: str
    evidence: list[InsightEvidence]
    supporting_data: dict[str, float | int | str | None]


class RecommendationsResponse(BaseModel):
    generated_at: datetime
    recommendations: list[RecommendationItem]
    notes: list[str]


class AnomalyDayFrequencyPoint(BaseModel):
    date: datetime
    anomalies: int = Field(ge=0)
    scored: int = Field(ge=0)
    rate_percent: float = Field(ge=0, le=100)


class AnomalyHourFrequencyPoint(BaseModel):
    hour: int = Field(ge=0, le=23)
    anomalies: int = Field(ge=0)
    scored: int = Field(ge=0)
    rate_percent: float = Field(ge=0, le=100)


class AnomalyWeekdayFrequencyPoint(BaseModel):
    day_of_week: int = Field(ge=0, le=6)
    day_name: str
    anomalies: int = Field(ge=0)
    scored: int = Field(ge=0)
    rate_percent: float = Field(ge=0, le=100)


class AnomalyMonthFrequencyPoint(BaseModel):
    month: datetime
    anomalies: int = Field(ge=0)
    scored: int = Field(ge=0)
    rate_percent: float = Field(ge=0, le=100)


class AnomalyDetailPoint(BaseModel):
    observation_timestamp: datetime
    energy_consumption_kwh: float = Field(ge=0)
    anomaly_score: float
    severity: str
    deviation_from_baseline_percent: float | None


class AnomalyDeviationSummary(BaseModel):
    baseline_average_kwh: float | None
    mean_anomaly_kwh: float | None
    mean_normal_kwh: float | None
    deviation_from_baseline_kwh: float | None
    deviation_from_baseline_percent: float | None
    scored_difference_percent: float | None
    sample_anomalies: int = Field(ge=0)
    sample_normal: int = Field(ge=0)


class AnomalyHistoricalComparison(BaseModel):
    recent_days: int = Field(ge=1)
    current_window_start: datetime | None
    current_window_end: datetime | None
    previous_window_start: datetime | None
    previous_window_end: datetime | None
    current_anomalies: int = Field(ge=0)
    previous_anomalies: int = Field(ge=0)
    change_percent: float | None
    direction: ChangeDirection


class AnomalyInsightsResponse(BaseModel):
    generated_at: datetime
    detection_method: str | None
    model_name: str | None
    model_version: str | None
    model_type: str | None
    records_total: int = Field(ge=0)
    unique_observations: int = Field(ge=0)
    duplicate_records: int = Field(ge=0)
    total_anomalies: int = Field(ge=0)
    anomaly_rate_percent: float = Field(ge=0, le=100)
    window_start: datetime | None
    window_end: datetime | None
    severity_counts: dict[str, int]
    latest_anomaly: AnomalyDetailPoint | None
    frequency_by_day: list[AnomalyDayFrequencyPoint]
    frequency_by_hour: list[AnomalyHourFrequencyPoint]
    frequency_by_weekday: list[AnomalyWeekdayFrequencyPoint]
    frequency_by_month: list[AnomalyMonthFrequencyPoint]
    deviation: AnomalyDeviationSummary
    historical_comparison: AnomalyHistoricalComparison
    anomalies: list[AnomalyDetailPoint]
    label_status: str
    notes: list[str]


class ForecastMetricSet(BaseModel):
    n: int = Field(ge=0)
    mae_kwh: float | None
    rmse_kwh: float | None
    mape_percent: float | None
    r2: float | None
    bias_kwh: float | None
    max_absolute_error_kwh: float | None
    within_10_percent_percent: float | None


class ForecastEvaluationWindow(BaseModel):
    window_start: datetime | None
    window_end: datetime | None
    requested_hours: int = Field(ge=0)
    evaluated_hours: int = Field(ge=0)
    skipped_hours: int = Field(ge=0)
    history_hours_used: int = Field(ge=0)


class ForecastSeriesPoint(BaseModel):
    timestamp: datetime
    actual_kwh: float = Field(ge=0)
    predicted_kwh: float
    error_kwh: float
    absolute_error_kwh: float = Field(ge=0)
    percentage_error: float | None


class ForecastModelInfo(BaseModel):
    name: str
    version: str
    model_type: str
    feature_count: int = Field(ge=0)
    saved_test_metrics: dict[str, float | int | str]


class PersistedForecastEvaluation(BaseModel):
    available: bool
    total_records: int = Field(ge=0)
    evaluated_records: int = Field(ge=0)
    horizons: list[int]
    latest_generated_at: datetime | None
    metrics: ForecastMetricSet
    reason: str | None = None


class ForecastPerformanceResponse(BaseModel):
    generated_at: datetime
    model: ForecastModelInfo
    method: str
    evaluation: ForecastEvaluationWindow
    metrics: ForecastMetricSet
    actual_total_kwh: float = Field(ge=0)
    predicted_total_kwh: float = Field(ge=0)
    difference_percent: float | None
    series: list[ForecastSeriesPoint]
    persisted_forecast: PersistedForecastEvaluation
    notes: list[str]
