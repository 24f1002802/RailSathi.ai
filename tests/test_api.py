"""Integration and API endpoint tests for RailSaathi."""

from unittest.mock import AsyncMock, patch
import httpx
from fastapi.testclient import TestClient

from tests.conftest import (
    MOCK_DELAYED_TRAIN_PAYLOAD,
    MOCK_ESTIMATED_TRAIN_PAYLOAD,
    MOCK_LIVE_ON_TIME_PAYLOAD,
    MOCK_MINIMAL_PAYLOAD,
    MOCK_STALE_TRAIN_PAYLOAD,
    get_recent_iso_timestamp,
)


def test_welcome_endpoint(client: TestClient):
    """Test GET / returns welcome status, docs link, and UI link."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "RailSaathi"
    assert data["status"] == "operational"
    assert "version" in data
    assert data["docs_url"] == "/docs"
    assert data["ui_url"] == "/ui"
    assert "RailSaathi" in data["message"]


def test_ui_endpoint(client: TestClient):
    """Test GET /ui serves the HTML voice testing interface."""
    response = client.get("/ui")
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")
    assert "RailSaathi" in response.text
    assert "SpeechSynthesis" in response.text or "voice" in response.text.lower()


def test_simulate_scenarios(client: TestClient):
    """Test GET /api/trains/simulate/{scenario} returns pre-configured telemetry."""
    # Test on-time
    res_ontime = client.get("/api/trains/simulate/on-time")
    assert res_ontime.status_code == 200
    assert res_ontime.json()["delay_minutes"] == 0
    assert res_ontime.json()["data_freshness"] == "LIVE"

    # Test delayed
    res_delayed = client.get("/api/trains/simulate/delayed")
    assert res_delayed.status_code == 200
    assert res_delayed.json()["delay_minutes"] == 25
    assert res_delayed.json()["data_freshness"] == "LIVE"

    # Test stale
    res_stale = client.get("/api/trains/simulate/stale")
    assert res_stale.status_code == 200
    assert res_stale.json()["data_freshness"] == "STALE"

    # Test estimated
    res_est = client.get("/api/trains/simulate/estimated")
    assert res_est.status_code == 200
    assert res_est.json()["data_freshness"] == "ESTIMATED"


def test_simulate_with_target_station(client: TestClient):
    """Test querying a specific target station predicts arrival time and remaining stops."""
    # Query Bhopal (BPL) on Train 12919
    res = client.get("/api/trains/simulate/on-time?station=BPL")
    assert res.status_code == 200
    body = res.json()

    assert body["target_station"] is not None
    target = body["target_station"]
    assert target["station_code"] == "BPL"
    assert "Bhopal" in target["station_name"]
    assert target["is_next_stop"] is False
    assert target["stations_remaining_count"] > 0
    assert target["expected_arrival"] == "17:30"
    assert "reach your station, Bhopal" in target["voice_summary_target"]

    # Voice summary should address caller's destination
    assert "Bhopal" in body["voice_summary"]


def test_simulate_with_target_station_next_stop(client: TestClient):
    """Test querying immediate upcoming station identifies it as next stop with 0 halts between."""
    res = client.get("/api/trains/simulate/on-time?station=MTJ")
    assert res.status_code == 200
    body = res.json()

    assert body["target_station"] is not None
    target = body["target_station"]
    assert target["station_code"] == "MTJ"
    assert target["is_next_stop"] is True
    assert target["stations_remaining_count"] == 0
    assert "approaching your station" in target["voice_summary_target"].lower()


def test_simulate_target_station_not_on_route(client: TestClient):
    """Test querying a station not on the train's route returns informative notice."""
    res = client.get("/api/trains/simulate/on-time?station=PUNE")
    assert res.status_code == 200
    body = res.json()

    assert body["target_station"] is not None
    target = body["target_station"]
    assert target["status"] == "Not on Route"
    assert "does not have a scheduled stop" in target["voice_summary_target"]


def test_health_check_endpoint(client: TestClient):
    """Test GET /health returns service health status."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "RailSaathi"
    assert "status" in data
    assert "railradar_configured" in data
    assert "timestamp" in data


def test_live_train_success_on_time(client: TestClient):
    """Test GET /api/trains/{train_number}/live with live on-time train."""
    mock_response = httpx.Response(
        status_code=200,
        json=MOCK_LIVE_ON_TIME_PAYLOAD,
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12919/live"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response

        response = client.get("/api/trains/12919/live")
        assert response.status_code == 200
        body = response.json()

        assert body["train_number"] == "12919"
        assert body["train_name"] == "Malwa SF Express"
        assert body["delay_minutes"] == 0
        assert body["is_delayed"] is False
        assert body["running_status"] == "Running on Time"
        assert body["data_freshness"] == "LIVE"
        assert "RailRadar" in body["data_source"]

        # Check location details
        assert body["current_location"] is not None
        assert body["current_location"]["latitude"] == 27.1767
        assert body["current_location"]["longitude"] == 78.0081
        assert body["current_location"]["speed_kmh"] == 85.0

        # Check station milestones
        assert body["last_reported_station"]["station_code"] == "AGC"
        assert body["next_station"]["station_code"] == "MTJ"

        # Check voice summary
        assert "running on time" in body["voice_summary"].lower()
        assert "Agra Cantt" in body["voice_summary"]
        assert "Mathura Jn" in body["voice_summary"]


def test_live_train_delayed(client: TestClient):
    """Test GET /api/trains/{train_number}/live with delayed train."""
    mock_response = httpx.Response(
        status_code=200,
        json=MOCK_DELAYED_TRAIN_PAYLOAD,
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12952/live"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response

        response = client.get("/api/trains/12952/live")
        assert response.status_code == 200
        body = response.json()

        assert body["train_number"] == "12952"
        assert body["delay_minutes"] == 25
        assert body["is_delayed"] is True
        assert "Delayed by 25 mins" in body["running_status"]
        assert "25 minutes late" in body["voice_summary"]


def test_live_train_stale_data(client: TestClient):
    """Test that data older than threshold is categorized as STALE with advisory in voice summary."""
    mock_response = httpx.Response(
        status_code=200,
        json=MOCK_STALE_TRAIN_PAYLOAD,
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12002/live"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response

        response = client.get("/api/trains/12002/live")
        assert response.status_code == 200
        body = response.json()

        assert body["data_freshness"] == "STALE"
        assert "updated over 45 minutes ago" in body["voice_summary"]


def test_live_train_estimated_data(client: TestClient):
    """Test schedule/interpolated data without GPS is categorized as ESTIMATED."""
    mock_response = httpx.Response(
        status_code=200,
        json=MOCK_ESTIMATED_TRAIN_PAYLOAD,
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/22436/live"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response

        response = client.get("/api/trains/22436/live")
        assert response.status_code == 200
        body = response.json()

        assert body["data_freshness"] == "ESTIMATED"
        assert body["current_location"] is None


def test_live_train_minimal_fields(client: TestClient):
    """Test handling of payload with minimal fields without crashing."""
    mock_response = httpx.Response(
        status_code=200,
        json=MOCK_MINIMAL_PAYLOAD,
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12919/live"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response

        response = client.get("/api/trains/12919/live")
        assert response.status_code == 200
        body = response.json()

        assert body["train_number"] == "12919"
        assert body["delay_minutes"] == 0
        assert body["current_location"] is None
        assert body["last_reported_station"] is None
        assert body["next_station"] is None


def test_invalid_train_number_non_digits(client: TestClient):
    """Test validation fails for alphabetic or malformed train numbers."""
    response = client.get("/api/trains/ABCDE/live")
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == "INVALID_TRAIN_NUMBER"
    assert "Invalid train number" in body["error"]


def test_invalid_train_number_wrong_length(client: TestClient):
    """Test validation fails for train numbers that are too short or too long."""
    response_short = client.get("/api/trains/12/live")
    assert response_short.status_code == 400
    assert response_short.json()["code"] == "INVALID_TRAIN_NUMBER"

    response_long = client.get("/api/trains/1234567/live")
    assert response_long.status_code == 400
    assert response_long.json()["code"] == "INVALID_TRAIN_NUMBER"


def test_train_not_found(client: TestClient):
    """Test RailRadar 404 response returns clean 404 TRAIN_NOT_FOUND error."""
    mock_response = httpx.Response(
        status_code=404,
        json={"success": False, "error": {"message": "Train not found"}},
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/99999/live"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response

        response = client.get("/api/trains/99999/live")
        assert response.status_code == 404
        body = response.json()
        assert body["code"] == "TRAIN_NOT_FOUND"


def test_rate_limit_exceeded(client: TestClient):
    """Test RailRadar 429 response maps to 429 RATE_LIMIT_EXCEEDED with Retry-After header."""
    mock_response = httpx.Response(
        status_code=429,
        headers={"Retry-After": "30"},
        json={"success": False, "message": "Rate limit exceeded"},
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12919/live"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response

        response = client.get("/api/trains/12919/live")
        assert response.status_code == 429
        assert response.headers.get("retry-after") == "30"
        body = response.json()
        assert body["code"] == "RATE_LIMIT_EXCEEDED"


def test_monthly_quota_rate_limit_message_and_stale_fallback(client: TestClient):
    """Verify monthly quota details surface clearly and stale cache serves as 429 fallback when present."""
    quota_response = httpx.Response(
        status_code=429,
        headers={"X-RateLimit-Limit-Month": "100", "X-RateLimit-Remaining-Month": "0"},
        json={"success": False, "error": {"code": "TOO_MANY_REQUESTS", "message": "Monthly quota exceeded. Maximum 100 requests per month."}},
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12919/live"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=quota_response):
        res_cold = client.get("/api/trains/12919/live")
        assert res_cold.status_code == 429
        assert "Monthly quota exceeded" in res_cold.json()["error"]
        assert "RAILRADAR_API_KEY" in res_cold.json()["error"]

    # Seed stale cache, expire fresh TTL, and verify 429 falls back cleanly to stale cached payload
    from app.services.cache_service import get_railway_cache
    cache = get_railway_cache()
    cache.set("live:12919", MOCK_LIVE_ON_TIME_PAYLOAD, ttl_seconds=60)
    cache._store["live:12919"].expires_at = 0.0

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=quota_response):
        res_warm = client.get("/api/trains/12919/live")
        assert res_warm.status_code == 200
        assert res_warm.json()["train_number"] == "12919"
        assert res_warm.json()["raw_data_summary"]["cache_hit"] is True


def test_upstream_auth_failure(client: TestClient):
    """Test RailRadar 401 returns 502 with AUTHENTICATION_FAILED."""
    mock_response = httpx.Response(
        status_code=401,
        json={"error": "Unauthorized"},
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12919/live"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response

        response = client.get("/api/trains/12919/live")
        assert response.status_code == 502
        body = response.json()
        assert body["code"] == "AUTHENTICATION_FAILED"


def test_upstream_timeout(client: TestClient):
    """Test request timeout maps to 504 UPSTREAM_TIMEOUT."""
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.side_effect = httpx.TimeoutException("Connection timed out")

        response = client.get("/api/trains/12919/live")
        assert response.status_code == 504
        body = response.json()
        assert body["code"] == "UPSTREAM_TIMEOUT"


def test_upstream_500_error(client: TestClient):
    """Test RailRadar 500 error maps to 502 UPSTREAM_API_ERROR."""
    mock_response = httpx.Response(
        status_code=500,
        text="Internal Server Error",
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12919/live"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response

        response = client.get("/api/trains/12919/live")
        assert response.status_code == 502
        body = response.json()
        assert body["code"] == "UPSTREAM_API_ERROR"


def test_real_railradar_route_schema_15103(client: TestClient):
    """Test parsing real RailRadar v1 schema with 'route', 'isHalt', 'nextHalt', and 'not-started' status."""
    real_payload = {
        "success": True,
        "data": {
            "trainNumber": "15103",
            "trainName": "Banaras InterCity Express",
            "lastUpdatedAt": get_recent_iso_timestamp(5),
            "status": "not-started",
            "trackingMode": "none",
            "delayMinutes": 0,
            "currentLocation": {
                "stationCode": "GKP",
                "stationName": "Gorakhpur Jn",
                "status": "at-station",
                "distanceFromOriginKm": 0,
                "speedKmh": 0,
            },
            "nextHalt": {
                "stationCode": "CC",
                "stationName": "Chauri Chaura",
                "sequence": 5,
                "distance": 24.3,
            },
            "route": [
                {
                    "sequence": 1,
                    "stationCode": "GKP",
                    "stationName": "Gorakhpur Jn",
                    "isHalt": True,
                    "status": "at-station",
                    "scheduledDeparture": "2026-11-27T16:15:00+05:30",
                    "platform": "6",
                    "distance": 0,
                },
                {
                    "sequence": 2,
                    "stationCode": "GKC",
                    "stationName": "Gorakhpur Cantt",
                    "isHalt": False,
                    "status": "upcoming",
                    "scheduledArrival": "2026-11-27T16:20:00+05:30",
                    "distance": 3.7,
                },
                {
                    "sequence": 5,
                    "stationCode": "CC",
                    "stationName": "Chauri Chaura",
                    "isHalt": True,
                    "status": "upcoming",
                    "scheduledArrival": "2026-11-27T16:48:00+05:30",
                    "platform": "1",
                    "distance": 24.3,
                },
                {
                    "sequence": 37,
                    "stationCode": "BNRS",
                    "stationName": "Banaras",
                    "isHalt": True,
                    "status": "upcoming",
                    "scheduledArrival": "2026-11-27T22:00:00+05:30",
                    "platform": "3",
                    "distance": 234.5,
                },
            ],
        },
        "meta": {"source": "hybrid", "traceId": "test-15103"},
    }

    mock_response = httpx.Response(
        status_code=200,
        json=real_payload,
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/15103/live"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_response

        response = client.get("/api/trains/15103/live?station=BNRS")
        assert response.status_code == 200
        body = response.json()

        assert body["train_number"] == "15103"
        assert body["running_status"] == "Not Started Yet"
        assert body["data_freshness"] == "ESTIMATED"
        assert body["last_reported_station"]["station_code"] == "GKP"
        assert body["next_station"]["station_code"] == "CC"
        # Non-halting GKC should be excluded from all_stations
        assert len(body["all_stations"]) == 3
        assert body["target_station"]["station_code"] == "BNRS"
        assert body["target_station"]["expected_arrival"] == "22:00"
        assert body["target_station"]["platform"] == "3"
        assert body["target_station"]["stations_remaining_count"] == 1
        assert "has not started yet" in body["voice_summary"].lower()
