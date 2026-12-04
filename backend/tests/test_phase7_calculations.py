"""Phase 7 pure analytics, comparison and forecast-evaluation calculations."""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from app.ml.inference import build_forecast_features
from app.services import advanced_analytics as analytics
from app.services.forecast_evaluation import prediction_frame

FEATURES = [
    "hour",
    "day_of_week",
    "day_of_month",
    "day_of_year",
    "week_of_year",
    "month",
    "is_weekend",
    "hour_sin",
    "hour_cos",
    "dow_sin",
    "dow_cos",
    "month_sin",
    "month_cos",
    "lag_1",
    "lag_2",
    "lag_3",
    "lag_24",
    "lag_48",
    "lag_168",
    "rolling_mean_3",
    "rolling_mean_6",
    "rolling_mean_24",
    "rolling_mean_168",
    "rolling_std_24",
]


def _daily_rows(
    start: datetime,
    values: list[float],
    *,
    observations: int = 1440,
) -> list[tuple[datetime, float, int]]:
    return [
        (start + timedelta(days=offset), float(value), observations)
        for offset, value in enumerate(values)
    ]


def _hourly_rows(
    start: datetime,
    values: list[float],
) -> list[tuple[datetime, float, int]]:
    return [
        (start + timedelta(hours=offset), float(value), 60)
        for offset, value in enumerate(values)
    ]


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def test_percentage_change_is_undefined_for_zero_denominator() -> None:
    assert analytics.percentage_change(15.0, 10.0) == pytest.approx(50.0)
    assert analytics.percentage_change(5.0, 10.0) == pytest.approx(-50.0)
    assert analytics.percentage_change(10.0, 10.0) == pytest.approx(0.0)
    assert analytics.percentage_change(10.0, 0.0) is None
    assert analytics.percentage_change(None, 10.0) is None
    assert analytics.percentage_change(10.0, None) is None


def test_change_direction_uses_the_signed_difference() -> None:
    assert analytics.change_direction(2.5) == "increase"
    assert analytics.change_direction(-2.5) == "decrease"
    assert analytics.change_direction(0.0) == "unchanged"
    assert analytics.change_direction(None) == "unavailable"


# ---------------------------------------------------------------------------
# Forecast metrics
# ---------------------------------------------------------------------------


def test_forecast_metrics_match_hand_calculated_values() -> None:
    metrics = analytics.forecast_metrics(
        [1.0, 2.0, 3.0, 4.0],
        [1.05, 1.9, 3.15, 3.9],
    )

    assert metrics["n"] == 4
    assert metrics["mae_kwh"] == pytest.approx(0.1)
    assert metrics["rmse_kwh"] == pytest.approx(np.sqrt(0.01125))
    assert metrics["bias_kwh"] == pytest.approx(0.0)
    assert metrics["max_absolute_error_kwh"] == pytest.approx(0.15)
    assert metrics["mape_percent"] == pytest.approx(4.375)
    assert metrics["within_10_percent_percent"] == pytest.approx(100.0)
    assert metrics["r2"] == pytest.approx(0.991)


def test_forecast_metrics_exclude_zero_actuals_from_percentage_errors() -> None:
    metrics = analytics.forecast_metrics([0.0, 2.0], [0.5, 2.1])

    assert metrics["n"] == 2
    assert metrics["mae_kwh"] == pytest.approx(0.3)
    # MAPE uses the single non-zero actual only.
    assert metrics["mape_percent"] == pytest.approx(5.0)
    assert metrics["within_10_percent_percent"] == pytest.approx(100.0)


def test_forecast_metrics_are_empty_safe() -> None:
    metrics = analytics.forecast_metrics([], [])

    assert metrics["n"] == 0
    assert all(
        metrics[key] is None
        for key in (
            "mae_kwh",
            "rmse_kwh",
            "mape_percent",
            "r2",
            "bias_kwh",
            "max_absolute_error_kwh",
            "within_10_percent_percent",
        )
    )


# ---------------------------------------------------------------------------
# Advanced patterns
# ---------------------------------------------------------------------------


def test_build_patterns_uses_only_complete_days() -> None:
    start = datetime(2010, 11, 15)
    daily = _daily_rows(start, [10, 11, 12, 13, 14, 15, 16, 17, 18, 19])
    daily.append((start + timedelta(days=10), 999.0, 1439))
    hourly = _hourly_rows(
        datetime(2010, 11, 25),
        [0.5, *([1.0] * 17), 5.0, *([1.0] * 5)],
    )

    payload = analytics.build_patterns(
        daily_rows=daily,
        hourly_rows=hourly,
        dataset_start=start,
        dataset_end=start + timedelta(days=10),
    )

    assert payload["window"]["complete_days"] == 10
    assert payload["window"]["evaluated_hours"] == 24
    summary = payload["summary"]
    assert summary["average_daily_kwh"] == pytest.approx(14.5)
    assert summary["median_daily_kwh"] == pytest.approx(14.5)
    assert summary["std_daily_kwh"] == pytest.approx(np.sqrt(8.25))
    assert summary["coefficient_of_variation_percent"] == pytest.approx(
        np.sqrt(8.25) / 14.5 * 100.0
    )
    assert summary["minimum_daily"]["consumption_kwh"] == pytest.approx(10.0)
    assert summary["maximum_daily"]["consumption_kwh"] == pytest.approx(19.0)

    assert len(payload["daily"]) == 10
    assert payload["daily"][0]["date"] == datetime(2010, 11, 15)
    assert payload["daily"][-1]["date"] == datetime(2010, 11, 24)

    # Only the Monday-Sunday week of 15-21 November is complete.
    assert len(payload["weekly"]) == 1
    assert payload["weekly"][0]["week_start"] == datetime(2010, 11, 15)
    assert payload["weekly"][0]["week_end"] == datetime(2010, 11, 21)
    assert payload["weekly"][0]["consumption_kwh"] == pytest.approx(91.0)
    assert payload["weekly"][0]["average_daily_kwh"] == pytest.approx(13.0)
    # November is incomplete, so no monthly total is claimed.
    assert payload["monthly"] == []

    assert summary["peak_hour"]["hour"] == 18
    assert summary["peak_hour"]["average_consumption_kwh"] == pytest.approx(5.0)
    assert summary["low_hour"]["hour"] == 0
    assert summary["average_hourly_kwh"] == pytest.approx(27.5 / 24.0)

    trend = summary["trend_all_days"]
    assert trend["slope_kwh_per_day"] == pytest.approx(1.0)
    assert trend["change_percent"] == pytest.approx(9.0 / 14.5 * 100.0)
    assert trend["direction"] == "increase"
    assert trend["sample_days"] == 10

    weekday = {point["day_of_week"]: point for point in payload["weekday_profile"]}
    assert len(weekday) == 7
    assert weekday[0]["average_daily_kwh"] == pytest.approx(13.5)  # Mondays 10, 17
    assert weekday[5]["average_daily_kwh"] == pytest.approx(15.0)  # Saturday
    assert summary["weekend_vs_weekday_percent"] == pytest.approx(
        (15.5 - 14.25) / 14.25 * 100.0
    )

    assert payload["peak_periods"][0]["consumption_kwh"] == pytest.approx(19.0)
    assert payload["low_periods"][0]["consumption_kwh"] == pytest.approx(10.0)
    assert payload["seasonal"]["highest_month"]["month"] == 11
    assert payload["seasonal"]["spread_percent"] == pytest.approx(0.0)


def test_build_patterns_detects_a_material_day_over_day_spike() -> None:
    start = datetime(2010, 11, 15)
    values = [10.0] * 10
    values[5] = 20.0

    payload = analytics.build_patterns(
        daily_rows=_daily_rows(start, values),
        hourly_rows=[],
        dataset_start=start,
        dataset_end=start + timedelta(days=9),
    )

    assert len(payload["unusual_increases"]) == 1
    spike = payload["unusual_increases"][0]
    assert spike["date"] == datetime(2010, 11, 20)
    assert spike["previous_date"] == datetime(2010, 11, 19)
    assert spike["change_percent"] == pytest.approx(100.0)
    assert spike["z_score"] > 2.0


def test_build_patterns_is_empty_safe_without_complete_days() -> None:
    start = datetime(2010, 11, 15)
    payload = analytics.build_patterns(
        daily_rows=_daily_rows(start, [10.0, 11.0], observations=1439),
        hourly_rows=[],
        dataset_start=start,
        dataset_end=start + timedelta(days=1),
    )

    assert payload["window"]["complete_days"] == 0
    assert payload["summary"]["average_daily_kwh"] == 0.0
    assert payload["daily"] == []
    assert payload["weekly"] == []
    assert payload["monthly"] == []
    assert payload["notes"]


# ---------------------------------------------------------------------------
# Comparisons
# ---------------------------------------------------------------------------


def _comparison(daily, **kwargs):
    return analytics.build_comparison(
        daily_rows=daily,
        actual_vs_predicted=kwargs.pop("actual_vs_predicted", None),
        dataset_start=daily[0][0] if daily else None,
        dataset_end=daily[-1][0] if daily else None,
    )


def test_build_comparison_day_and_historical_average() -> None:
    start = datetime(2010, 11, 15)
    payload = _comparison(_daily_rows(start, [10.0, 20.0, 30.0]))

    day = payload["day"]
    assert day["available"] is True
    assert day["current_kwh"] == pytest.approx(30.0)
    assert day["previous_kwh"] == pytest.approx(20.0)
    assert day["change_kwh"] == pytest.approx(10.0)
    assert day["change_percent"] == pytest.approx(50.0)
    assert day["direction"] == "increase"
    assert day["current_period_start"] == datetime(2010, 11, 17)

    # The latest week and month are incomplete and must not be compared.
    assert payload["week"]["available"] is False
    assert payload["month"]["available"] is False

    historical = payload["historical_average"]
    assert historical["available"] is True
    assert historical["historical_average_kwh"] == pytest.approx(15.0)
    assert historical["historical_median_kwh"] == pytest.approx(15.0)
    assert historical["difference_kwh"] == pytest.approx(15.0)
    assert historical["change_percent"] == pytest.approx(100.0)
    assert historical["sample_days"] == 2

    actual = payload["actual_vs_predicted"]
    assert actual["available"] is False
    assert actual["sample_hours"] == 0
    assert actual["reason"]


def test_build_comparison_week_and_month_use_equal_complete_periods() -> None:
    week_start = datetime(2010, 11, 8)
    weekly = _comparison(
        _daily_rows(week_start, [10.0] * 7 + [12.0] * 7)
    )

    week = weekly["week"]
    assert week["available"] is True
    assert week["current_kwh"] == pytest.approx(84.0)
    assert week["previous_kwh"] == pytest.approx(70.0)
    assert week["change_percent"] == pytest.approx(20.0)
    assert week["current_period_start"] == datetime(2010, 11, 15)
    assert week["previous_period_start"] == datetime(2010, 11, 8)
    # Sunday 21 November versus Saturday 20 November: 12 vs 12.
    assert weekly["day"]["change_percent"] == pytest.approx(0.0)
    assert weekly["day"]["direction"] == "unchanged"
    assert weekly["month"]["available"] is False

    monthly = _comparison(
        _daily_rows(datetime(2010, 9, 1), [5.0] * 30 + [6.0] * 31)
    )
    month = monthly["month"]
    assert month["available"] is True
    assert month["current_kwh"] == pytest.approx(186.0)
    assert month["previous_kwh"] == pytest.approx(150.0)
    assert month["change_percent"] == pytest.approx(24.0)
    assert month["current_period_start"] == datetime(2010, 10, 1)
    assert month["current_period_end"] == datetime(2010, 10, 31)


def test_build_comparison_keeps_zero_denominator_explicitly_undefined() -> None:
    start = datetime(2010, 11, 15)
    payload = _comparison(_daily_rows(start, [0.0, 5.0]))

    day = payload["day"]
    assert day["available"] is True
    assert day["current_kwh"] == pytest.approx(5.0)
    assert day["previous_kwh"] == pytest.approx(0.0)
    assert day["change_kwh"] == pytest.approx(5.0)
    assert day["change_percent"] is None
    assert day["direction"] == "increase"

    historical = payload["historical_average"]
    assert historical["available"] is True
    assert historical["change_percent"] is None
    assert historical["direction"] == "increase"


def test_build_comparison_is_unavailable_without_complete_days() -> None:
    start = datetime(2010, 11, 15)
    payload = _comparison(_daily_rows(start, [10.0, 11.0], observations=1439))

    for key in ("day", "week", "month"):
        assert payload[key]["available"] is False
        assert payload[key]["change_percent"] is None
        assert payload[key]["reason"]
    assert payload["historical_average"]["available"] is False


def test_build_comparison_adapts_a_live_backtest_payload() -> None:
    start = datetime(2010, 11, 15)
    backtest = {
        "model": {"name": "Random Forest", "version": "1.0.0"},
        "evaluation": {
            "window_start": "2010-11-16T00:00:00",
            "window_end": "2010-11-17T23:00:00",
        },
        "metrics": {"n": 48},
        "actual_total_kwh": 100.0,
        "predicted_total_kwh": 105.0,
    }

    payload = _comparison(
        _daily_rows(start, [10.0, 11.0, 12.0]),
        actual_vs_predicted=backtest,
    )

    actual = payload["actual_vs_predicted"]
    assert actual["available"] is True
    assert actual["actual_kwh"] == pytest.approx(100.0)
    assert actual["predicted_kwh"] == pytest.approx(105.0)
    assert actual["difference_kwh"] == pytest.approx(5.0)
    assert actual["change_percent"] == pytest.approx(5.0)
    assert actual["sample_hours"] == 48
    assert actual["model_name"] == "Random Forest"
    assert actual["model_version"] == "1.0.0"


# ---------------------------------------------------------------------------
# Anomaly insights
# ---------------------------------------------------------------------------


def _anomaly_record(
    timestamp: datetime,
    energy: float,
    *,
    is_anomaly: bool,
    severity: str,
    detected_at: datetime,
) -> dict[str, object]:
    return {
        "observation_timestamp": timestamp,
        "energy_consumption_kwh": energy,
        "anomaly_score": -0.02 if is_anomaly else 0.2,
        "is_anomaly": is_anomaly,
        "severity": severity,
        "detected_at": detected_at,
    }


def test_build_anomaly_insights_deduplicates_repeated_detections() -> None:
    anomaly_at = datetime(2010, 11, 20, 19, 5)
    normal_at = datetime(2010, 11, 26, 21, 1)
    records = [
        _anomaly_record(
            anomaly_at,
            3.0,
            is_anomaly=False,
            severity="none",
            detected_at=datetime(2010, 11, 27, 9, 0),
        ),
        _anomaly_record(
            anomaly_at,
            3.0,
            is_anomaly=True,
            severity="low",
            detected_at=datetime(2010, 11, 27, 10, 0),
        ),
        _anomaly_record(
            anomaly_at,
            3.0,
            is_anomaly=True,
            severity="low",
            detected_at=datetime(2010, 11, 27, 11, 0),
        ),
        _anomaly_record(
            normal_at,
            1.0,
            is_anomaly=False,
            severity="none",
            detected_at=datetime(2010, 11, 27, 9, 0),
        ),
        _anomaly_record(
            normal_at,
            1.0,
            is_anomaly=False,
            severity="none",
            detected_at=datetime(2010, 11, 27, 12, 0),
        ),
    ]

    payload = analytics.build_anomaly_insights(
        records=records,
        baseline_average_kwh=1.0,
        dataset_end=datetime(2010, 11, 27),
        detection_method="isolation_forest",
        model_info={
            "name": "Isolation Forest",
            "version": "1.0.0",
            "model_type": "IsolationForest",
        },
        recent_days=7,
    )

    assert payload["records_total"] == 5
    assert payload["unique_observations"] == 2
    assert payload["duplicate_records"] == 3
    assert payload["total_anomalies"] == 1
    assert payload["anomaly_rate_percent"] == pytest.approx(50.0)
    assert payload["severity_counts"] == {
        "none": 0,
        "low": 1,
        "medium": 0,
        "high": 0,
    }
    assert payload["model_name"] == "Isolation Forest"
    assert payload["window_start"] == anomaly_at
    assert payload["window_end"] == normal_at

    deviation = payload["deviation"]
    assert deviation["baseline_average_kwh"] == pytest.approx(1.0)
    assert deviation["mean_anomaly_kwh"] == pytest.approx(3.0)
    assert deviation["mean_normal_kwh"] == pytest.approx(1.0)
    assert deviation["deviation_from_baseline_percent"] == pytest.approx(200.0)
    assert deviation["scored_difference_percent"] == pytest.approx(200.0)

    assert payload["latest_anomaly"]["observation_timestamp"] == anomaly_at
    assert payload["latest_anomaly"]["deviation_from_baseline_percent"] == pytest.approx(
        200.0
    )

    assert len(payload["frequency_by_day"]) == 7  # 20-26 November
    assert len(payload["frequency_by_hour"]) == 24
    assert len(payload["frequency_by_weekday"]) == 7
    assert len(payload["frequency_by_month"]) == 1
    by_hour = {point["hour"]: point for point in payload["frequency_by_hour"]}
    assert by_hour[19]["anomalies"] == 1
    assert by_hour[19]["rate_percent"] == pytest.approx(100.0)
    by_weekday = {point["day_of_week"]: point for point in payload["frequency_by_weekday"]}
    assert by_weekday[5]["anomalies"] == 1  # Saturday 20 November

    historical = payload["historical_comparison"]
    assert historical["current_anomalies"] == 0
    assert historical["previous_anomalies"] == 1
    assert historical["change_percent"] == pytest.approx(-100.0)
    assert historical["direction"] == "decrease"


def test_build_anomaly_insights_is_empty_safe() -> None:
    payload = analytics.build_anomaly_insights(
        records=[],
        baseline_average_kwh=None,
        dataset_end=None,
        detection_method=None,
        model_info=None,
    )

    assert payload["records_total"] == 0
    assert payload["unique_observations"] == 0
    assert payload["total_anomalies"] == 0
    assert payload["anomaly_rate_percent"] == 0.0
    assert payload["severity_counts"] == {
        "none": 0,
        "low": 0,
        "medium": 0,
        "high": 0,
    }
    assert payload["frequency_by_day"] == []
    assert payload["frequency_by_hour"] == []
    assert payload["latest_anomaly"] is None
    assert "not a confirmed" in payload["label_status"]
    assert payload["notes"]


# ---------------------------------------------------------------------------
# Forecast feature parity
# ---------------------------------------------------------------------------


def _continuous_series(periods: int = 200) -> pd.Series:
    index = pd.date_range("2010-11-01", periods=periods, freq="h")
    offsets = np.arange(periods, dtype=float)
    values = 0.5 + 0.25 * np.sin(offsets / 5.0) + 0.001 * offsets
    return pd.Series(values, index=index)


def test_vectorised_backtest_features_match_the_production_builder() -> None:
    series = _continuous_series()
    target = series.index[-1]

    frame = prediction_frame(series, FEATURES, start=target, end=target)
    expected = build_forecast_features(series, target, FEATURES)

    assert len(frame) == 1
    assert frame.loc[0, "target_timestamp"] == target
    assert frame.loc[0, "actual_kwh"] == pytest.approx(series.loc[target])
    np.testing.assert_allclose(
        frame[FEATURES].to_numpy(dtype=float),
        expected.to_numpy(dtype=float),
        rtol=1e-12,
        atol=1e-12,
    )


def test_backtest_requires_a_complete_168_hour_window() -> None:
    series = _continuous_series()
    frame = prediction_frame(
        series,
        FEATURES,
        start=series.index[0],
        end=series.index[-1],
    )

    # 200 hourly rows minus the 168 rows needed for the longest lag/window.
    assert len(frame) == 32
    assert frame["target_timestamp"].iloc[0] == series.index[168]
    assert frame["target_timestamp"].iloc[-1] == series.index[-1]


def test_backtest_skips_missing_hours() -> None:
    series = _continuous_series()
    gap = series.index[190]
    series = series.drop(gap)
    # The service reindexes to a continuous hourly range so a missing hour is
    # represented by NaN rather than silently shifting every later lag.
    full_index = pd.date_range(series.index.min(), series.index.max(), freq="h")
    series = series.reindex(full_index)

    frame = prediction_frame(
        series,
        FEATURES,
        start=series.index[180],
        end=series.index[-1],
    )

    assert gap not in set(frame["target_timestamp"])
    assert frame["actual_kwh"].notna().all()
    # The 168-hour rolling window stays incomplete for the rest of this short
    # series, so only the ten hours before the gap remain evaluable.
    assert len(frame) == 10
    assert frame["target_timestamp"].iloc[-1] == series.index[189]
