"""Phase 7 advanced analytics endpoints and exact compatibility aliases."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.anomaly import AnomalyRecord

API = "/api/v1/analytics"
ALIAS = "/api/analytics"
PHASE7_PATHS = (
    "/patterns",
    "/comparison",
    "/insights",
    "/recommendations",
    "/forecast-performance",
    "/anomaly-summary",
)


def _complete_days(seeded: dict[str, Any]):
    frame = seeded["frame"].assign(day=seeded["frame"]["timestamp"].dt.floor("D"))
    grouped = frame.groupby("day").agg(
        rows=("energy_consumption_kwh", "size"),
        total=("energy_consumption_kwh", "sum"),
    )
    return grouped.loc[grouped["rows"] == 1440].sort_index()


def _without_generated_at(payload: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in payload.items() if key != "generated_at"}


# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------


def test_patterns_uses_real_complete_days(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    response = client.get(f"{API}/patterns")

    assert response.status_code == 200
    assert "NaN" not in response.text
    payload = response.json()
    complete = _complete_days(seeded)

    assert payload["window"]["complete_days"] == len(complete) == 11
    assert payload["window"]["start_timestamp"] == seeded["start"].isoformat()
    assert payload["window"]["end_timestamp"] == seeded["end"].isoformat()
    assert len(payload["daily"]) == 11
    assert payload["daily"][-1]["date"] == "2010-11-25T00:00:00"

    for point, (day, row) in zip(payload["daily"], complete.iterrows(), strict=True):
        assert point["date"] == day.isoformat()
        assert point["consumption_kwh"] == pytest.approx(float(row["total"]), abs=1e-6)

    summary = payload["summary"]
    assert summary["average_daily_kwh"] == pytest.approx(float(complete["total"].mean()))
    assert summary["minimum_daily"]["consumption_kwh"] == pytest.approx(
        float(complete["total"].min())
    )
    assert summary["maximum_daily"]["consumption_kwh"] == pytest.approx(
        float(complete["total"].max())
    )

    # 15-21 November is the only complete Monday-Sunday week in the slice.
    assert len(payload["weekly"]) == 1
    assert payload["weekly"][0]["week_start"] == "2010-11-15T00:00:00"
    assert payload["weekly"][0]["consumption_kwh"] == pytest.approx(
        float(complete["total"].iloc[:7].sum())
    )
    # November is incomplete, so no monthly total is claimed.
    assert payload["monthly"] == []

    assert len(payload["hourly_profile"]) == 24
    assert len(payload["weekday_profile"]) == 7
    assert len(payload["calendar_month_profile"]) == 1
    assert payload["calendar_month_profile"][0]["month"] == 11


def test_patterns_alias_matches_the_canonical_route(client: TestClient) -> None:
    canonical = client.get(f"{API}/patterns")
    alias = client.get(f"{ALIAS}/patterns")

    assert canonical.status_code == 200
    assert alias.status_code == 200
    assert _without_generated_at(canonical.json()) == _without_generated_at(alias.json())


# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------


def test_comparison_compares_complete_periods_only(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    response = client.get(f"{API}/comparison")

    assert response.status_code == 200
    assert "NaN" not in response.text
    payload = response.json()
    complete = _complete_days(seeded)
    current = float(complete.loc["2010-11-25", "total"])
    previous = float(complete.loc["2010-11-24", "total"])

    day = payload["day"]
    assert day["available"] is True
    assert day["current_period_start"] == "2010-11-25T00:00:00"
    assert day["previous_period_start"] == "2010-11-24T00:00:00"
    assert day["current_kwh"] == pytest.approx(current, abs=1e-6)
    assert day["previous_kwh"] == pytest.approx(previous, abs=1e-6)
    assert day["change_percent"] == pytest.approx(
        (current - previous) / previous * 100.0
    )

    # The latest week and month are incomplete in the seeded slice.
    assert payload["week"]["available"] is False
    assert payload["week"]["reason"]
    assert payload["month"]["available"] is False
    assert payload["month"]["reason"]

    historical = payload["historical_average"]
    assert historical["available"] is True
    assert historical["sample_days"] == 10
    assert historical["historical_average_kwh"] == pytest.approx(
        float(complete["total"].iloc[:-1].mean()), abs=1e-6
    )
    assert historical["change_percent"] == pytest.approx(
        (current - float(complete["total"].iloc[:-1].mean()))
        / float(complete["total"].iloc[:-1].mean())
        * 100.0
    )


@pytest.mark.requires_models
def test_comparison_actual_vs_predicted_runs_the_saved_model(
    client: TestClient,
) -> None:
    response = client.get(f"{API}/comparison")

    assert response.status_code == 200
    actual = response.json()["actual_vs_predicted"]
    assert actual["available"] is True
    assert actual["sample_hours"] == 72
    assert actual["model_name"] == "Random Forest"
    assert actual["model_version"] == "1.0.0"
    assert actual["actual_kwh"] > 0
    assert actual["predicted_kwh"] > 0
    assert actual["window_start"] == "2010-11-23T21:00:00"
    assert actual["window_end"] == "2010-11-26T20:00:00"


def test_comparison_alias_matches_the_canonical_route(client: TestClient) -> None:
    canonical = client.get(f"{API}/comparison")
    alias = client.get(f"{ALIAS}/comparison")

    assert canonical.status_code == 200
    assert alias.status_code == 200
    assert _without_generated_at(canonical.json()) == _without_generated_at(alias.json())


# ---------------------------------------------------------------------------
# Insights and recommendations
# ---------------------------------------------------------------------------


def test_insights_are_deterministic_and_evidence_backed(client: TestClient) -> None:
    first = client.get(f"{API}/insights")
    second = client.get(f"{API}/insights")

    assert first.status_code == 200
    assert "NaN" not in first.text
    payload = first.json()
    assert payload["insights"]
    assert payload["window"]["complete_days"] == 11
    assert _without_generated_at(first.json()) == _without_generated_at(second.json())

    ids = [item["id"] for item in payload["insights"]]
    assert len(ids) == len(set(ids))
    for item in payload["insights"]:
        assert item["severity"] in {"info", "positive", "warning", "critical"}
        assert item["category"] in {
            "comparison",
            "trend",
            "peak",
            "low",
            "pattern",
            "anomaly",
            "forecast",
        }
        assert item["title"]
        assert item["description"]
        assert item["period"]
        assert item["evidence"]
        for evidence in item["evidence"]:
            assert evidence["label"]
            assert evidence["value"]
        assert item["metric_value"] is None or isinstance(
            item["metric_value"], (int, float)
        )


def test_recommendations_include_reasons_and_supporting_data(
    client: TestClient,
) -> None:
    response = client.get(f"{API}/recommendations")

    assert response.status_code == 200
    assert "NaN" not in response.text
    payload = response.json()
    assert payload["recommendations"]
    ids = [item["id"] for item in payload["recommendations"]]
    assert len(ids) == len(set(ids))
    for item in payload["recommendations"]:
        assert item["priority"] in {"high", "medium", "low"}
        assert item["category"] in {
            "peak",
            "high_usage",
            "anomaly",
            "forecast",
            "pattern",
            "monitoring",
        }
        assert item["title"]
        assert item["description"]
        assert item["reason"]
        assert item["evidence"]
        assert isinstance(item["supporting_data"], dict)


def test_insights_and_recommendations_aliases_match(client: TestClient) -> None:
    for path in ("/insights", "/recommendations"):
        canonical = client.get(f"{API}{path}")
        alias = client.get(f"{ALIAS}{path}")
        assert canonical.status_code == 200
        assert alias.status_code == 200
        assert _without_generated_at(canonical.json()) == _without_generated_at(
            alias.json()
        )


# ---------------------------------------------------------------------------
# Forecast performance
# ---------------------------------------------------------------------------


@pytest.mark.requires_models
def test_forecast_performance_metrics_match_the_returned_series(
    client: TestClient,
) -> None:
    response = client.get(f"{API}/forecast-performance", params={"hours": 48})

    assert response.status_code == 200
    assert "NaN" not in response.text
    payload = response.json()
    evaluation = payload["evaluation"]
    assert evaluation["requested_hours"] == 48
    assert evaluation["evaluated_hours"] == 48
    assert evaluation["skipped_hours"] == 0
    assert payload["model"]["name"] == "Random Forest"
    assert payload["model"]["model_type"] == "RandomForestRegressor"
    assert payload["model"]["feature_count"] == 24

    metrics = payload["metrics"]
    assert metrics["n"] == 48
    assert len(payload["series"]) == 48
    mae = sum(point["absolute_error_kwh"] for point in payload["series"]) / len(
        payload["series"]
    )
    assert metrics["mae_kwh"] == pytest.approx(mae, rel=1e-9)
    assert metrics["rmse_kwh"] >= metrics["mae_kwh"]
    assert payload["series"][0]["timestamp"] == evaluation["window_start"]
    assert payload["series"][-1]["timestamp"] == evaluation["window_end"]
    assert payload["actual_total_kwh"] == pytest.approx(
        sum(point["actual_kwh"] for point in payload["series"]), abs=1e-6
    )
    assert payload["predicted_total_kwh"] == pytest.approx(
        sum(point["predicted_kwh"] for point in payload["series"]), abs=1e-6
    )


@pytest.mark.requires_models
def test_forecast_performance_reports_partial_coverage_honestly(
    client: TestClient,
) -> None:
    response = client.get(f"{API}/forecast-performance")

    assert response.status_code == 200
    evaluation = response.json()["evaluation"]
    assert evaluation["requested_hours"] == 168
    assert evaluation["evaluated_hours"] == 117
    assert evaluation["skipped_hours"] == 51


def test_forecast_performance_validates_the_window(client: TestClient) -> None:
    assert (
        client.get(f"{API}/forecast-performance", params={"hours": 23}).status_code
        == 422
    )
    assert (
        client.get(f"{API}/forecast-performance", params={"hours": 337}).status_code
        == 422
    )


@pytest.mark.requires_models
def test_forecast_performance_alias_matches_the_canonical_route(
    client: TestClient,
) -> None:
    canonical = client.get(f"{API}/forecast-performance", params={"hours": 48})
    alias = client.get(f"{ALIAS}/forecast-performance", params={"hours": 48})

    assert canonical.status_code == 200
    assert alias.status_code == 200
    assert _without_generated_at(canonical.json()) == _without_generated_at(alias.json())


# ---------------------------------------------------------------------------
# Anomaly insights
# ---------------------------------------------------------------------------


def test_anomaly_summary_is_empty_safe(client: TestClient) -> None:
    response = client.get(f"{API}/anomaly-summary")

    assert response.status_code == 200
    assert "NaN" not in response.text
    payload = response.json()
    assert payload["records_total"] == 0
    assert payload["unique_observations"] == 0
    assert payload["duplicate_records"] == 0
    assert payload["total_anomalies"] == 0
    assert payload["anomaly_rate_percent"] == 0.0
    assert payload["frequency_by_day"] == []
    assert payload["frequency_by_hour"] == []
    assert payload["latest_anomaly"] is None
    assert "not a confirmed" in payload["label_status"]


def _anomaly(
    observation_timestamp: datetime,
    energy: float,
    *,
    is_anomaly: bool,
    severity: str,
    detected_at: datetime,
) -> AnomalyRecord:
    return AnomalyRecord(
        detected_at=detected_at,
        observation_timestamp=observation_timestamp,
        energy_consumption_kwh=Decimal(str(energy)),
        anomaly_score=Decimal("-0.018904202" if is_anomaly else "0.222983405"),
        detection_method="isolation_forest",
        severity=severity,
        is_anomaly=is_anomaly,
    )


def test_anomaly_summary_collapses_repeated_detections(
    client: TestClient,
    db_session: Session,
) -> None:
    anomaly_at = datetime(2010, 11, 20, 19, 5)
    normal_at = datetime(2010, 11, 26, 21, 1)
    db_session.add_all(
        [
            _anomaly(
                anomaly_at,
                0.09,
                is_anomaly=False,
                severity="none",
                detected_at=datetime(2010, 11, 27, 9, 0),
            ),
            _anomaly(
                anomaly_at,
                0.09,
                is_anomaly=True,
                severity="low",
                detected_at=datetime(2010, 11, 27, 10, 0),
            ),
            _anomaly(
                anomaly_at,
                0.09,
                is_anomaly=True,
                severity="low",
                detected_at=datetime(2010, 11, 27, 11, 0),
            ),
            _anomaly(
                normal_at,
                0.015,
                is_anomaly=False,
                severity="none",
                detected_at=datetime(2010, 11, 27, 9, 0),
            ),
            _anomaly(
                normal_at,
                0.015,
                is_anomaly=False,
                severity="none",
                detected_at=datetime(2010, 11, 27, 12, 0),
            ),
        ]
    )
    db_session.flush()

    response = client.get(f"{API}/anomaly-summary")

    assert response.status_code == 200
    assert "NaN" not in response.text
    payload = response.json()
    assert payload["records_total"] == 5
    assert payload["unique_observations"] == 2
    assert payload["duplicate_records"] == 3
    assert payload["total_anomalies"] == 1
    assert payload["anomaly_rate_percent"] == pytest.approx(50.0)
    assert payload["severity_counts"]["low"] == 1
    assert payload["window_start"] == "2010-11-20T19:05:00"
    assert payload["window_end"] == "2010-11-26T21:01:00"
    assert payload["latest_anomaly"]["observation_timestamp"] == (
        "2010-11-20T19:05:00"
    )
    assert len(payload["frequency_by_day"]) == 7
    assert len(payload["frequency_by_hour"]) == 24
    assert len(payload["frequency_by_weekday"]) == 7
    assert len(payload["frequency_by_month"]) == 1

    historical = payload["historical_comparison"]
    assert historical["current_anomalies"] == 1
    assert historical["previous_anomalies"] == 0
    assert historical["change_percent"] is None
    assert historical["direction"] == "increase"

    alias = client.get(f"{ALIAS}/anomaly-summary")
    assert alias.status_code == 200
    assert _without_generated_at(alias.json()) == _without_generated_at(payload)


# ---------------------------------------------------------------------------
# Route registration
# ---------------------------------------------------------------------------


def test_openapi_registers_all_phase7_routes(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]

    for path in PHASE7_PATHS:
        assert f"{API}{path}" in paths
        assert f"{ALIAS}{path}" in paths
