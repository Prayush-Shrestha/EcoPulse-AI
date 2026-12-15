"""Exact Phase 5 API paths.

These routes are thin aliases over the existing versioned services. The
``/api/v1`` API remains the canonical, versioned interface; the paths below
match the Phase 5 project brief and are fully documented in Swagger UI.
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.v1.endpoints.health import collect_health
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.ml.model_loader import ModelRegistry, get_model_registry
from app.schemas.analytics import (
    AdvancedPatternsResponse,
    AnalyticsHistoryResponse,
    AnalyticsOverviewResponse,
    AnalyticsRecordResponse,
    AnalyticsRecordUpdate,
    AnalyticsSnapshotRequest,
    AnomalyInsightsResponse,
    ComparisonResponse,
    ForecastPerformanceResponse,
    InsightsResponse,
    RecommendationsResponse,
)
from app.schemas.anomaly import (
    AnomalyDetectionResponse,
    AnomalyDetectRequest,
    AnomalyHistoryResponse,
)
from app.schemas.common import ErrorResponse, LocalDatetime
from app.schemas.energy import EnergyListResponse
from app.schemas.forecast import (
    ForecastHistoryResponse,
    ForecastRequest,
    ForecastResponse,
)
from app.schemas.health import HealthResponse
from app.services.analytics_service import AnalyticsService
from app.services.anomaly_service import AnomalyService
from app.services.energy_service import EnergyService
from app.services.forecasting_service import ForecastingService

router = APIRouter(tags=["phase-5"])

DbSession = Annotated[Session, Depends(get_db)]
Registry = Annotated[ModelRegistry, Depends(get_model_registry)]
AppSettings = Annotated[Settings, Depends(get_settings)]
StartQuery = Annotated[
    LocalDatetime | None,
    Query(description="Inclusive naive local timestamp or ISO date."),
]
EndQuery = Annotated[
    LocalDatetime | None,
    Query(description="Inclusive naive local timestamp or ISO date."),
]


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check",
    description=(
        "Report API, PostgreSQL and saved Phase 4 model status. The request "
        "always returns a JSON body, even when a dependency is unavailable."
    ),
)
def phase5_health(
    db: DbSession,
    settings: AppSettings,
    registry: Registry,
) -> HealthResponse:
    return collect_health(db, settings, registry)


@router.post(
    "/api/forecast",
    response_model=ForecastResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate an electricity consumption forecast",
    description=(
        "Generate a recursive hourly forecast with the saved Phase 4 Random "
        "Forest. Only observed history and earlier predictions are used. Every "
        "forecast point is saved to forecast_records."
    ),
    responses={
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse, "description": "Model or database unavailable"},
    },
)
def phase5_forecast(
    payload: ForecastRequest,
    db: DbSession,
    registry: Registry,
) -> ForecastResponse:
    return ForecastingService(db, registry).predict(payload)


@router.get(
    "/api/forecast/history",
    response_model=ForecastHistoryResponse,
    summary="List stored forecasts",
    description=(
        "Return persisted forecast points with optional model, horizon and time "
        "filters plus pagination."
    ),
    responses={422: {"model": ErrorResponse}},
)
def phase5_forecast_history(
    db: DbSession,
    model_name: str | None = None,
    forecast_horizon: int | None = None,
    start: StartQuery = None,
    end: EndQuery = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ForecastHistoryResponse:
    return ForecastingService(db).history(
        model_name=model_name,
        forecast_horizon=forecast_horizon,
        start=start,
        end=end,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/api/anomaly/detect",
    response_model=AnomalyDetectionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Detect an energy consumption anomaly",
    description=(
        "Score one minute with the saved Isolation Forest. Current readings are "
        "read from PostgreSQL when measurements are omitted. The result is "
        "persisted in anomaly_records and is a deviation candidate, not a "
        "confirmed electricity fault."
    ),
    responses={
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse, "description": "Model or database unavailable"},
    },
)
def phase5_anomaly_detect(
    payload: AnomalyDetectRequest,
    db: DbSession,
    registry: Registry,
) -> AnomalyDetectionResponse:
    return AnomalyService(db, registry).detect(payload)


@router.get(
    "/api/anomaly/history",
    response_model=AnomalyHistoryResponse,
    summary="List stored anomaly detections",
    description=(
        "Return persisted anomaly detections with optional method, result and "
        "time filters plus pagination."
    ),
    responses={422: {"model": ErrorResponse}},
)
def phase5_anomaly_history(
    db: DbSession,
    detection_method: str | None = None,
    is_anomaly: bool | None = None,
    start: StartQuery = None,
    end: EndQuery = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AnomalyHistoryResponse:
    return AnomalyService(db).history(
        detection_method=detection_method,
        is_anomaly=is_anomaly,
        start=start,
        end=end,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/api/analytics",
    response_model=AnalyticsOverviewResponse,
    summary="Live consumption analytics",
    description=(
        "Combine stored energy totals, recent hourly and daily trends, forecast "
        "history and anomaly-history counts. The live view is computed from "
        "PostgreSQL; by default a summary snapshot is also saved to "
        "analytics_records. Set save=false for a read-only request."
    ),
    responses={422: {"model": ErrorResponse}},
)
def phase5_analytics(
    response: Response,
    db: DbSession,
    save: Annotated[
        bool,
        Query(description="Save a summary snapshot to analytics_records."),
    ] = True,
    label: Annotated[
        str | None,
        Query(max_length=120, description="Optional label for the saved snapshot."),
    ] = None,
) -> AnalyticsOverviewResponse:
    service = AnalyticsService(db)
    if not save:
        return service.overview()

    overview, record = service.persist_snapshot(label=label)
    response.headers["X-Analytics-Record-ID"] = str(record.id)
    return overview


@router.post(
    "/api/analytics/history",
    response_model=AnalyticsRecordResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save an analytics snapshot",
    description=(
        "Compute the current analytics view and persist it as a labelled "
        "analytics record. An empty request body is accepted."
    ),
)
def phase5_analytics_create(
    db: DbSession,
    payload: AnalyticsSnapshotRequest | None = None,
) -> AnalyticsRecordResponse:
    _, record = AnalyticsService(db).persist_snapshot(
        label=payload.label if payload else None
    )
    return AnalyticsRecordResponse.model_validate(record)


@router.get(
    "/api/analytics/history",
    response_model=AnalyticsHistoryResponse,
    summary="List saved analytics snapshots",
    description="Return persisted analytics summaries, newest first.",
)
def phase5_analytics_history(
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AnalyticsHistoryResponse:
    return AnalyticsService(db).history(limit=limit, offset=offset)


@router.get(
    "/api/analytics/history/{record_id}",
    response_model=AnalyticsRecordResponse,
    summary="Read one analytics snapshot",
    responses={404: {"model": ErrorResponse}},
)
def phase5_analytics_record(
    record_id: int,
    db: DbSession,
) -> AnalyticsRecordResponse:
    return AnalyticsService(db).get_record(record_id)


@router.patch(
    "/api/analytics/history/{record_id}",
    response_model=AnalyticsRecordResponse,
    summary="Update an analytics snapshot label",
    responses={404: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)
def phase5_analytics_update(
    record_id: int,
    payload: AnalyticsRecordUpdate,
    db: DbSession,
) -> AnalyticsRecordResponse:
    return AnalyticsService(db).update_record(record_id, label=payload.label)


@router.delete(
    "/api/analytics/history/{record_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an analytics snapshot",
    responses={404: {"model": ErrorResponse}},
)
def phase5_analytics_delete(record_id: int, db: DbSession) -> Response:
    AnalyticsService(db).delete_record(record_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/api/analytics/patterns",
    response_model=AdvancedPatternsResponse,
    summary="Advanced consumption patterns and statistics",
    description=(
        "Complete-day statistics, weekly/monthly totals, peak and low periods, "
        "weekday consistency, trends and unusual increases from PostgreSQL."
    ),
)
def phase7_analytics_patterns(db: DbSession) -> AdvancedPatternsResponse:
    return AnalyticsService(db).advanced_patterns()


@router.get(
    "/api/analytics/comparison",
    response_model=ComparisonResponse,
    summary="Day, week, month and historical comparisons",
    description=(
        "Compare complete periods, the latest day with its historical average, "
        "and actual consumption with a live one-step-ahead model backtest."
    ),
)
def phase7_analytics_comparison(db: DbSession) -> ComparisonResponse:
    return AnalyticsService(db).comparison()


@router.get(
    "/api/analytics/insights",
    response_model=InsightsResponse,
    summary="Evidence-backed energy insights",
    description=(
        "Deterministic insight rules over advanced patterns, comparisons, "
        "anomaly history and forecast performance."
    ),
)
def phase7_analytics_insights(db: DbSession) -> InsightsResponse:
    return AnalyticsService(db).insights()


@router.get(
    "/api/analytics/recommendations",
    response_model=RecommendationsResponse,
    summary="Energy-saving recommendations",
    description=(
        "Rule-based recommendations with reasons, supporting data and priority. "
        "No monetary savings are estimated."
    ),
)
def phase7_analytics_recommendations(db: DbSession) -> RecommendationsResponse:
    return AnalyticsService(db).recommendations()


@router.get(
    "/api/analytics/forecast-performance",
    response_model=ForecastPerformanceResponse,
    summary="Forecast performance and prediction-error analysis",
    description=(
        "Live one-step-ahead backtest of the saved forecaster against complete "
        "actual hours, plus persisted-forecast coverage."
    ),
)
def phase7_analytics_forecast_performance(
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
    "/api/analytics/anomaly-summary",
    response_model=AnomalyInsightsResponse,
    summary="Advanced anomaly frequency and deviation insights",
    description=(
        "Frequency, date/hour distribution, consumption deviation and recent "
        "historical comparison from the stored Isolation Forest history."
    ),
)
def phase7_analytics_anomaly_summary(db: DbSession) -> AnomalyInsightsResponse:
    return AnalyticsService(db).anomaly_insights()


@router.get(
    "/api/consumption/history",
    response_model=EnergyListResponse,
    summary="List historical electricity consumption",
    description=(
        "Return stored minute-level consumption readings with optional time "
        "filtering, ordering and pagination. Timestamps are naive local civil "
        "time, exactly as stored in the Phase 3 dataset."
    ),
    responses={422: {"model": ErrorResponse}},
)
def phase5_consumption_history(
    db: DbSession,
    start: StartQuery = None,
    end: EndQuery = None,
    limit: Annotated[int, Query(ge=1, le=5000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    order: Literal["asc", "desc"] = "desc",
) -> EnergyListResponse:
    return EnergyService(db).list_readings(
        start=start,
        end=end,
        limit=limit,
        offset=offset,
        descending=order == "desc",
    )
