"""Deterministic Pandas/NumPy analytics for Phase 7.

Every function in this module is a pure transformation of rows read from
PostgreSQL. The service layer supplies the data and wraps the results in the
response schemas; nothing here invents a baseline, a saving or a percentage.
Where a percentage is mathematically undefined (for example a zero previous
period) the result is ``None`` rather than a fabricated number.
"""

from __future__ import annotations

import calendar
from datetime import datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd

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

COMPLETE_DAY_OBSERVATIONS = 1_440
COMPLETE_HOUR_OBSERVATIONS = 60
MAX_DAILY_SERIES = 90
MAX_WEEKLY_SERIES = 26
MAX_MONTHLY_SERIES = 12
UNUSUAL_Z_THRESHOLD = 2.0
UNUSUAL_CHANGE_THRESHOLD = 20.0
ANOMALY_LABEL_STATUS = (
    "Unsupervised deviation candidate, not a confirmed electricity fault. "
    "No labelled accuracy, precision, recall or F1 is claimed."
)


def finite(value: Any) -> float | None:
    """Return a JSON-safe float or ``None`` for NaN/inf/missing values."""

    if value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if np.isfinite(result) else None


def percentage_change(current: float | None, previous: float | None) -> float | None:
    """Percentage change, or ``None`` when the previous value is zero/missing."""

    if current is None or previous is None or previous == 0:
        return None
    return (float(current) - float(previous)) / float(previous) * 100.0


def change_direction(change: float | None) -> str:
    if change is None:
        return "unavailable"
    if abs(change) < 1e-9:
        return "unchanged"
    return "increase" if change > 0 else "decrease"


def _fmt_date(value: Any) -> str:
    stamp = pd.Timestamp(value)
    if pd.isna(stamp):
        return "—"
    return stamp.strftime("%d %b %Y")


def _fmt_hour(hour: int) -> str:
    return f"{hour:02d}:00"


def _fmt_kwh(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:,.2f} kWh"


def _fmt_pct(value: float | None, decimals: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value:+.{decimals}f}%"


def daily_frame(rows: list[tuple[datetime, float, int]]) -> pd.DataFrame:
    """Build the complete/incomplete daily frame from repository rows."""

    columns = ["date", "consumption_kwh", "observation_count", "is_complete"]
    if not rows:
        return pd.DataFrame(columns=columns)
    frame = pd.DataFrame(
        rows,
        columns=["date", "consumption_kwh", "observation_count"],
    )
    frame["date"] = pd.to_datetime(frame["date"])
    frame["consumption_kwh"] = pd.to_numeric(
        frame["consumption_kwh"], errors="coerce"
    ).astype(float)
    frame["observation_count"] = pd.to_numeric(
        frame["observation_count"], errors="coerce"
    ).fillna(0).astype(int)
    frame["is_complete"] = frame["observation_count"] == COMPLETE_DAY_OBSERVATIONS
    return frame.sort_values("date").reset_index(drop=True)


def _daily_point(
    row: pd.Series,
    mean: float,
    std: float,
) -> dict[str, Any]:
    value = float(row["consumption_kwh"])
    return {
        "period_start": row["date"].to_pydatetime(),
        "consumption_kwh": value,
        "deviation_from_mean_percent": percentage_change(value, mean),
        "z_score": ((value - mean) / std) if std > 0 else None,
    }


def _trend(frame: pd.DataFrame, last_n: int | None) -> dict[str, Any]:
    subset = frame if last_n is None else frame.tail(last_n)
    sample_days = len(subset)
    if sample_days < 3:
        return {
            "slope_kwh_per_day": None,
            "change_percent": None,
            "direction": "unavailable",
            "sample_days": sample_days,
        }

    values = subset["consumption_kwh"].to_numpy(dtype=float)
    days = (subset["date"] - subset["date"].min()).dt.total_seconds() / 86_400.0
    x = days.to_numpy(dtype=float)
    if np.ptp(x) <= 0:
        return {
            "slope_kwh_per_day": None,
            "change_percent": None,
            "direction": "unavailable",
            "sample_days": sample_days,
        }

    slope = float(np.polyfit(x, values, 1)[0])
    mean = float(values.mean())
    change = (slope * float(x.max()) / mean * 100.0) if mean > 0 else None
    if change is None:
        direction = "unavailable"
    elif abs(change) < 1.0:
        direction = "stable"
    else:
        direction = "increase" if change > 0 else "decrease"
    return {
        "slope_kwh_per_day": slope,
        "change_percent": change,
        "direction": direction,
        "sample_days": sample_days,
    }


def _empty_patterns(
    *,
    dataset_start: datetime | None,
    dataset_end: datetime | None,
) -> dict[str, Any]:
    trend = {
        "slope_kwh_per_day": None,
        "change_percent": None,
        "direction": "unavailable",
        "sample_days": 0,
    }
    return {
        "window": {
            "start_timestamp": dataset_start,
            "end_timestamp": dataset_end,
            "complete_days": 0,
            "evaluated_hours": 0,
        },
        "summary": {
            "average_daily_kwh": 0.0,
            "median_daily_kwh": 0.0,
            "std_daily_kwh": 0.0,
            "coefficient_of_variation_percent": None,
            "minimum_daily": None,
            "maximum_daily": None,
            "average_hourly_kwh": None,
            "peak_hour": None,
            "low_hour": None,
            "weekday_average_kwh": None,
            "weekend_average_kwh": None,
            "weekend_vs_weekday_percent": None,
            "trend_last_30_days": trend,
            "trend_all_days": trend,
        },
        "daily": [],
        "weekly": [],
        "monthly": [],
        "hourly_profile": [],
        "weekday_profile": [],
        "calendar_month_profile": [],
        "peak_periods": [],
        "low_periods": [],
        "unusual_increases": [],
        "weekday_consistency": [],
        "seasonal": {
            "highest_month": None,
            "lowest_month": None,
            "spread_percent": None,
        },
        "notes": [
            "No complete 24-hour day is available in the stored readings.",
        ],
    }


def build_patterns(
    *,
    daily_rows: list[tuple[datetime, float, int]],
    hourly_rows: list[tuple[datetime, float, int]],
    dataset_start: datetime | None,
    dataset_end: datetime | None,
) -> dict[str, Any]:
    """Daily/weekly/monthly patterns, peaks, trends and unusual increases."""

    daily = daily_frame(daily_rows)
    complete = daily.loc[daily["is_complete"]].copy()
    if complete.empty:
        return _empty_patterns(dataset_start=dataset_start, dataset_end=dataset_end)

    complete = complete.sort_values("date").reset_index(drop=True)
    values = complete["consumption_kwh"].to_numpy(dtype=float)
    mean = float(values.mean())
    median = float(np.median(values))
    std = float(values.std(ddof=0))
    coefficient = (std / mean * 100.0) if mean > 0 else None

    complete["deviation_from_mean_percent"] = [
        percentage_change(value, mean) for value in values
    ]
    complete["z_score"] = ((complete["consumption_kwh"] - mean) / std) if std > 0 else np.nan
    complete["day_of_week"] = complete["date"].dt.weekday

    minimum_row = complete.loc[complete["consumption_kwh"].idxmin()]
    maximum_row = complete.loc[complete["consumption_kwh"].idxmax()]

    # Hourly profile from complete clock-hours only. The caller normally
    # supplies the most recent 30 days so the profile stays recent while the
    # daily summary still uses the full stored history.
    hourly = pd.DataFrame(
        hourly_rows,
        columns=["period_start", "consumption_kwh", "observation_count"],
    )
    if not hourly.empty:
        hourly["period_start"] = pd.to_datetime(hourly["period_start"])
        hourly = hourly.loc[
            hourly["observation_count"] == COMPLETE_HOUR_OBSERVATIONS
        ].copy()
        hourly["hour"] = hourly["period_start"].dt.hour
    hourly_profile: list[dict[str, Any]] = []
    average_hourly: float | None = None
    peak_hour: dict[str, Any] | None = None
    low_hour: dict[str, Any] | None = None
    if not hourly.empty:
        grouped = (
            hourly.groupby("hour")["consumption_kwh"]
            .agg(["mean", "count"])
            .reindex(range(24))
        )
        total_mean = float(grouped["mean"].sum())
        for hour in range(24):
            hour_mean = grouped.loc[hour, "mean"]
            count = grouped.loc[hour, "count"]
            if pd.isna(hour_mean):
                continue
            value = float(hour_mean)
            hourly_profile.append(
                {
                    "hour": hour,
                    "average_consumption_kwh": value,
                    "share_percent": (value / total_mean * 100.0) if total_mean > 0 else 0.0,
                    "sample_count": int(count) if not pd.isna(count) else 0,
                }
            )
        if hourly_profile:
            average_hourly = float(
                np.mean([point["average_consumption_kwh"] for point in hourly_profile])
            )
            peak_hour = max(
                hourly_profile,
                key=lambda point: point["average_consumption_kwh"],
            )
            low_hour = min(
                hourly_profile,
                key=lambda point: point["average_consumption_kwh"],
            )

    # Weekday profile and recurring-pattern consistency.
    weekday_profile: list[dict[str, Any]] = []
    weekday_consistency: list[dict[str, Any]] = []
    grouped_weekday = complete.groupby("day_of_week")["consumption_kwh"]
    for day in range(7):
        series = (
            grouped_weekday.get_group(day)
            if day in grouped_weekday.groups
            else pd.Series(dtype=float)
        )
        if series.empty:
            continue
        day_mean = float(series.mean())
        weekday_profile.append(
            {
                "day_of_week": day,
                "day_name": DAY_NAMES[day],
                "average_daily_kwh": day_mean,
                "sample_count": int(series.size),
                "difference_from_overall_percent": percentage_change(day_mean, mean),
            }
        )
        weekday_consistency.append(
            {
                "day_of_week": day,
                "day_name": DAY_NAMES[day],
                "average_daily_kwh": day_mean,
                "occurrences": int(series.size),
                "above_average_share_percent": float((series > mean).mean() * 100.0),
                "difference_from_overall_percent": percentage_change(day_mean, mean),
            }
        )

    weekday_values = complete.loc[complete["day_of_week"] < 5, "consumption_kwh"]
    weekend_values = complete.loc[complete["day_of_week"] >= 5, "consumption_kwh"]
    weekday_average = float(weekday_values.mean()) if not weekday_values.empty else None
    weekend_average = float(weekend_values.mean()) if not weekend_values.empty else None
    weekend_difference = (
        percentage_change(weekend_average, weekday_average)
        if weekend_average is not None and weekday_average is not None
        else None
    )

    # Weekly totals: only weeks with seven complete days are used for the
    # chart, so a partial week at either edge cannot masquerade as a full week.
    weekly_points: list[dict[str, Any]] = []
    complete["week_end"] = complete["date"] + pd.to_timedelta(
        6 - complete["date"].dt.weekday, unit="D"
    )
    weekly = complete.groupby("week_end").agg(
        consumption_kwh=("consumption_kwh", "sum"),
        days_count=("consumption_kwh", "size"),
    )
    for week_end, row in weekly.tail(MAX_WEEKLY_SERIES).iterrows():
        days_count = int(row["days_count"])
        if days_count != 7:
            continue
        week_start = week_end - timedelta(days=6)
        weekly_points.append(
            {
                "week_start": week_start.to_pydatetime(),
                "week_end": week_end.to_pydatetime(),
                "consumption_kwh": float(row["consumption_kwh"]),
                "average_daily_kwh": float(row["consumption_kwh"]) / days_count,
                "days_count": days_count,
            }
        )

    # Monthly totals: complete calendar months only.
    monthly_points: list[dict[str, Any]] = []
    monthly = complete.assign(month=complete["date"].dt.to_period("M")).groupby("month").agg(
        consumption_kwh=("consumption_kwh", "sum"),
        days_count=("consumption_kwh", "size"),
    )
    for period, row in monthly.tail(MAX_MONTHLY_SERIES).iterrows():
        days_count = int(row["days_count"])
        expected = calendar.monthrange(period.year, period.month)[1]
        if days_count != expected:
            continue
        monthly_points.append(
            {
                "month_start": period.start_time.to_pydatetime(),
                "consumption_kwh": float(row["consumption_kwh"]),
                "average_daily_kwh": float(row["consumption_kwh"]) / days_count,
                "days_count": days_count,
            }
        )

    # Calendar-month seasonality: average complete-day consumption per month.
    calendar_month_profile: list[dict[str, Any]] = []
    for month in sorted(complete["date"].dt.month.unique()):
        subset = complete.loc[complete["date"].dt.month == month, "consumption_kwh"]
        month_mean = float(subset.mean())
        calendar_month_profile.append(
            {
                "month": int(month),
                "month_name": MONTH_NAMES[int(month) - 1],
                "average_daily_kwh": month_mean,
                "sample_days": int(subset.size),
                "difference_from_overall_percent": percentage_change(month_mean, mean),
            }
        )
    highest_month = (
        max(calendar_month_profile, key=lambda point: point["average_daily_kwh"])
        if calendar_month_profile
        else None
    )
    lowest_month = (
        min(calendar_month_profile, key=lambda point: point["average_daily_kwh"])
        if calendar_month_profile
        else None
    )
    spread = (
        percentage_change(
            highest_month["average_daily_kwh"], lowest_month["average_daily_kwh"]
        )
        if highest_month is not None and lowest_month is not None
        else None
    )

    # Unusual day-over-day increases: both a statistical z-score and a
    # material percentage change are required.
    unusual: list[dict[str, Any]] = []
    changes = complete["consumption_kwh"].diff()
    change_std = float(changes.std(ddof=0)) if changes.notna().sum() > 1 else 0.0
    change_mean = float(changes.mean()) if changes.notna().sum() > 1 else 0.0
    if change_std > 0:
        for index in range(1, len(complete)):
            change = float(changes.iloc[index])
            percent = percentage_change(
                float(complete["consumption_kwh"].iloc[index]),
                float(complete["consumption_kwh"].iloc[index - 1]),
            )
            z_score = (change - change_mean) / change_std
            if percent is None or percent < UNUSUAL_CHANGE_THRESHOLD:
                continue
            if z_score < UNUSUAL_Z_THRESHOLD:
                continue
            unusual.append(
                {
                    "date": complete["date"].iloc[index].to_pydatetime(),
                    "previous_date": complete["date"].iloc[index - 1].to_pydatetime(),
                    "consumption_kwh": float(complete["consumption_kwh"].iloc[index]),
                    "previous_consumption_kwh": float(
                        complete["consumption_kwh"].iloc[index - 1]
                    ),
                    "change_kwh": change,
                    "change_percent": percent,
                    "z_score": float(z_score),
                }
            )
    unusual = unusual[-5:]

    peak_periods = [
        _daily_point(complete.loc[index], mean, std)
        for index in complete["consumption_kwh"].nlargest(5).index
    ]
    low_periods = [
        _daily_point(complete.loc[index], mean, std)
        for index in complete["consumption_kwh"].nsmallest(5).index
    ]

    daily_points = [
        {
            "date": row["date"].to_pydatetime(),
            "consumption_kwh": float(row["consumption_kwh"]),
            "deviation_from_mean_percent": finite(row["deviation_from_mean_percent"]),
            "z_score": finite(row["z_score"]),
        }
        for _, row in complete.tail(MAX_DAILY_SERIES).iterrows()
    ]

    return {
        "window": {
            "start_timestamp": dataset_start,
            "end_timestamp": dataset_end,
            "complete_days": int(len(complete)),
            "evaluated_hours": int(len(hourly)),
        },
        "summary": {
            "average_daily_kwh": mean,
            "median_daily_kwh": median,
            "std_daily_kwh": std,
            "coefficient_of_variation_percent": coefficient,
            "minimum_daily": _daily_point(minimum_row, mean, std),
            "maximum_daily": _daily_point(maximum_row, mean, std),
            "average_hourly_kwh": average_hourly,
            "peak_hour": peak_hour,
            "low_hour": low_hour,
            "weekday_average_kwh": weekday_average,
            "weekend_average_kwh": weekend_average,
            "weekend_vs_weekday_percent": weekend_difference,
            "trend_last_30_days": _trend(complete, 30),
            "trend_all_days": _trend(complete, None),
        },
        "daily": daily_points,
        "weekly": weekly_points,
        "monthly": monthly_points,
        "hourly_profile": hourly_profile,
        "weekday_profile": weekday_profile,
        "calendar_month_profile": calendar_month_profile,
        "peak_periods": peak_periods,
        "low_periods": low_periods,
        "unusual_increases": unusual,
        "weekday_consistency": weekday_consistency,
        "seasonal": {
            "highest_month": highest_month,
            "lowest_month": lowest_month,
            "spread_percent": spread,
        },
        "notes": [
            "Daily statistics use complete days only (exactly 1,440 stored minute observations).",
            "The daily series shows the most recent 90 complete days; summaries use "
            "every complete day.",
            "Peak and low hours use complete clock-hours from the most recent 30 days.",
            "Unusual increases require a day-over-day change of at least 20% and a "
            "z-score of at least 2.",
        ],
    }


def _unavailable_period(reason: str) -> dict[str, Any]:
    return {
        "available": False,
        "current_period_start": None,
        "current_period_end": None,
        "previous_period_start": None,
        "previous_period_end": None,
        "current_kwh": None,
        "previous_kwh": None,
        "change_kwh": None,
        "change_percent": None,
        "direction": "unavailable",
        "reason": reason,
    }


def _period_comparison(
    *,
    current_values: pd.Series,
    previous_values: pd.Series,
    current_start: pd.Timestamp,
    current_end: pd.Timestamp,
    previous_start: pd.Timestamp,
    previous_end: pd.Timestamp,
) -> dict[str, Any]:
    current = float(current_values.sum())
    previous = float(previous_values.sum())
    difference = current - previous
    change = percentage_change(current, previous)
    return {
        "available": True,
        "current_period_start": current_start.to_pydatetime(),
        "current_period_end": current_end.to_pydatetime(),
        "previous_period_start": previous_start.to_pydatetime(),
        "previous_period_end": previous_end.to_pydatetime(),
        "current_kwh": current,
        "previous_kwh": previous,
        "change_kwh": difference,
        "change_percent": change,
        "direction": change_direction(difference),
        "reason": None,
    }


def build_comparison(
    *,
    daily_rows: list[tuple[datetime, float, int]],
    actual_vs_predicted: dict[str, Any] | None,
    dataset_start: datetime | None,
    dataset_end: datetime | None,
) -> dict[str, Any]:
    """Day/week/month/historical comparisons from complete stored days."""

    daily = daily_frame(daily_rows)
    complete = daily.loc[daily["is_complete"]].sort_values("date").reset_index(drop=True)
    if complete.empty:
        unavailable = _unavailable_period(
            "No complete 24-hour day is available for a like-for-like comparison."
        )
        return {
            "day": unavailable,
            "week": unavailable,
            "month": unavailable,
            "historical_average": {
                "available": False,
                "current_period_start": None,
                "current_period_end": None,
                "current_kwh": None,
                "historical_average_kwh": None,
                "historical_median_kwh": None,
                "difference_kwh": None,
                "change_percent": None,
                "direction": "unavailable",
                "sample_days": 0,
                "reason": "No complete 24-hour day is available.",
            },
            "actual_vs_predicted": _actual_vs_predicted(actual_vs_predicted),
            "notes": ["Comparisons require complete days; partial days are excluded."],
        }

    complete["date"] = pd.to_datetime(complete["date"])
    latest = complete.iloc[-1]
    latest_date = pd.Timestamp(latest["date"]).normalize()

    # Day: latest complete day against the immediately preceding calendar day.
    previous_day = latest_date - timedelta(days=1)
    previous_rows = complete.loc[complete["date"] == previous_day]
    if previous_rows.empty:
        day = _unavailable_period(
            "The calendar day before the latest complete day has no complete data."
        )
    else:
        day = _period_comparison(
            current_values=complete.loc[complete["date"] == latest_date, "consumption_kwh"],
            previous_values=previous_rows["consumption_kwh"],
            current_start=latest_date,
            current_end=latest_date,
            previous_start=previous_day,
            previous_end=previous_day,
        )

    # Week: latest complete Monday-Sunday week against the previous full week.
    complete["week_start"] = complete["date"] - pd.to_timedelta(
        complete["date"].dt.weekday, unit="D"
    )
    week_groups = complete.groupby("week_start")
    latest_week_start = pd.Timestamp(complete["week_start"].max())
    latest_week = week_groups.get_group(latest_week_start)
    previous_week_start = latest_week_start - timedelta(days=7)
    previous_week = (
        week_groups.get_group(previous_week_start)
        if previous_week_start in week_groups.groups
        else complete.iloc[0:0]
    )
    if len(latest_week) != 7:
        week = _unavailable_period(
            "The latest calendar week does not contain seven complete days."
        )
    elif len(previous_week) != 7:
        week = _unavailable_period(
            "The week before the latest complete week has no complete data."
        )
    else:
        week = _period_comparison(
            current_values=latest_week["consumption_kwh"],
            previous_values=previous_week["consumption_kwh"],
            current_start=latest_week_start,
            current_end=latest_week_start + timedelta(days=6),
            previous_start=previous_week_start,
            previous_end=previous_week_start + timedelta(days=6),
        )

    # Month: latest complete calendar month against the previous complete month.
    complete["month"] = complete["date"].dt.to_period("M")
    month_groups = complete.groupby("month")
    latest_month = complete["month"].max()
    latest_month_rows = month_groups.get_group(latest_month)
    latest_month_complete = len(latest_month_rows) == calendar.monthrange(
        latest_month.year, latest_month.month
    )[1]
    previous_month = latest_month - 1
    previous_month_rows = (
        month_groups.get_group(previous_month)
        if previous_month in month_groups.groups
        else complete.iloc[0:0]
    )
    previous_month_complete = len(previous_month_rows) == calendar.monthrange(
        previous_month.year, previous_month.month
    )[1]
    if not latest_month_complete:
        month = _unavailable_period(
            "The latest calendar month does not contain every complete day."
        )
    elif not previous_month_complete:
        month = _unavailable_period(
            "The month before the latest complete month has no complete data."
        )
    else:
        month = _period_comparison(
            current_values=latest_month_rows["consumption_kwh"],
            previous_values=previous_month_rows["consumption_kwh"],
            current_start=latest_month.start_time,
            current_end=latest_month.end_time.normalize(),
            previous_start=previous_month.start_time,
            previous_end=previous_month.end_time.normalize(),
        )

    # Latest complete day against the average of every earlier complete day.
    baseline = complete.loc[complete["date"] < latest_date, "consumption_kwh"]
    if baseline.empty:
        historical_average = {
            "available": False,
            "current_period_start": latest_date.to_pydatetime(),
            "current_period_end": latest_date.to_pydatetime(),
            "current_kwh": float(latest["consumption_kwh"]),
            "historical_average_kwh": None,
            "historical_median_kwh": None,
            "difference_kwh": None,
            "change_percent": None,
            "direction": "unavailable",
            "sample_days": 0,
            "reason": "No earlier complete day is available as a baseline.",
        }
    else:
        average = float(baseline.mean())
        difference = float(latest["consumption_kwh"]) - average
        historical_average = {
            "available": True,
            "current_period_start": latest_date.to_pydatetime(),
            "current_period_end": latest_date.to_pydatetime(),
            "current_kwh": float(latest["consumption_kwh"]),
            "historical_average_kwh": average,
            "historical_median_kwh": float(baseline.median()),
            "difference_kwh": difference,
            "change_percent": percentage_change(float(latest["consumption_kwh"]), average),
            "direction": change_direction(difference),
            "sample_days": int(baseline.size),
            "reason": None,
        }

    return {
        "day": day,
        "week": week,
        "month": month,
        "historical_average": historical_average,
        "actual_vs_predicted": _actual_vs_predicted(actual_vs_predicted),
        "notes": [
            "Period comparisons use complete days only; partial days are excluded.",
            "A percentage change is omitted when the previous period totals zero.",
            "The historical baseline excludes the latest complete day.",
        ],
    }


def _actual_vs_predicted(payload: dict[str, Any] | None) -> dict[str, Any]:
    """Adapt the forecast backtest payload to the comparison schema."""

    metrics = (payload or {}).get("metrics") or {}
    evaluation = (payload or {}).get("evaluation") or {}
    model = (payload or {}).get("model") or {}
    if not payload or not metrics.get("n"):
        return {
            "available": False,
            "actual_kwh": None,
            "predicted_kwh": None,
            "difference_kwh": None,
            "change_percent": None,
            "direction": "unavailable",
            "sample_hours": 0,
            "window_start": None,
            "window_end": None,
            "model_name": None,
            "model_version": None,
            "reason": (
                payload.get("reason")
                if payload and payload.get("reason")
                else "Forecast evaluation is unavailable."
            ),
        }
    actual = finite(payload.get("actual_total_kwh"))
    predicted = finite(payload.get("predicted_total_kwh"))
    difference = (
        float(predicted) - float(actual)
        if actual is not None and predicted is not None
        else None
    )
    return {
        "available": True,
        "actual_kwh": actual,
        "predicted_kwh": predicted,
        "difference_kwh": difference,
        "change_percent": percentage_change(predicted, actual),
        "direction": change_direction(difference),
        "sample_hours": int(metrics.get("n") or 0),
        "window_start": evaluation.get("window_start"),
        "window_end": evaluation.get("window_end"),
        "model_name": model.get("name"),
        "model_version": model.get("version"),
        "reason": None,
    }


def forecast_metrics(
    actual: list[float] | np.ndarray,
    predicted: list[float] | np.ndarray,
) -> dict[str, Any]:
    """MAE, RMSE, MAPE, R², bias and tolerance share for paired values."""

    actual_values = np.asarray(actual, dtype=float)
    predicted_values = np.asarray(predicted, dtype=float)
    mask = np.isfinite(actual_values) & np.isfinite(predicted_values)
    actual_values = actual_values[mask]
    predicted_values = predicted_values[mask]
    n = int(actual_values.size)
    if n == 0:
        return {
            "n": 0,
            "mae_kwh": None,
            "rmse_kwh": None,
            "mape_percent": None,
            "r2": None,
            "bias_kwh": None,
            "max_absolute_error_kwh": None,
            "within_10_percent_percent": None,
        }

    errors = predicted_values - actual_values
    absolute_errors = np.abs(errors)
    mae = float(absolute_errors.mean())
    rmse = float(np.sqrt(np.mean(errors**2)))
    bias = float(errors.mean())
    max_error = float(absolute_errors.max())

    nonzero = actual_values != 0
    mape = (
        float(np.mean(absolute_errors[nonzero] / np.abs(actual_values[nonzero])) * 100.0)
        if bool(nonzero.any())
        else None
    )

    if n >= 2:
        total = float(np.sum((actual_values - actual_values.mean()) ** 2))
        residual = float(np.sum(errors**2))
        r2 = 1.0 - residual / total if total > 0 else None
    else:
        r2 = None

    within = (
        float(
            np.mean(
                absolute_errors[nonzero]
                <= np.abs(actual_values[nonzero]) * 0.10
            )
            * 100.0
        )
        if bool(nonzero.any())
        else None
    )

    return {
        "n": n,
        "mae_kwh": mae,
        "rmse_kwh": rmse,
        "mape_percent": mape,
        "r2": r2,
        "bias_kwh": bias,
        "max_absolute_error_kwh": max_error,
        "within_10_percent_percent": within,
    }


def _evidence(label: str, value: str) -> dict[str, str]:
    return {"label": label, "value": value}


def _latest_day_story(patterns: dict[str, Any], comparison: dict[str, Any]) -> str:
    daily = patterns.get("daily") or []
    baseline = comparison.get("historical_average") or {}
    if not daily or not baseline.get("available"):
        return "Daily history"
    latest = daily[-1]["date"]
    return f"Latest complete day ({_fmt_date(latest)})"


def build_insights(
    *,
    patterns: dict[str, Any],
    comparison: dict[str, Any],
    anomaly: dict[str, Any] | None,
    forecast: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Generate deterministic, evidence-backed insights from computed results."""

    insights: list[dict[str, Any]] = []
    summary = patterns.get("summary") or {}
    daily = patterns.get("daily") or []
    seasonal = patterns.get("seasonal") or {}
    baseline = comparison.get("historical_average") or {}

    def add(
        *,
        identifier: str,
        category: str,
        severity: str,
        title: str,
        description: str,
        evidence: list[dict[str, str]],
        period: str,
        metric: float | None,
    ) -> None:
        insights.append(
            {
                "id": identifier,
                "category": category,
                "severity": severity,
                "title": title,
                "description": description,
                "evidence": evidence,
                "period": period,
                "metric_value": metric,
            }
        )

    # Period-over-period changes.
    for key, label in (("day", "day"), ("week", "week"), ("month", "month")):
        period = comparison.get(key) or {}
        if not period.get("available"):
            continue
        change = period.get("change_percent")
        if change is None or abs(change) < 3.0:
            continue
        direction_word = "rose" if change > 0 else "fell"
        add(
            identifier=f"change-{key}",
            category="comparison",
            severity="warning" if change > 0 else "positive",
            title=f"Consumption {direction_word} {abs(change):.1f}% versus the previous {label}",
            description=(
                f"The latest complete {label} used {period['current_kwh']:,.2f} kWh, "
                f"compared with {period['previous_kwh']:,.2f} kWh in the previous "
                f"complete {label}."
            ),
            evidence=[
                _evidence("Current period", _fmt_kwh(period["current_kwh"])),
                _evidence("Previous period", _fmt_kwh(period["previous_kwh"])),
                _evidence("Change", _fmt_pct(change)),
            ],
            period=(
                f"{_fmt_date(period['current_period_start'])} – "
                f"{_fmt_date(period['current_period_end'])}"
            ),
            metric=change,
        )

    # Peak and low hours from the recent complete-hour profile.
    peak_hour = summary.get("peak_hour")
    if peak_hour:
        difference = percentage_change(
            peak_hour["average_consumption_kwh"], summary.get("average_hourly_kwh")
        )
        add(
            identifier="peak-hour",
            category="peak",
            severity="warning" if (difference or 0) >= 25 else "info",
            title=f"Demand peaks at {_fmt_hour(peak_hour['hour'])}",
            description=(
                f"The {_fmt_hour(peak_hour['hour'])} hour averages "
                f"{peak_hour['average_consumption_kwh']:,.2f} kWh"
                + (
                    f", {difference:+.1f}% versus the hourly mean."
                    if difference is not None
                    else "."
                )
            ),
            evidence=[
                _evidence("Peak hour average", _fmt_kwh(peak_hour["average_consumption_kwh"])),
                _evidence("Hourly mean", _fmt_kwh(summary.get("average_hourly_kwh"))),
                _evidence("Complete hours evaluated", f"{peak_hour['sample_count']:,}"),
            ],
            period="Most recent 30 days of complete clock-hours",
            metric=difference,
        )
    low_hour = summary.get("low_hour")
    if low_hour:
        difference = percentage_change(
            low_hour["average_consumption_kwh"], summary.get("average_hourly_kwh")
        )
        add(
            identifier="low-hour",
            category="low",
            severity="positive",
            title=f"Lowest demand occurs at {_fmt_hour(low_hour['hour'])}",
            description=(
                f"The {_fmt_hour(low_hour['hour'])} hour averages "
                f"{low_hour['average_consumption_kwh']:,.2f} kWh"
                + (
                    f", {difference:+.1f}% versus the hourly mean."
                    if difference is not None
                    else "."
                )
            ),
            evidence=[
                _evidence("Low hour average", _fmt_kwh(low_hour["average_consumption_kwh"])),
                _evidence("Hourly mean", _fmt_kwh(summary.get("average_hourly_kwh"))),
                _evidence("Complete hours evaluated", f"{low_hour['sample_count']:,}"),
            ],
            period="Most recent 30 days of complete clock-hours",
            metric=difference,
        )

    # Consistently above or below the historical baseline.
    if baseline.get("available") and daily:
        average = baseline.get("historical_average_kwh")
        latest_seven = daily[-7:]
        if average and len(latest_seven) >= 5:
            above = sum(point["consumption_kwh"] > average for point in latest_seven)
            recent_mean = float(
                np.mean([point["consumption_kwh"] for point in latest_seven])
            )
            recent_change = percentage_change(recent_mean, average)
            if (
                recent_change is not None
                and abs(recent_change) >= 5.0
                and above >= max(4, len(latest_seven) - 2)
            ):
                add(
                    identifier="recent-vs-historical",
                    category="comparison",
                    severity="warning" if recent_change > 0 else "positive",
                    title=(
                        "Recent consumption is consistently "
                        f"{'above' if recent_change > 0 else 'below'} the historical average"
                    ),
                    description=(
                        f"The last {len(latest_seven)} complete days average "
                        f"{recent_mean:,.2f} kWh/day versus a historical average of "
                        f"{average:,.2f} kWh/day; {above} of those days are "
                        f"{'above' if recent_change > 0 else 'below'} the baseline."
                    ),
                    evidence=[
                        _evidence("Recent daily average", _fmt_kwh(recent_mean)),
                        _evidence("Historical average", _fmt_kwh(average)),
                        _evidence("Days above baseline", f"{above} of {len(latest_seven)}"),
                    ],
                    period=(
                        f"{_fmt_date(latest_seven[0]['date'])} – "
                        f"{_fmt_date(latest_seven[-1]['date'])}"
                    ),
                    metric=recent_change,
                )
            elif recent_change is not None and abs(recent_change) >= 5.0:
                add(
                    identifier="latest-vs-historical",
                    category="comparison",
                    severity="warning" if recent_change > 0 else "positive",
                    title=(
                        f"Latest complete day is {abs(recent_change):.1f}% "
                        f"{'above' if recent_change > 0 else 'below'} the historical average"
                    ),
                    description=(
                        f"The latest complete day used "
                        f"{baseline.get('current_kwh'):,.2f} kWh versus a historical "
                        f"average of {average:,.2f} kWh across "
                        f"{baseline.get('sample_days'):,} earlier complete days."
                    ),
                    evidence=[
                        _evidence("Latest complete day", _fmt_kwh(baseline.get("current_kwh"))),
                        _evidence("Historical average", _fmt_kwh(average)),
                        _evidence("Baseline days", f"{baseline.get('sample_days'):,}"),
                    ],
                    period=_latest_day_story(patterns, comparison),
                    metric=recent_change,
                )

    # 30-day trend.
    trend = summary.get("trend_last_30_days") or {}
    if (
        trend.get("direction") in {"increase", "decrease"}
        and trend.get("change_percent") is not None
    ):
        change = trend["change_percent"]
        if abs(change) >= 3.0:
            add(
                identifier="trend-30-days",
                category="trend",
                severity="warning" if change > 0 else "positive",
                title=(
                    f"30-day daily consumption trend is "
                    f"{'rising' if change > 0 else 'falling'} {abs(change):.1f}%"
                ),
                description=(
                    f"A least-squares line fitted to the last {trend['sample_days']} "
                    f"complete days changes by {trend['slope_kwh_per_day']:+.3f} kWh/day."
                ),
                evidence=[
                    _evidence("Fitted slope", f"{trend['slope_kwh_per_day']:+.3f} kWh/day"),
                    _evidence("Fitted change", _fmt_pct(change)),
                    _evidence("Days in fit", f"{trend['sample_days']}"),
                ],
                period="Most recent 30 complete days",
                metric=change,
            )

    # Variability.
    coefficient = summary.get("coefficient_of_variation_percent")
    if coefficient is not None and coefficient >= 30:
        add(
            identifier="high-variability",
            category="trend",
            severity="warning",
            title=f"Day-to-day consumption varies by {coefficient:.1f}%",
            description=(
                f"The coefficient of variation across {patterns['window']['complete_days']:,} "
                f"complete days is {coefficient:.1f}%, indicating a volatile daily profile."
            ),
            evidence=[
                _evidence("Daily mean", _fmt_kwh(summary.get("average_daily_kwh"))),
                _evidence("Daily standard deviation", _fmt_kwh(summary.get("std_daily_kwh"))),
                _evidence("Coefficient of variation", f"{coefficient:.1f}%"),
            ],
            period="All complete days",
            metric=coefficient,
        )

    # Unusual increases.
    unusual = patterns.get("unusual_increases") or []
    if unusual:
        latest = unusual[-1]
        add(
            identifier="unusual-increase",
            category="pattern",
            severity="warning",
            title=f"Unusual daily increase on {_fmt_date(latest['date'])}",
            description=(
                f"Daily consumption rose {latest['change_percent']:+.1f}% from "
                f"{latest['previous_consumption_kwh']:,.2f} kWh to "
                f"{latest['consumption_kwh']:,.2f} kWh, a change z-score of "
                f"{latest['z_score']:.2f}."
            ),
            evidence=[
                _evidence("Day total", _fmt_kwh(latest["consumption_kwh"])),
                _evidence("Previous day", _fmt_kwh(latest["previous_consumption_kwh"])),
                _evidence("Change z-score", f"{latest['z_score']:.2f}"),
            ],
            period=f"{_fmt_date(latest['previous_date'])} – {_fmt_date(latest['date'])}",
            metric=latest["change_percent"],
        )

    # Recurring weekday pattern.
    consistency = patterns.get("weekday_consistency") or []
    if consistency:
        recurring = max(
            consistency,
            key=lambda point: abs(point.get("difference_from_overall_percent") or 0),
        )
        difference = recurring.get("difference_from_overall_percent")
        if (
            difference is not None
            and abs(difference) >= 10
            and recurring["above_average_share_percent"] >= 60
        ):
            add(
                identifier="recurring-weekday",
                category="pattern",
                severity="info",
                title=(
                    f"{recurring['day_name']}s are consistently "
                    f"{'above' if difference > 0 else 'below'} the weekly average"
                ),
                description=(
                    f"{recurring['day_name']} averages "
                    f"{recurring['average_daily_kwh']:,.2f} kWh/day, "
                    f"{difference:+.1f}% versus the overall daily mean, and is above the mean on "
                    f"{recurring['above_average_share_percent']:.0f}% of occurrences."
                ),
                evidence=[
                    _evidence("Weekday average", _fmt_kwh(recurring["average_daily_kwh"])),
                    _evidence("Difference", _fmt_pct(difference)),
                    _evidence("Occurrences", f"{recurring['occurrences']}"),
                ],
                period="All complete days",
                metric=difference,
            )

    # Seasonal spread.
    highest = seasonal.get("highest_month")
    lowest = seasonal.get("lowest_month")
    spread = seasonal.get("spread_percent")
    if highest and lowest and spread is not None and abs(spread) >= 20:
        add(
            identifier="seasonal-spread",
            category="pattern",
            severity="info",
            title=f"{highest['month_name']} is the heaviest calendar month",
            description=(
                f"Average daily consumption is {highest['average_daily_kwh']:,.2f} kWh in "
                f"{highest['month_name']} versus {lowest['average_daily_kwh']:,.2f} kWh in "
                f"{lowest['month_name']}, a spread of {spread:.1f}%."
            ),
            evidence=[
                _evidence(
                    f"{highest['month_name']} average",
                    _fmt_kwh(highest["average_daily_kwh"]),
                ),
                _evidence(
                    f"{lowest['month_name']} average",
                    _fmt_kwh(lowest["average_daily_kwh"]),
                ),
                _evidence("Spread", _fmt_pct(spread)),
            ],
            period="All complete days, grouped by calendar month",
            metric=spread,
        )

    # Anomaly insights.
    if anomaly and anomaly.get("unique_observations"):
        rate = anomaly.get("anomaly_rate_percent") or 0.0
        latest_anomaly = anomaly.get("latest_anomaly")
        add(
            identifier="anomaly-frequency",
            category="anomaly",
            severity="warning" if rate >= 5 else "info",
            title=(
                f"{anomaly['total_anomalies']} unique anomaly "
                f"{'observation' if anomaly['total_anomalies'] == 1 else 'observations'} flagged"
            ),
            description=(
                f"The Isolation Forest flagged {anomaly['total_anomalies']} of "
                f"{anomaly['unique_observations']} unique scored observations "
                f"({rate:.2f}%). Repeated detection runs of the same observation are collapsed."
            ),
            evidence=[
                _evidence("Unique scored observations", f"{anomaly['unique_observations']:,}"),
                _evidence("Unique anomalies", f"{anomaly['total_anomalies']:,}"),
                _evidence("Anomaly rate", f"{rate:.2f}%"),
                *(
                    [
                        _evidence(
                            "Latest flagged observation",
                            _fmt_date(latest_anomaly["observation_timestamp"]),
                        )
                    ]
                    if latest_anomaly
                    else []
                ),
            ],
            period=(
                f"{_fmt_date(anomaly.get('window_start'))} – "
                f"{_fmt_date(anomaly.get('window_end'))}"
            ),
            metric=rate,
        )

    # Forecast performance.
    if forecast and forecast.get("metrics", {}).get("n"):
        metrics = forecast["metrics"]
        mape = metrics.get("mape_percent")
        bias = metrics.get("bias_kwh")
        severity = "warning" if (mape or 0) >= 20 or abs(bias or 0) >= 0.2 else "info"
        add(
            identifier="forecast-error",
            category="forecast",
            severity=severity,
            title=(
                f"Forecast backtest MAE is {metrics['mae_kwh']:.3f} kWh "
                f"across {metrics['n']} hours"
            ),
            description=(
                f"One-step-ahead predictions from the saved model were compared with "
                f"complete actual hours. RMSE is {metrics['rmse_kwh']:.3f} kWh, "
                f"MAPE is {mape:.1f}%, and mean bias is {bias:+.3f} kWh."
            ),
            evidence=[
                _evidence("MAE", _fmt_kwh(metrics["mae_kwh"])),
                _evidence("RMSE", _fmt_kwh(metrics["rmse_kwh"])),
                _evidence("MAPE", f"{mape:.1f}%" if mape is not None else "—"),
                _evidence("Mean bias", f"{bias:+.3f} kWh"),
            ],
            period=(
                f"{_fmt_date(forecast['evaluation']['window_start'])} – "
                f"{_fmt_date(forecast['evaluation']['window_end'])}"
            ),
            metric=mape,
        )

    return insights


def build_recommendations(
    *,
    patterns: dict[str, Any],
    comparison: dict[str, Any],
    anomaly: dict[str, Any] | None,
    forecast: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    """Deterministic recommendations with explicit reasons and supporting data."""

    recommendations: list[dict[str, Any]] = []
    summary = patterns.get("summary") or {}
    daily = patterns.get("daily") or []
    baseline = comparison.get("historical_average") or {}

    def add(
        *,
        identifier: str,
        category: str,
        priority: str,
        title: str,
        description: str,
        reason: str,
        evidence: list[dict[str, str]],
        supporting_data: dict[str, float | int | str | None],
    ) -> None:
        recommendations.append(
            {
                "id": identifier,
                "category": category,
                "priority": priority,
                "title": title,
                "description": description,
                "reason": reason,
                "evidence": evidence,
                "supporting_data": supporting_data,
            }
        )

    peak_hour = summary.get("peak_hour")
    if peak_hour:
        difference = percentage_change(
            peak_hour["average_consumption_kwh"], summary.get("average_hourly_kwh")
        )
        if difference is not None and difference >= 10:
            add(
                identifier="shift-peak-usage",
                category="peak",
                priority="high" if difference >= 25 else "medium",
                title=f"Shift flexible usage away from the {_fmt_hour(peak_hour['hour'])} peak",
                description=(
                    f"The {_fmt_hour(peak_hour['hour'])} hour has the highest average "
                    f"consumption in the recent complete-hour profile. Where practical, "
                    f"move deferrable tasks outside this window."
                ),
                reason=(
                    f"The peak hour averages {peak_hour['average_consumption_kwh']:,.2f} kWh, "
                    f"{difference:+.1f}% versus the hourly mean."
                ),
                evidence=[
                    _evidence("Peak hour", _fmt_hour(peak_hour["hour"])),
                    _evidence("Peak average", _fmt_kwh(peak_hour["average_consumption_kwh"])),
                    _evidence("Difference from mean", _fmt_pct(difference)),
                ],
                supporting_data={
                    "peak_hour": peak_hour["hour"],
                    "peak_average_kwh": peak_hour["average_consumption_kwh"],
                    "hourly_mean_kwh": summary.get("average_hourly_kwh"),
                    "difference_percent": difference,
                },
            )

    low_hour = summary.get("low_hour")
    if low_hour:
        difference = percentage_change(
            low_hour["average_consumption_kwh"], summary.get("average_hourly_kwh")
        )
        if difference is not None and difference <= -10:
            add(
                identifier="use-low-demand-window",
                category="monitoring",
                priority="low",
                title=f"Use the {_fmt_hour(low_hour['hour'])} low-demand window for flexible tasks",
                description=(
                    f"The {_fmt_hour(low_hour['hour'])} hour has the lowest average "
                    f"consumption in the recent complete-hour profile. Schedule optional "
                    f"loads there when convenient."
                ),
                reason=(
                    f"The low hour averages {low_hour['average_consumption_kwh']:,.2f} kWh, "
                    f"{difference:+.1f}% versus the hourly mean."
                ),
                evidence=[
                    _evidence("Low hour", _fmt_hour(low_hour["hour"])),
                    _evidence("Low-hour average", _fmt_kwh(low_hour["average_consumption_kwh"])),
                    _evidence("Difference from mean", _fmt_pct(difference)),
                ],
                supporting_data={
                    "low_hour": low_hour["hour"],
                    "low_average_kwh": low_hour["average_consumption_kwh"],
                    "hourly_mean_kwh": summary.get("average_hourly_kwh"),
                    "difference_percent": difference,
                },
            )

    if daily and baseline.get("available"):
        latest = daily[-1]
        z_score = latest.get("z_score")
        change = baseline.get("change_percent")
        if (z_score is not None and z_score >= 1.5) or (change is not None and change >= 15):
            add(
                identifier="review-high-day",
                category="high_usage",
                priority="high" if (z_score or 0) >= 2 else "medium",
                title=f"Review the high-consumption day on {_fmt_date(latest['date'])}",
                description=(
                    "The latest complete day is materially above its historical baseline. "
                    "Check for sustained high-load activity or a metering/data issue before "
                    "treating it as a normal pattern."
                ),
                reason=(
                    f"The day used {latest['consumption_kwh']:,.2f} kWh versus a historical "
                    f"average of {baseline.get('historical_average_kwh'):,.2f} kWh"
                    + (f" (z-score {z_score:.2f})." if z_score is not None else ".")
                ),
                evidence=[
                    _evidence("Day total", _fmt_kwh(latest["consumption_kwh"])),
                    _evidence(
                        "Historical average",
                        _fmt_kwh(baseline.get("historical_average_kwh")),
                    ),
                    _evidence("Change", _fmt_pct(change)),
                ],
                supporting_data={
                    "date": str(latest["date"]),
                    "daily_kwh": latest["consumption_kwh"],
                    "historical_average_kwh": baseline.get("historical_average_kwh"),
                    "change_percent": change,
                    "z_score": z_score,
                },
            )
        elif change is not None and change >= 3:
            add(
                identifier="compare-with-history",
                category="monitoring",
                priority="low",
                title="Compare current consumption with the historical average",
                description=(
                    "The latest complete day is moderately above its historical baseline. "
                    "Compare the day with the same weekday in earlier weeks to decide whether "
                    "the difference is routine."
                ),
                reason=(
                    f"The latest day is {change:+.1f}% versus the average of "
                    f"{baseline.get('sample_days'):,} earlier complete days."
                ),
                evidence=[
                    _evidence("Latest day", _fmt_kwh(latest["consumption_kwh"])),
                    _evidence(
                        "Historical average",
                        _fmt_kwh(baseline.get("historical_average_kwh")),
                    ),
                    _evidence("Change", _fmt_pct(change)),
                ],
                supporting_data={
                    "date": str(latest["date"]),
                    "daily_kwh": latest["consumption_kwh"],
                    "historical_average_kwh": baseline.get("historical_average_kwh"),
                    "change_percent": change,
                },
            )

    consistency = patterns.get("weekday_consistency") or []
    if consistency:
        recurring = max(
            consistency,
            key=lambda point: abs(point.get("difference_from_overall_percent") or 0),
        )
        difference = recurring.get("difference_from_overall_percent")
        if (
            difference is not None
            and difference >= 10
            and recurring["above_average_share_percent"] >= 60
        ):
            add(
                identifier="review-recurring-weekday",
                category="pattern",
                priority="medium",
                title=f"Review repeated high consumption on {recurring['day_name']}s",
                description=(
                    f"{recurring['day_name']} is repeatedly above the weekly average. "
                    "Review the recurring routine on that day and confirm whether the load "
                    "is necessary."
                ),
                reason=(
                    f"{recurring['day_name']} averages "
                    f"{recurring['average_daily_kwh']:,.2f} kWh/day "
                    f"({difference:+.1f}% versus the overall mean) and is above the mean on "
                    f"{recurring['above_average_share_percent']:.0f}% of occurrences."
                ),
                evidence=[
                    _evidence("Weekday", recurring["day_name"]),
                    _evidence("Average", _fmt_kwh(recurring["average_daily_kwh"])),
                    _evidence(
                        "Above-average share",
                        f"{recurring['above_average_share_percent']:.0f}%",
                    ),
                ],
                supporting_data={
                    "day_of_week": recurring["day_of_week"],
                    "day_name": recurring["day_name"],
                    "average_daily_kwh": recurring["average_daily_kwh"],
                    "difference_percent": difference,
                    "above_average_share_percent": recurring["above_average_share_percent"],
                },
            )

    if anomaly and anomaly.get("total_anomalies"):
        rate = anomaly.get("anomaly_rate_percent") or 0.0
        latest_anomaly = anomaly.get("latest_anomaly")
        add(
            identifier="investigate-anomalies",
            category="anomaly",
            priority="high" if rate >= 5 else "medium",
            title="Inspect flagged consumption deviations",
            description=(
                "The saved Isolation Forest has flagged unique observations as statistical "
                "deviations. Review the flagged timestamps and their consumption values; "
                "these are deviation candidates, not confirmed faults."
            ),
            reason=(
                f"{anomaly['total_anomalies']} of {anomaly['unique_observations']} unique "
                f"scored observations are flagged ({rate:.2f}%)."
            ),
            evidence=[
                _evidence("Unique anomalies", f"{anomaly['total_anomalies']:,}"),
                _evidence("Unique scored observations", f"{anomaly['unique_observations']:,}"),
                _evidence("Anomaly rate", f"{rate:.2f}%"),
            ],
            supporting_data={
                "total_anomalies": anomaly["total_anomalies"],
                "unique_observations": anomaly["unique_observations"],
                "anomaly_rate_percent": rate,
                "latest_anomaly": (
                    str(latest_anomaly["observation_timestamp"])
                    if latest_anomaly
                    else None
                ),
            },
        )

    if forecast and forecast.get("metrics", {}).get("n"):
        metrics = forecast["metrics"]
        mape = metrics.get("mape_percent")
        bias = metrics.get("bias_kwh")
        if (mape is not None and mape >= 20) or abs(bias or 0) >= 0.15:
            add(
                identifier="review-forecast",
                category="forecast",
                priority="medium",
                title="Re-check forecast inputs before planning around predictions",
                description=(
                    "The live one-step-ahead backtest shows a material forecast error or "
                    "bias. Treat individual predictions with caution and compare them with "
                    "the recent actual series."
                ),
                reason=(
                    f"Backtest MAPE is {mape:.1f}% and mean bias is {bias:+.3f} kWh across "
                    f"{metrics['n']} evaluated hours."
                ),
                evidence=[
                    _evidence("MAE", _fmt_kwh(metrics["mae_kwh"])),
                    _evidence("MAPE", f"{mape:.1f}%" if mape is not None else "—"),
                    _evidence("Mean bias", f"{bias:+.3f} kWh"),
                ],
                supporting_data={
                    "mae_kwh": metrics.get("mae_kwh"),
                    "rmse_kwh": metrics.get("rmse_kwh"),
                    "mape_percent": mape,
                    "bias_kwh": bias,
                    "evaluated_hours": metrics.get("n"),
                },
            )

    coefficient = summary.get("coefficient_of_variation_percent")
    if coefficient is not None and coefficient >= 30:
        add(
            identifier="investigate-variability",
            category="monitoring",
            priority="medium",
            title="Investigate day-to-day consumption variability",
            description=(
                "Daily totals vary widely around their mean. Review whether the variation "
                "comes from routine high-load days, missing data or unusual events."
            ),
            reason=(
                f"The coefficient of variation is {coefficient:.1f}% across "
                f"{patterns['window']['complete_days']:,} complete days."
            ),
            evidence=[
                _evidence("Daily mean", _fmt_kwh(summary.get("average_daily_kwh"))),
                _evidence("Daily standard deviation", _fmt_kwh(summary.get("std_daily_kwh"))),
                _evidence("Coefficient of variation", f"{coefficient:.1f}%"),
            ],
            supporting_data={
                "average_daily_kwh": summary.get("average_daily_kwh"),
                "std_daily_kwh": summary.get("std_daily_kwh"),
                "coefficient_of_variation_percent": coefficient,
            },
        )

    if not recommendations:
        add(
            identifier="continue-monitoring",
            category="monitoring",
            priority="low",
            title="Continue monitoring daily totals",
            description=(
                "No material deviation triggered a specific recommendation. Keep the daily "
                "comparison and anomaly review running so a change is detected early."
            ),
            reason="All evaluated rules remained below their configured thresholds.",
            evidence=[
                _evidence("Complete days evaluated", f"{patterns['window']['complete_days']:,}"),
                _evidence("Daily average", _fmt_kwh(summary.get("average_daily_kwh"))),
            ],
            supporting_data={
                "complete_days": patterns["window"]["complete_days"],
                "average_daily_kwh": summary.get("average_daily_kwh"),
            },
        )

    return recommendations


def _empty_anomaly(
    *,
    records_total: int,
    detection_method: str | None,
    model_info: dict[str, Any] | None,
) -> dict[str, Any]:
    return {
        "detection_method": detection_method,
        "model_name": (model_info or {}).get("name"),
        "model_version": (model_info or {}).get("version"),
        "model_type": (model_info or {}).get("model_type"),
        "records_total": records_total,
        "unique_observations": 0,
        "duplicate_records": records_total,
        "total_anomalies": 0,
        "anomaly_rate_percent": 0.0,
        "window_start": None,
        "window_end": None,
        "severity_counts": {"none": 0, "low": 0, "medium": 0, "high": 0},
        "latest_anomaly": None,
        "frequency_by_day": [],
        "frequency_by_hour": [],
        "frequency_by_weekday": [],
        "frequency_by_month": [],
        "deviation": {
            "baseline_average_kwh": None,
            "mean_anomaly_kwh": None,
            "mean_normal_kwh": None,
            "deviation_from_baseline_kwh": None,
            "deviation_from_baseline_percent": None,
            "scored_difference_percent": None,
            "sample_anomalies": 0,
            "sample_normal": 0,
        },
        "historical_comparison": {
            "recent_days": 7,
            "current_window_start": None,
            "current_window_end": None,
            "previous_window_start": None,
            "previous_window_end": None,
            "current_anomalies": 0,
            "previous_anomalies": 0,
            "change_percent": None,
            "direction": "unavailable",
        },
        "anomalies": [],
        "label_status": ANOMALY_LABEL_STATUS,
        "notes": [
            "No anomaly detection records are stored yet; run detection to populate this view.",
            ANOMALY_LABEL_STATUS,
        ],
    }


def build_anomaly_insights(
    *,
    records: list[dict[str, Any]],
    baseline_average_kwh: float | None,
    dataset_end: datetime | None,
    detection_method: str | None,
    model_info: dict[str, Any] | None,
    recent_days: int = 7,
) -> dict[str, Any]:
    """Frequency, distribution, deviation and historical anomaly comparison."""

    if not records:
        return _empty_anomaly(
            records_total=0,
            detection_method=detection_method,
            model_info=model_info,
        )

    frame = pd.DataFrame(records)
    frame["observation_timestamp"] = pd.to_datetime(frame["observation_timestamp"])
    frame["detected_at"] = pd.to_datetime(frame["detected_at"])
    frame["energy_consumption_kwh"] = pd.to_numeric(
        frame["energy_consumption_kwh"], errors="coerce"
    ).astype(float)
    frame["anomaly_score"] = pd.to_numeric(
        frame["anomaly_score"], errors="coerce"
    ).astype(float)
    frame = frame.sort_values(["observation_timestamp", "detected_at"]).drop_duplicates(
        subset=["observation_timestamp"], keep="last"
    )
    frame = frame.sort_values("observation_timestamp").reset_index(drop=True)
    records_total = len(records)
    unique_total = int(len(frame))
    anomalies = frame.loc[frame["is_anomaly"].astype(bool)].copy()

    window_start = frame["observation_timestamp"].min().to_pydatetime()
    window_end = frame["observation_timestamp"].max().to_pydatetime()

    # Frequency by day, including zero-anomaly days between the first and last
    # scored observation so the date distribution is not visually misleading.
    frame["day"] = frame["observation_timestamp"].dt.normalize()
    anomalies["day"] = anomalies["observation_timestamp"].dt.normalize()
    day_index = pd.date_range(frame["day"].min(), frame["day"].max(), freq="D")
    scored_by_day = frame.groupby("day").size().reindex(day_index, fill_value=0)
    anomalies_by_day = anomalies.groupby("day").size().reindex(day_index, fill_value=0)
    frequency_by_day = [
        {
            "date": day.to_pydatetime(),
            "anomalies": int(anomalies_by_day.loc[day]),
            "scored": int(scored_by_day.loc[day]),
            "rate_percent": (
                float(anomalies_by_day.loc[day]) / float(scored_by_day.loc[day]) * 100.0
                if scored_by_day.loc[day]
                else 0.0
            ),
        }
        for day in day_index
    ]

    frame["hour"] = frame["observation_timestamp"].dt.hour
    anomalies["hour"] = anomalies["observation_timestamp"].dt.hour
    scored_by_hour = frame.groupby("hour").size().reindex(range(24), fill_value=0)
    anomalies_by_hour = anomalies.groupby("hour").size().reindex(range(24), fill_value=0)
    frequency_by_hour = [
        {
            "hour": hour,
            "anomalies": int(anomalies_by_hour.loc[hour]),
            "scored": int(scored_by_hour.loc[hour]),
            "rate_percent": (
                float(anomalies_by_hour.loc[hour]) / float(scored_by_hour.loc[hour]) * 100.0
                if scored_by_hour.loc[hour]
                else 0.0
            ),
        }
        for hour in range(24)
    ]

    frame["day_of_week"] = frame["observation_timestamp"].dt.weekday
    anomalies["day_of_week"] = anomalies["observation_timestamp"].dt.weekday
    scored_by_weekday = frame.groupby("day_of_week").size().reindex(range(7), fill_value=0)
    anomalies_by_weekday = (
        anomalies.groupby("day_of_week").size().reindex(range(7), fill_value=0)
    )
    frequency_by_weekday = [
        {
            "day_of_week": day,
            "day_name": DAY_NAMES[day],
            "anomalies": int(anomalies_by_weekday.loc[day]),
            "scored": int(scored_by_weekday.loc[day]),
            "rate_percent": (
                float(anomalies_by_weekday.loc[day])
                / float(scored_by_weekday.loc[day])
                * 100.0
                if scored_by_weekday.loc[day]
                else 0.0
            ),
        }
        for day in range(7)
    ]

    frame["month"] = frame["observation_timestamp"].dt.to_period("M").dt.to_timestamp()
    anomalies["month"] = anomalies["observation_timestamp"].dt.to_period("M").dt.to_timestamp()
    month_index = pd.period_range(
        frame["observation_timestamp"].min().to_period("M"),
        frame["observation_timestamp"].max().to_period("M"),
        freq="M",
    ).to_timestamp()
    scored_by_month = frame.groupby("month").size().reindex(month_index, fill_value=0)
    anomalies_by_month = anomalies.groupby("month").size().reindex(month_index, fill_value=0)
    frequency_by_month = [
        {
            "month": month.to_pydatetime(),
            "anomalies": int(anomalies_by_month.loc[month]),
            "scored": int(scored_by_month.loc[month]),
            "rate_percent": (
                float(anomalies_by_month.loc[month]) / float(scored_by_month.loc[month]) * 100.0
                if scored_by_month.loc[month]
                else 0.0
            ),
        }
        for month in month_index
    ]

    baseline = finite(baseline_average_kwh)
    mean_anomaly = (
        float(anomalies["energy_consumption_kwh"].mean())
        if not anomalies.empty
        else None
    )
    normal = frame.loc[~frame["is_anomaly"].astype(bool)]
    mean_normal = float(normal["energy_consumption_kwh"].mean()) if not normal.empty else None
    deviation_from_baseline = (
        mean_anomaly - baseline
        if mean_anomaly is not None and baseline is not None
        else None
    )
    deviation = {
        "baseline_average_kwh": baseline,
        "mean_anomaly_kwh": mean_anomaly,
        "mean_normal_kwh": mean_normal,
        "deviation_from_baseline_kwh": deviation_from_baseline,
        "deviation_from_baseline_percent": percentage_change(mean_anomaly, baseline),
        "scored_difference_percent": percentage_change(mean_anomaly, mean_normal),
        "sample_anomalies": int(len(anomalies)),
        "sample_normal": int(len(normal)),
    }

    detail_rows: list[dict[str, Any]] = []
    for _, row in anomalies.iterrows():
        energy = float(row["energy_consumption_kwh"])
        detail_rows.append(
            {
                "observation_timestamp": row["observation_timestamp"].to_pydatetime(),
                "energy_consumption_kwh": energy,
                "anomaly_score": float(row["anomaly_score"]),
                "severity": str(row["severity"]),
                "deviation_from_baseline_percent": percentage_change(energy, baseline),
            }
        )
    latest_anomaly = detail_rows[-1] if detail_rows else None

    severity_counts = {"none": 0, "low": 0, "medium": 0, "high": 0}
    for severity in anomalies["severity"].astype(str):
        if severity in severity_counts:
            severity_counts[severity] += 1
        else:
            severity_counts[severity] = 1

    # Recent window vs the equally sized window immediately before it.
    end_date = (
        pd.Timestamp(dataset_end).normalize()
        if dataset_end is not None
        else pd.Timestamp(window_end).normalize()
    )
    current_start = end_date - timedelta(days=recent_days - 1)
    previous_end = current_start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=recent_days - 1)
    anomaly_dates = anomalies["observation_timestamp"].dt.normalize()
    current_count = int(
        ((anomaly_dates >= current_start) & (anomaly_dates <= end_date)).sum()
    )
    previous_count = int(
        ((anomaly_dates >= previous_start) & (anomaly_dates <= previous_end)).sum()
    )
    change = percentage_change(current_count, previous_count)
    historical = {
        "recent_days": recent_days,
        "current_window_start": current_start.to_pydatetime(),
        "current_window_end": end_date.to_pydatetime(),
        "previous_window_start": previous_start.to_pydatetime(),
        "previous_window_end": previous_end.to_pydatetime(),
        "current_anomalies": current_count,
        "previous_anomalies": previous_count,
        "change_percent": change,
        "direction": change_direction(current_count - previous_count),
    }

    return {
        "detection_method": detection_method,
        "model_name": (model_info or {}).get("name"),
        "model_version": (model_info or {}).get("version"),
        "model_type": (model_info or {}).get("model_type"),
        "records_total": records_total,
        "unique_observations": unique_total,
        "duplicate_records": records_total - unique_total,
        "total_anomalies": int(len(anomalies)),
        "anomaly_rate_percent": (
            float(len(anomalies)) / float(unique_total) * 100.0 if unique_total else 0.0
        ),
        "window_start": window_start,
        "window_end": window_end,
        "severity_counts": severity_counts,
        "latest_anomaly": latest_anomaly,
        "frequency_by_day": frequency_by_day,
        "frequency_by_hour": frequency_by_hour,
        "frequency_by_weekday": frequency_by_weekday,
        "frequency_by_month": frequency_by_month,
        "deviation": deviation,
        "historical_comparison": historical,
        "anomalies": detail_rows,
        "label_status": ANOMALY_LABEL_STATUS,
        "notes": [
            "Repeated detection runs of the same observation are collapsed to the "
            "latest stored result.",
            "Anomaly labels are unsupervised deviation candidates, not confirmed faults.",
            "Deviation compares flagged minute consumption with the average of all "
            "stored readings.",
        ],
    }
