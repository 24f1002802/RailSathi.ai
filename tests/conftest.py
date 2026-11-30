"""Pytest fixtures and mock payloads for RailSaathi tests."""

from datetime import datetime, timezone, timedelta
from typing import Any, Dict
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


def get_recent_iso_timestamp(minutes_ago: int = 5) -> str:
    """Generate ISO timestamp relative to current UTC time."""
    dt = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    return dt.strftime("%Y-%m-%dT%H:%M:%S%z")


# Sample RailRadar live payload: running on time with active GPS
MOCK_LIVE_ON_TIME_PAYLOAD: Dict[str, Any] = {
    "success": True,
    "data": {
        "trainNumber": "12919",
        "trainName": "Malwa SF Express",
        "status": "running",
        "delayMinutes": 0,
        "current_station_code": "AGC",
        "current_station_name": "Agra Cantt",
        "approaching_station_code": "MTJ",
        "approaching_station_name": "Mathura Jn",
        "latitude": 27.1767,
        "longitude": 78.0081,
        "currentLocation": {
            "speedKmh": 85.0,
            "bearingDegrees": 340.5,
            "segmentProgress": 0.65,
        },
        "stations": [
            {
                "stationCode": "AGC",
                "stationName": "Agra Cantt",
                "eta": "10:15",
                "etd": "10:20",
                "hasDeparted": True,
                "platform": "2",
            },
            {
                "stationCode": "MTJ",
                "stationName": "Mathura Jn",
                "eta": "11:05",
                "etd": "11:10",
                "hasDeparted": False,
                "platform": "1",
            },
        ],
        "updatedAt": get_recent_iso_timestamp(5),
    },
    "meta": {
        "traceId": "trace-12345",
        "timestamp": get_recent_iso_timestamp(5),
        "source": "geospatial-telemetry",
    },
}

# Sample RailRadar live payload: delayed
MOCK_DELAYED_TRAIN_PAYLOAD: Dict[str, Any] = {
    "success": True,
    "data": {
        "trainNumber": "12952",
        "trainName": "Mumbai Rajdhani Express",
        "status": "running",
        "delayMinutes": 25,
        "current_station_code": "BVI",
        "current_station_name": "Borivali",
        "approaching_station_code": "MMCT",
        "approaching_station_name": "Mumbai Central",
        "latitude": 19.2288,
        "longitude": 72.8566,
        "currentLocation": {
            "speedKmh": 62.0,
            "bearingDegrees": 180.0,
            "segmentProgress": 0.85,
        },
        "updatedAt": get_recent_iso_timestamp(8),
    },
    "meta": {
        "traceId": "trace-67890",
        "timestamp": get_recent_iso_timestamp(8),
        "source": "geospatial-telemetry",
    },
}

# Sample RailRadar payload: stale data (>45 mins ago)
MOCK_STALE_TRAIN_PAYLOAD: Dict[str, Any] = {
    "success": True,
    "data": {
        "trainNumber": "12002",
        "trainName": "Bhopal Shatabdi Express",
        "status": "running",
        "delayMinutes": 10,
        "current_station_code": "GWL",
        "current_station_name": "Gwalior Jn",
        "approaching_station_code": "DHO",
        "approaching_station_name": "Dholpur Jn",
        "latitude": 26.2183,
        "longitude": 78.1828,
        "updatedAt": get_recent_iso_timestamp(90),  # 90 minutes old
    },
    "meta": {
        "traceId": "trace-stale-1",
        "timestamp": get_recent_iso_timestamp(90),
        "source": "geospatial-telemetry",
    },
}

# Sample RailRadar payload: estimated schedule (no GPS telemetry)
MOCK_ESTIMATED_TRAIN_PAYLOAD: Dict[str, Any] = {
    "success": True,
    "data": {
        "trainNumber": "22436",
        "trainName": "Vande Bharat Express",
        "status": "running",
        "delayMinutes": 0,
        "current_station_code": "CNB",
        "current_station_name": "Kanpur Central",
        "approaching_station_code": "PRYJ",
        "approaching_station_name": "Prayagraj Jn",
        "stations": [
            {
                "stationCode": "CNB",
                "stationName": "Kanpur Central",
                "hasDeparted": True,
            },
            {
                "stationCode": "PRYJ",
                "stationName": "Prayagraj Jn",
                "hasDeparted": False,
                "scheduled_arrival": "16:30",
            },
        ],
        "updatedAt": get_recent_iso_timestamp(10),
    },
    "meta": {
        "traceId": "trace-sched-1",
        "timestamp": get_recent_iso_timestamp(10),
        "source": "ntes-schedule",
    },
}

# Minimal payload to verify handling of missing optional fields
MOCK_MINIMAL_PAYLOAD: Dict[str, Any] = {
    "data": {
        "trainNumber": "12919",
        "trainName": "Malwa SF Express",
    }
}


@pytest.fixture
def test_settings() -> Settings:
    """Fixture providing test configuration."""
    return Settings(
        RAILRADAR_API_KEY="test_mock_key",
        RAILRADAR_BASE_URL="https://api.railradar.in",
        RAILRADAR_TIMEOUT_SECONDS=5.0,
        STALE_DATA_THRESHOLD_MINUTES=45,
        ENVIRONMENT="testing",
        DEBUG=True,
    )


@pytest.fixture(autouse=True)
def reset_shared_stores():
    """Ensure cache, rate limiter, AI usage, and session stores are clean between tests."""
    from app.services.auth_service import get_auth_service
    from app.services.cache_service import get_railway_cache, get_tts_cache
    from app.services.rate_limit_service import get_rate_limiter
    from app.services.session_service import get_session_store

    get_railway_cache().clear()
    get_tts_cache().clear()
    get_rate_limiter().clear()
    get_session_store().clear_all()
    get_auth_service().clear_usage()
    yield
    get_railway_cache().clear()
    get_tts_cache().clear()
    get_rate_limiter().clear()
    get_session_store().clear_all()
    get_auth_service().clear_usage()


@pytest.fixture
def client():
    """Synchronous test client for testing FastAPI endpoints."""
    with TestClient(app) as test_client:
        yield test_client
