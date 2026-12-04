"""Application-level analytics endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.analytics import (
    AdvancedPatternsResponse,
    AnalyticsOverviewResponse,
    AnomalyInsightsResponse,
    ComparisonResponse,
    ConsumptionPatternsResponse,
    ForecastPerformanceResponse,
    InsightsResponse,
    RecommendationsResponse,
)
from app.services.analytics_service import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["analytics"])

DbSession = Annotated[Session, Depends(get_db)]


@router.get(
    "/overview",
    response_model=AnalyticsOverviewResponse,
    summary="Application overview",
    description=(
        "Combine stored energy totals, recent hourly/daily trends, forecast "
        "history and anomaly-history counts. Every value comes from PostgreSQL."
    ),
)
def analytics_overview(db: DbSession) -> AnalyticsOverviewResponse:
    return AnalyticsService(db).overview()


@router.get(
    "/consumption-patterns",
    response_model=ConsumptionPatternsResponse,
    summary="Hour-of-day, weekday and monthly consumption patterns",
    description=(
        "Aggregate real minute observations into descriptive average consumption "
        "profiles. Units are kWh per stored minute observation."
    ),
)
def consumption_patterns(db: DbSession) -> ConsumptionPatternsResponse:
    return AnalyticsService(db).consumption_patterns()


@router.get(
    "/patterns",
    response_model=AdvancedPatternsResponse,
    summary="Advanced consumption patterns and statistics",
    description=(
        "Complete-day statistics, weekly and monthly totals, peak/low periods, "
        "weekday consistency, trends and unusual day-over-day increases. All "
        "values are calculated with Pandas/NumPy from stored PostgreSQL rows."
    ),
)
def advanced_patterns(db: DbSession) -> AdvancedPatternsResponse:
    return AnalyticsService(db).advanced_patterns()


@router.get(
    "/comparison",
    response_model=ComparisonResponse,
    summary="Day, week, month and historical comparisons",
    description=(
        "Compare the latest complete day, week and month with the previous "
        "equivalent period, the latest day with its historical average, and "
        "actual consumption with a live one-step-ahead model backtest. "
        "Percentages are omitted when the denominator is zero or incomplete."
    ),
)
def comparison(db: DbSession) -> ComparisonResponse:
    return AnalyticsService(db).comparison()


@router.get(
    "/insights",
    response_model=InsightsResponse,
    summary="Evidence-backed energy insights",
    description=(
        "Deterministic rules over the advanced patterns, comparisons, anomaly "
        "history and forecast backtest. Each insight carries its evidence and "
        "period; no language model or invented number is involved."
    ),
)
def insights(db: DbSession) -> InsightsResponse:
    return AnalyticsService(db).insights()


@router.get(
    "/recommendations",
    response_model=RecommendationsResponse,
    summary="Energy-saving recommendations",
    description=(
        "Rule-based recommendations derived from the same computed analytics. "
        "Each item includes a title, description, reason, supporting data and "
        "priority. No monetary savings or percentage reductions are invented."
    ),
)
def recommendations(db: DbSession) -> RecommendationsResponse:
    return AnalyticsService(db).recommendations()


@router.get(
    "/forecast-performance",
    response_model=ForecastPerformanceResponse,
    summary="Forecast performance and prediction-error analysis",
    description=(
        "Run a live one-step-ahead backtest of the saved Phase 4 forecaster "
        "against complete actual hours in PostgreSQL. Also reports persisted "
        "forecast records that overlap complete actual hours. No new model is "
        "trained or introduced."
    ),
)
def forecast_performance(
    db: DbSession,
    hours: Annotated[
        int,
        Query(
            ge=24,
            le=336,
            description="Number of most recent complete hours to evaluate.",
        ),
    ] = 168,
) -> ForecastPerformanceResponse:
    return AnalyticsService(db).forecast_performance(hours=hours)


@router.get(
    "/anomaly-summary",
    response_model=AnomalyInsightsResponse,
    summary="Advanced anomaly frequency and deviation insights",
    description=(
        "Summarise the existing Isolation Forest detection history: unique "
        "observation frequency, date/hour/weekday distribution, consumption "
        "deviation and a recent-versus-previous window comparison. Repeated "
        "detections of the same observation are collapsed."
    ),
)
def anomaly_summary(db: DbSession) -> AnomalyInsightsResponse:
    return AnalyticsService(db).anomaly_insights()
