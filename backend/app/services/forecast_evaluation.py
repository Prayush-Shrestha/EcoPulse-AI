"""One-step-ahead evaluation of the saved Phase 4 forecaster.

The saved Random Forest is reused unchanged. Features are built with the same
causal lag/rolling definitions as ``app.ml.inference.build_forecast_features``,
but vectorised so a multi-day backtest is a single model call. The function is
covered by a parity test against the production single-row builder.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from app.ml.inference import FORECAST_LAGS, FORECAST_ROLLING_WINDOWS


def build_feature_frame(
    series: pd.Series,
    feature_names: list[str],
) -> pd.DataFrame:
    """Build causal feature rows for every timestamp in a continuous series.

    ``series`` must be indexed by an hourly ``DatetimeIndex`` and reindexed to a
    continuous hourly range, with missing hours represented by ``NaN``. Rows
    whose lag/rolling window is incomplete are returned with ``NaN`` features
    and are filtered by the caller.
    """

    if not isinstance(series.index, pd.DatetimeIndex):
        raise ValueError("Forecast history must use a DatetimeIndex.")
    if series.index.has_duplicates:
        raise ValueError("Forecast history contains duplicate timestamps.")

    index = series.index
    calendar = index.isocalendar()
    day_of_week = index.weekday.to_numpy()
    month = index.month.to_numpy()
    hour = index.hour.to_numpy()

    frame = pd.DataFrame(
        {
            "target_timestamp": index,
            "actual_kwh": series.to_numpy(dtype=float),
            "hour": hour,
            "day_of_week": day_of_week,
            "day_of_month": index.day.to_numpy(),
            "day_of_year": index.dayofyear.to_numpy(),
            "week_of_year": calendar["week"].to_numpy(dtype=int),
            "month": month,
            "is_weekend": day_of_week >= 5,
            "hour_sin": np.sin(2.0 * np.pi * hour / 24.0),
            "hour_cos": np.cos(2.0 * np.pi * hour / 24.0),
            "dow_sin": np.sin(2.0 * np.pi * day_of_week / 7.0),
            "dow_cos": np.cos(2.0 * np.pi * day_of_week / 7.0),
            "month_sin": np.sin(2.0 * np.pi * (month - 1) / 12.0),
            "month_cos": np.cos(2.0 * np.pi * (month - 1) / 12.0),
        }
    )

    for lag in FORECAST_LAGS:
        frame[f"lag_{lag}"] = series.shift(lag).to_numpy(dtype=float)

    previous = series.shift(1)
    for window in FORECAST_ROLLING_WINDOWS:
        frame[f"rolling_mean_{window}"] = previous.rolling(window).mean().to_numpy(
            dtype=float
        )
    frame["rolling_std_24"] = previous.rolling(24).std(ddof=0).to_numpy(dtype=float)

    missing = [name for name in feature_names if name not in frame.columns]
    if missing:
        raise ValueError(
            "Saved forecast features are not reproducible: " + ", ".join(missing)
        )
    return frame


def prediction_frame(
    series: pd.Series,
    feature_names: list[str],
    *,
    start: pd.Timestamp,
    end: pd.Timestamp,
) -> pd.DataFrame:
    """Return evaluable target rows between ``start`` and ``end`` inclusive."""

    frame = build_feature_frame(series, feature_names)
    feature_values = frame[feature_names].to_numpy(dtype=float)
    finite = np.isfinite(feature_values).all(axis=1)
    mask = (
        (frame["target_timestamp"] >= start)
        & (frame["target_timestamp"] <= end)
        & frame["actual_kwh"].notna()
        & finite
    )
    return frame.loc[mask].reset_index(drop=True)


def series_points(
    timestamps: list[pd.Timestamp],
    actual: np.ndarray,
    predicted: np.ndarray,
) -> list[dict[str, object]]:
    """Build the per-hour actual/predicted/error rows for the response."""

    points: list[dict[str, object]] = []
    for timestamp, actual_value, predicted_value in zip(
        timestamps, actual, predicted, strict=True
    ):
        error = float(predicted_value) - float(actual_value)
        absolute = abs(error)
        percentage = (
            absolute / abs(float(actual_value)) * 100.0
            if float(actual_value) != 0
            else None
        )
        points.append(
            {
                "timestamp": timestamp.to_pydatetime(),
                "actual_kwh": float(actual_value),
                "predicted_kwh": float(predicted_value),
                "error_kwh": error,
                "absolute_error_kwh": absolute,
                "percentage_error": percentage,
            }
        )
    return points
