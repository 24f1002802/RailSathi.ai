"""Unit tests for RailwayService internal business logic."""

from datetime import datetime, timezone, timedelta
import pytest

from app.models.train import DataFreshness, StationInfo
from app.services.railway_service import (
    InvalidTrainNumberError,
    RailwayService,
)


def test_validate_train_number_valid(test_settings):
    """Test validation passes for valid 4 and 5 digit train numbers."""
    service = RailwayService(settings=test_settings)

    assert service.validate_train_number("12919") == "12919"
    assert service.validate_train_number("  12919  ") == "12919"
    assert service.validate_train_number("12002") == "12002"
    assert service.validate_train_number("1234") == "1234"


def test_validate_train_number_invalid(test_settings):
    """Test validation raises InvalidTrainNumberError for invalid train numbers."""
    service = RailwayService(settings=test_settings)

    with pytest.raises(InvalidTrainNumberError):
        service.validate_train_number("ABC12")

    with pytest.raises(InvalidTrainNumberError):
        service.validate_train_number("12")

    with pytest.raises(InvalidTrainNumberError):
        service.validate_train_number("123456")

    with pytest.raises(InvalidTrainNumberError):
        service.validate_train_number("")

    with pytest.raises(InvalidTrainNumberError):
        service.validate_train_number("12 919")


def test_format_running_status(test_settings):
    """Test running status formatting based on delay and flags."""
    service = RailwayService(settings=test_settings)

    assert service._format_running_status("running", 0) == "Running on Time"
    assert service._format_running_status("running", 15) == "Running - Delayed by 15 mins"
    assert service._format_running_status("running", 1) == "Running - Delayed by 1 min"
    assert service._format_running_status("running", -5) == "Running - Ahead of Schedule by 5 mins"
    assert service._format_running_status("train arrived", 0) == "Arrived at Destination"
    assert service._format_running_status("not started", 0) == "Not Started Yet"
    assert service._format_running_status("cancelled", 0) == "Cancelled"


def test_calculate_freshness_live(test_settings):
    """Test freshness is LIVE when telemetry is fresh and GPS is available."""
    service = RailwayService(settings=test_settings)
    now_iso = (datetime.now(timezone.utc) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

    freshness, _ = service._calculate_freshness(
        now_iso,
        {"currentLocation": {"latitude": 28.6, "longitude": 77.2}},
        {"source": "geospatial-telemetry"},
    )
    assert freshness == DataFreshness.LIVE


def test_calculate_freshness_stale(test_settings):
    """Test freshness is STALE when timestamp is older than threshold."""
    service = RailwayService(settings=test_settings)
    old_iso = (datetime.now(timezone.utc) - timedelta(minutes=60)).strftime("%Y-%m-%dT%H:%M:%SZ")

    freshness, _ = service._calculate_freshness(
        old_iso,
        {"currentLocation": {"latitude": 28.6, "longitude": 77.2}},
        {"source": "geospatial-telemetry"},
    )
    assert freshness == DataFreshness.STALE


def test_calculate_freshness_estimated(test_settings):
    """Test freshness is ESTIMATED when telemetry lacks GPS or is schedule-based."""
    service = RailwayService(settings=test_settings)
    recent_iso = (datetime.now(timezone.utc) - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")

    freshness, _ = service._calculate_freshness(
        recent_iso,
        {},
        {"source": "ntes-schedule"},
    )
    assert freshness == DataFreshness.ESTIMATED


def test_generate_voice_summary(test_settings):
    """Test voice summary sentence creation."""
    service = RailwayService(settings=test_settings)

    last_station = StationInfo(station_code="AGC", station_name="Agra Cantt")
    next_station = StationInfo(station_code="MTJ", station_name="Mathura Jn")

    # On-time train
    summary_on_time = service._generate_voice_summary(
        train_number="12919",
        train_name="Malwa SF Express",
        delay_minutes=0,
        running_status="Running on Time",
        current_location=None,
        last_station=last_station,
        next_station=next_station,
        expected_arrival="11:15",
        target_station=None,
        journey_overview=None,
        freshness=DataFreshness.LIVE,
    )
    assert "running on time" in summary_on_time
    assert "Agra Cantt" in summary_on_time
    assert "Mathura Jn" in summary_on_time
    assert "updated over 45 minutes ago" not in summary_on_time

    # Delayed train with stale data
    summary_stale = service._generate_voice_summary(
        train_number="12919",
        train_name="Malwa SF Express",
        delay_minutes=30,
        running_status="Running - Delayed by 30 mins",
        current_location=None,
        last_station=last_station,
        next_station=next_station,
        expected_arrival="11:45",
        target_station=None,
        journey_overview=None,
        freshness=DataFreshness.STALE,
    )
    assert "30 minutes late" in summary_stale
    assert "updated over 45 minutes ago" in summary_stale


def test_resolve_target_station(test_settings):
    """Test resolution of user's station with remaining stops and ETA calculation."""
    service = RailwayService(settings=test_settings)
    stations = [
        StationInfo(station_code="NDLS", station_name="New Delhi", has_departed=True, stop_number=1, distance_from_origin_km=0),
        StationInfo(station_code="AGC", station_name="Agra Cantt", has_departed=True, stop_number=2, distance_from_origin_km=195),
        StationInfo(station_code="MTJ", station_name="Mathura Jn", has_departed=False, stop_number=3, actual_or_estimated_arrival="11:05", platform="1", distance_from_origin_km=249),
        StationInfo(station_code="BPL", station_name="Bhopal Jn", has_departed=False, stop_number=4, actual_or_estimated_arrival="17:30", platform="2", distance_from_origin_km=703),
    ]
    last = stations[1]  # AGC
    nxt = stations[2]   # MTJ

    # Target station further ahead: Bhopal
    bpl = service._resolve_target_station("BPL", stations, last, nxt, 15, "12919", "Malwa Express")
    assert bpl is not None
    assert bpl.station_code == "BPL"
    assert bpl.is_next_stop is False
    assert bpl.stations_remaining_count == 1  # MTJ is remaining before BPL
    assert bpl.expected_arrival == "17:30"
    assert "reach your station, Bhopal" in bpl.voice_summary_target

    # Target station immediate next: Mathura
    mtj = service._resolve_target_station("Mathura", stations, last, nxt, 15, "12919", "Malwa Express")
    assert mtj is not None
    assert mtj.is_next_stop is True
    assert mtj.stations_remaining_count == 0
    assert "approaching your station" in mtj.voice_summary_target.lower()


def test_get_simulated_scenario_valid(test_settings):
    """Test get_simulated_scenario returns valid LiveTrainResponse for all scenarios."""
    service = RailwayService(settings=test_settings)

    ontime = service.get_simulated_scenario("on-time")
    assert ontime.train_number == "12919"
    assert ontime.delay_minutes == 0
    assert ontime.data_freshness == DataFreshness.LIVE

    delayed = service.get_simulated_scenario("delayed")
    assert delayed.train_number == "12952"
    assert delayed.delay_minutes == 25
    assert delayed.data_freshness == DataFreshness.LIVE

    stale = service.get_simulated_scenario("stale")
    assert stale.train_number == "12002"
    assert stale.data_freshness == DataFreshness.STALE

    estimated = service.get_simulated_scenario("estimated")
    assert estimated.train_number == "22436"
    assert estimated.data_freshness == DataFreshness.ESTIMATED


def test_get_simulated_scenario_invalid(test_settings):
    """Test get_simulated_scenario raises RailwayServiceError for unknown scenario."""
    from app.services.railway_service import RailwayServiceError

    service = RailwayService(settings=test_settings)
    with pytest.raises(RailwayServiceError):
        service.get_simulated_scenario("unknown-scenario")
