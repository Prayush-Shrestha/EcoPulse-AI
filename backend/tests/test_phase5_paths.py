"""Exact Phase 5 paths, analytics snapshot CRUD and OpenAPI coverage."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

PHASE4_FORECAST_TARGET_20 = 1.897491782047
PHASE4_ANOMALY_SCORE_2101 = 0.222983405


def test_health_exact_path_reports_database(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["checks"]["api"]["status"] == "ok"
    assert payload["checks"]["database"]["status"] == "ok"
    assert payload["service"] == "EcoPulse AI API"
    assert payload["environment"] == "test"


def test_consumption_history_exact_path(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    response = client.get("/api/consumption/history", params={"limit": 5})

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == seeded["rows"]
    assert payload["limit"] == 5
    assert len(payload["items"]) == 5
    timestamps = [item["timestamp"] for item in payload["items"]]
    assert timestamps == sorted(timestamps, reverse=True)


def test_analytics_exact_path_supports_snapshot_crud(
    client: TestClient,
    seeded: dict[str, Any],
) -> None:
    created = client.get("/api/analytics", params={"label": "Phase 5 test"})

    assert created.status_code == 200
    overview = created.json()
    assert overview["energy"]["total_observations"] == seeded["rows"]
    assert overview["energy"]["total_consumption_kwh"] == pytest.approx(
        seeded["total_energy_kwh"], abs=1e-4
    )

    record_id = created.headers["X-Analytics-Record-ID"]
    history = client.get("/api/analytics/history")
    assert history.status_code == 200
    history_payload = history.json()
    assert history_payload["total"] == 1
    assert history_payload["items"][0]["id"] == int(record_id)
    assert history_payload["items"][0]["label"] == "Phase 5 test"
    assert history_payload["items"][0]["forecast_count"] == 0
    assert history_payload["items"][0]["anomaly_count"] == 0

    single = client.get(f"/api/analytics/history/{record_id}")
    assert single.status_code == 200
    assert single.json()["total_observations"] == seeded["rows"]

    updated = client.patch(
        f"/api/analytics/history/{record_id}",
        json={"label": "Reviewed"},
    )
    assert updated.status_code == 200
    assert updated.json()["label"] == "Reviewed"

    deleted = client.delete(f"/api/analytics/history/{record_id}")
    assert deleted.status_code == 204
    assert client.get(f"/api/analytics/history/{record_id}").status_code == 404
    assert client.get("/api/analytics/history").json()["total"] == 0


def test_analytics_exact_path_can_skip_persistence(client: TestClient) -> None:
    response = client.get("/api/analytics", params={"save": "false"})

    assert response.status_code == 200
    assert "X-Analytics-Record-ID" not in response.headers
    assert client.get("/api/analytics/history").json()["total"] == 0


def test_analytics_snapshot_can_be_created_explicitly(client: TestClient) -> None:
    response = client.post(
        "/api/analytics/history",
        json={"label": "Explicit snapshot"},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["label"] == "Explicit snapshot"
    assert payload["total_observations"] > 0
    assert client.get("/api/analytics/history").json()["total"] == 1


@pytest.mark.requires_models
def test_forecast_exact_path_and_history(client: TestClient) -> None:
    created = client.post(
        "/api/forecast",
        json={"horizon_hours": 1, "base_timestamp": "2010-11-26T19:00:00"},
    )

    assert created.status_code == 201
    payload = created.json()
    assert payload["model_name"] == "Random Forest"
    assert payload["items"][0]["forecast_timestamp"] == "2010-11-26T20:00:00"
    assert payload["items"][0]["predicted_energy_kwh"] == pytest.approx(
        PHASE4_FORECAST_TARGET_20, abs=1e-5
    )

    history = client.get("/api/forecast/history", params={"limit": 10})
    assert history.status_code == 200
    history_payload = history.json()
    assert history_payload["total"] == 1
    assert history_payload["items"][0]["forecast_timestamp"] == "2010-11-26T20:00:00"


@pytest.mark.requires_models
def test_anomaly_exact_path_and_history(client: TestClient) -> None:
    created = client.post(
        "/api/anomaly/detect",
        json={"observation_timestamp": "2010-11-26T21:01:00"},
    )

    assert created.status_code == 201
    payload = created.json()
    assert payload["detection_method"] == "isolation_forest"
    assert payload["anomaly_score"] == pytest.approx(
        PHASE4_ANOMALY_SCORE_2101, abs=1e-5
    )
    assert payload["is_anomaly"] is False

    history = client.get("/api/anomaly/history", params={"limit": 10})
    assert history.status_code == 200
    history_payload = history.json()
    assert history_payload["total"] == 1
    assert history_payload["items"][0]["observation_timestamp"] == "2010-11-26T21:01:00"


def test_exact_paths_validate_input(client: TestClient) -> None:
    forecast = client.post("/api/forecast", json={"horizon_hours": 3})
    assert forecast.status_code == 422
    assert forecast.json()["error"]["code"] == "validation_error"

    consumption = client.get(
        "/api/consumption/history",
        params={"start": "2010-11-26T00:00:00+00:00"},
    )
    assert consumption.status_code == 422
    assert "naive local civil timestamp" in consumption.json()["error"]["details"][0][
        "message"
    ]


def test_exact_paths_are_in_openapi_and_docs(client: TestClient) -> None:
    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    paths = openapi.json()["paths"]
    for path in (
        "/health",
        "/api/forecast",
        "/api/forecast/history",
        "/api/anomaly/detect",
        "/api/anomaly/history",
        "/api/analytics",
        "/api/consumption/history",
    ):
        assert path in paths

    docs = client.get("/docs")
    assert docs.status_code == 200
    assert "swagger" in docs.text.lower()
