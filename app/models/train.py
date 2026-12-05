"""Train domain models and response schemas."""

from enum import Enum
from typing import Optional, List, Dict, Any, Literal
from pydantic import BaseModel, Field


class DataFreshness(str, Enum):
    """Classification of railway telemetry data freshness."""

    LIVE = "LIVE"
    """Fresh telemetry data received recently (e.g. GPS update < 45 mins ago)."""

    ESTIMATED = "ESTIMATED"
    """Interpolated or schedule-based estimate without active GPS telemetry."""

    STALE = "STALE"
    """Data update is older than threshold (> 45 mins ago) or connection lost."""


class StationInfo(BaseModel):
    """Station milestone information."""

    station_code: str = Field(..., description="IR station code (e.g. NDLS, AGC)")
    station_name: str = Field(..., description="Official station name")
    scheduled_arrival: Optional[str] = Field(
        None, description="Scheduled arrival time (HH:MM or ISO timestamp)"
    )
    scheduled_departure: Optional[str] = Field(
        None, description="Scheduled departure time (HH:MM or ISO timestamp)"
    )
    actual_or_estimated_arrival: Optional[str] = Field(
        None, description="Actual or estimated arrival time"
    )
    actual_or_estimated_departure: Optional[str] = Field(
        None, description="Actual or estimated departure time"
    )
    platform: Optional[str] = Field(None, description="Platform number if assigned")
    delay_minutes: Optional[int] = Field(None, description="Station-specific delay in minutes")
    has_departed: Optional[bool] = Field(
        None, description="Whether the train has departed this station"
    )
    distance_from_origin_km: Optional[float] = Field(
        None, description="Cumulative distance from journey origin station in km"
    )
    halt_duration_minutes: Optional[int] = Field(
        None, description="Scheduled halt duration in minutes"
    )
    day_count: Optional[int] = Field(
        1, description="Day of journey on which train arrives at this station"
    )
    stop_number: Optional[int] = Field(
        None, description="Sequential sequence number of this halt along the route"
    )
    is_halt: bool = Field(
        True, description="True if the train has a scheduled commercial halt at this station"
    )


class LocationInfo(BaseModel):
    """Geographic coordinates and kinetic telemetry."""

    latitude: Optional[float] = Field(None, description="Latitude coordinate")
    longitude: Optional[float] = Field(None, description="Longitude coordinate")
    speed_kmh: Optional[float] = Field(None, description="Current speed in km/h")
    bearing_degrees: Optional[float] = Field(None, description="Current heading/bearing in degrees")
    segment_progress: Optional[float] = Field(
        None, description="Progress fraction along the current track segment (0.0 to 1.0)"
    )
    readable_location: Optional[str] = Field(
        None, description="Textual description of location, e.g. 'Between Agra Cantt and Mathura Jn'"
    )


class TargetStationStatus(BaseModel):
    """Specific arrival prediction and status for the user's queried station."""

    station_code: str = Field(..., description="Target station IR code (e.g. BPL, MTJ)")
    station_name: str = Field(..., description="Target station name")
    status: str = Field(
        ...,
        description="Status relative to user's station (e.g. 'Upcoming Stop', 'Next Stop', 'Halted at Station', 'Already Departed')",
    )
    scheduled_arrival: Optional[str] = Field(None, description="Scheduled arrival time")
    expected_arrival: Optional[str] = Field(
        None, description="Real-time estimated arrival time considering current delays"
    )
    scheduled_departure: Optional[str] = Field(None, description="Scheduled departure time")
    expected_departure: Optional[str] = Field(None, description="Estimated departure time")
    platform: Optional[str] = Field(None, description="Platform number expected or assigned")
    delay_minutes: int = Field(0, description="Projected delay at user's station in minutes")
    stations_remaining_count: int = Field(
        0, description="Number of scheduled intermediate halts remaining before user's station"
    )
    distance_remaining_km: Optional[float] = Field(
        None, description="Approximate track distance remaining to user's station in km"
    )
    is_next_stop: bool = Field(False, description="True if user's station is the immediate next halt")
    has_arrived: bool = Field(False, description="True if train has arrived or is currently at platform")
    has_departed: bool = Field(False, description="True if train has already passed user's station")
    voice_summary_target: str = Field(
        ..., description="Voice assistant sentence specifically tailored to caller's destination station"
    )


class JourneyOverview(BaseModel):
    """Overall summary of the train journey from source to destination."""

    origin_station_code: Optional[str] = Field(None, description="Source station code")
    origin_station_name: Optional[str] = Field(None, description="Source station name")
    destination_station_code: Optional[str] = Field(None, description="Final destination station code")
    destination_station_name: Optional[str] = Field(None, description="Final destination station name")
    total_distance_km: Optional[float] = Field(None, description="Total journey distance in km")
    total_stations_count: Optional[int] = Field(None, description="Total scheduled halts")
    completed_stations_count: Optional[int] = Field(None, description="Halts crossed so far")
    remaining_stations_count: Optional[int] = Field(None, description="Halts yet to be visited")
    journey_progress_percent: Optional[float] = Field(
        None, description="Percentage of entire journey completed (0.0 to 100.0)"
    )


class LiveTrainResponse(BaseModel):
    """Standardized live train status response with rich location and station details."""

    train_number: str = Field(..., description="Train number (e.g. '12919')")
    train_name: str = Field(..., description="Official train name (e.g. 'Malwa SF Express')")
    running_status: str = Field(
        ..., description="Human-readable operational status (e.g. 'Running - Delayed by 15 mins')"
    )
    delay_minutes: int = Field(0, description="Current delay in minutes (0 means on time)")
    is_delayed: bool = Field(False, description="True if train is delayed (>0 min)")
    current_location: Optional[LocationInfo] = Field(
        None, description="Current geographic coordinates, speed, and track context"
    )
    last_reported_station: Optional[StationInfo] = Field(
        None, description="Last station crossed, halted at, or departed"
    )
    next_station: Optional[StationInfo] = Field(
        None, description="Next upcoming halting or passing station"
    )
    expected_arrival: Optional[str] = Field(
        None, description="Expected arrival time at the next station or destination"
    )
    last_updated_timestamp: Optional[str] = Field(
        None, description="Timestamp of the latest telemetry signal or schedule update"
    )
    data_source: str = Field(
        ..., description="Source of data (e.g. 'RailRadar Telemetry', 'NTES Schedule')"
    )
    data_freshness: DataFreshness = Field(
        ..., description="Quality tag: LIVE (active telemetry), ESTIMATED (interpolated), or STALE"
    )
    voice_summary: str = Field(
        ...,
        description="Concise sentence ready for speech synthesis (TTS/Gemini Voice/Exotel telephony)",
    )
    target_station: Optional[TargetStationStatus] = Field(
        None,
        description="Detailed arrival prediction and stops remaining for the user's specific station (if requested)",
    )
    journey_overview: Optional[JourneyOverview] = Field(
        None, description="Source to destination journey metrics and overall progress"
    )
    upcoming_stations: List[StationInfo] = Field(
        default_factory=list, description="Ordered list of upcoming halts with ETAs and platforms"
    )
    all_stations: List[StationInfo] = Field(
        default_factory=list, description="Complete schedule of all route stations"
    )
    raw_data_summary: Optional[Dict[str, Any]] = Field(
        None, description="Selected raw telemetry context for debugging or agent reasoning"
    )


class TrainSearchResult(BaseModel):
    """Train lookup item returned by RailRadar search."""

    train_number: str = Field(..., description="5-digit train number")
    train_name: str = Field(..., description="Train name")
    source_code: Optional[str] = Field(None, description="Origin station code")
    source_name: Optional[str] = Field(None, description="Origin station name")
    destination_code: Optional[str] = Field(None, description="Destination station code")
    destination_name: Optional[str] = Field(None, description="Destination station name")
    run_days: List[str] = Field(default_factory=list, description="Days of week the train operates")


class StationSearchResult(BaseModel):
    """Station lookup item returned by RailRadar search."""

    station_code: str = Field(..., description="IR station code (e.g. GKP, BNRS)")
    station_name: str = Field(..., description="Official station name")
    popularity: Optional[int] = Field(None, description="Station traffic rank/popularity")


class TrainBetweenItem(BaseModel):
    """Summary of a train operating between two stations."""

    train_number: str = Field(..., description="Train number")
    train_name: str = Field(..., description="Train name")
    train_type: Optional[str] = Field(None, description="Train category/type")
    departure_time: Optional[str] = Field(None, description="Departure from origin station")
    arrival_time: Optional[str] = Field(None, description="Arrival at destination station")
    duration_minutes: Optional[int] = Field(None, description="Travel duration in minutes")
    distance_km: Optional[float] = Field(None, description="Route distance in km")
    halts_between: Optional[int] = Field(None, description="Intermediate halts count")
    run_days: List[str] = Field(default_factory=list, description="Running days")
    live_status_type: Optional[str] = Field(None, description="Live running status summary if requested")


class TrainsBetweenResponse(BaseModel):
    """List of trains operating between an origin and destination station."""

    from_station_code: str = Field(..., description="Origin station code")
    from_station_name: str = Field(..., description="Origin station name")
    to_station_code: str = Field(..., description="Destination station code")
    to_station_name: str = Field(..., description="Destination station name")
    travel_date: Optional[str] = Field(None, description="Optional journey date (YYYY-MM-DD) used for filtering")
    count: int = Field(0, description="Number of direct trains found")
    trains: List[TrainBetweenItem] = Field(default_factory=list, description="Matching trains")
    voice_summary: str = Field(..., description="Concise summary of available trains")


class ScannedTicketInfo(BaseModel):
    """Structured train/ticket fields extracted from an uploaded ticket or platform board photo."""

    is_valid_ticket_or_board: bool = Field(
        True,
        description="True ONLY if the image genuinely shows an Indian Railways ticket or railway station board with legible details; False for non-ticket/blurry/unrelated images.",
    )
    rejection_reason: Optional[str] = Field(
        None,
        description="Short reason why the image was rejected when not a valid ticket/board or missing required route/train fields.",
    )
    train_number: Optional[str] = Field(None, description="4 or 5-digit train number if clearly visible")
    train_name: Optional[str] = Field(None, description="Train name if clearly visible")
    pnr: Optional[str] = Field(None, description="Exact 10-digit PNR number if clearly visible")
    from_station: Optional[str] = Field(None, description="Origin/boarding railway station code or name if clearly visible")
    to_station: Optional[str] = Field(None, description="Destination railway station code or name if clearly visible")
    travel_date: Optional[str] = Field(None, description="Journey date in YYYY-MM-DD if clearly present")
    travel_class: Optional[str] = Field(None, description="Travel class (SL, 3A, 2A, 1A, CC, 2S)")
    coach_seat: Optional[str] = Field(None, description="Coach and seat/berth number (e.g. 'B2 / 34')")
    passenger_name: Optional[str] = Field(None, description="Primary passenger name if clearly shown")
    confidence_note: Optional[str] = Field(None, description="Brief summary of what was extracted")
    verified_by_railway: bool = Field(False, description="True when train number and stations matched official railway data")


class CoachPulseReportRequest(BaseModel):
    """Passenger-submitted live coach comfort & crowd report."""

    coach: str = Field(..., min_length=1, max_length=10, pattern=r"^[A-Za-z0-9_-]{1,10}$", description="Coach code (e.g. B2, S4, A1, GEN)")
    crowd_level: Literal["low", "medium", "packed"]
    ac_status: Literal["ok", "issue", "na"] = "ok"
    water_status: Literal["ok", "empty"] = "ok"
    note: Optional[str] = Field(None, max_length=160)


class CoachPulseCoachSummary(BaseModel):
    """Aggregated comfort metrics for one coach."""

    coach: str
    reports_count: int
    dominant_crowd: Literal["low", "medium", "packed"]
    ac_status: str
    water_status: str
    last_reported_at: str


class CoachPulseResponse(BaseModel):
    """Aggregated crowd-sourced coach comfort feed for a train."""

    train_number: str
    total_reports: int
    coaches: List[CoachPulseCoachSummary] = Field(default_factory=list)
    recent_reports: List[Dict[str, Any]] = Field(default_factory=list)
