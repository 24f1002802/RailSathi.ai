"""Railway service for interacting with RailRadar API and processing live train data."""

import asyncio
import logging
import re
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.config import Settings, get_settings
from app.models.train import (
    DataFreshness,
    JourneyOverview,
    LiveTrainResponse,
    LocationInfo,
    StationInfo,
    StationSearchResult,
    TargetStationStatus,
    TrainBetweenItem,
    TrainsBetweenResponse,
    TrainSearchResult,
)
from app.services.cache_service import TTLCache

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Exception Hierarchy
# ---------------------------------------------------------------------------

class RailwayServiceError(Exception):
    """Base exception for Railway service errors."""

    def __init__(self, message: str, code: str = "RAILWAY_SERVICE_ERROR"):
        super().__init__(message)
        self.message = message
        self.code = code


class InvalidTrainNumberError(RailwayServiceError):
    """Raised when train number format is invalid."""

    def __init__(self, message: str = "Invalid train number. Must be a 4 or 5 digit number."):
        super().__init__(message, code="INVALID_TRAIN_NUMBER")


class TrainNotFoundError(RailwayServiceError):
    """Raised when train cannot be found or has no active running schedule."""

    def __init__(self, message: str = "Train not found or no live schedule available."):
        super().__init__(message, code="TRAIN_NOT_FOUND")


class AuthenticationError(RailwayServiceError):
    """Raised when RailRadar credentials are missing or invalid."""

    def __init__(self, message: str = "RailRadar API authentication failed. Verify API key."):
        super().__init__(message, code="AUTHENTICATION_FAILED")


class RateLimitExceededError(RailwayServiceError):
    """Raised when upstream API rate limits are hit."""

    def __init__(
        self,
        message: str = "RailRadar API rate limit exceeded.",
        retry_after: Optional[int] = None,
    ):
        super().__init__(message, code="RATE_LIMIT_EXCEEDED")
        self.retry_after = retry_after


class UpstreamTimeoutError(RailwayServiceError):
    """Raised when connection to RailRadar times out."""

    def __init__(self, message: str = "Request to RailRadar API timed out."):
        super().__init__(message, code="UPSTREAM_TIMEOUT")


class UpstreamAPIError(RailwayServiceError):
    """Raised when upstream RailRadar returns 5xx or bad format."""

    def __init__(self, message: str = "Upstream Railway API returned an unexpected error."):
        super().__init__(message, code="UPSTREAM_API_ERROR")


# ---------------------------------------------------------------------------
# Railway Service Implementation
# ---------------------------------------------------------------------------

class RailwayService:
    """Async service to query, normalize, and enrich live Indian Railway data via RailRadar."""

    TRAIN_NUMBER_PATTERN = re.compile(r"^\d{4,5}$")

    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Optional[httpx.AsyncClient] = None,
        cache: Optional[TTLCache] = None,
    ):
        self.settings = settings or get_settings()
        self.client = client
        self.cache = cache
        self.base_url = self.settings.RAILRADAR_BASE_URL.rstrip("/")
        self.api_key = self.settings.RAILRADAR_API_KEY
        self.timeout = self.settings.RAILRADAR_TIMEOUT_SECONDS
        self.stale_threshold_minutes = self.settings.STALE_DATA_THRESHOLD_MINUTES

    def validate_train_number(self, train_number: str) -> str:
        """Validate and clean train number.

        Args:
            train_number: The raw train number string.

        Returns:
            Normalized 4-5 digit train number.

        Raises:
            InvalidTrainNumberError: If train number does not match expected format.
        """
        cleaned = train_number.strip()
        if not self.TRAIN_NUMBER_PATTERN.match(cleaned):
            raise InvalidTrainNumberError(
                f"Invalid train number '{train_number}'. Indian Railways train numbers must be 4 or 5 digits."
            )
        return cleaned

    @staticmethod
    def _build_rate_limit_error(response: httpx.Response) -> RateLimitExceededError:
        """Extract RailRadar quota/rate-limit headers and error details into RateLimitExceededError."""
        retry_after_header = response.headers.get("Retry-After")
        retry_after = int(retry_after_header) if retry_after_header and retry_after_header.isdigit() else None
        remaining_month = response.headers.get("X-RateLimit-Remaining-Month")
        limit_month = response.headers.get("X-RateLimit-Limit-Month")

        upstream_msg = ""
        try:
            err_json = response.json()
            if isinstance(err_json, dict):
                err_obj = err_json.get("error")
                if isinstance(err_obj, dict) and err_obj.get("message"):
                    upstream_msg = str(err_obj["message"]).strip()
                elif err_json.get("message"):
                    upstream_msg = str(err_json["message"]).strip()
        except Exception:
            upstream_msg = ""

        if remaining_month == "0" or "month" in upstream_msg.lower() or "quota" in upstream_msg.lower():
            quota_label = f" ({limit_month}/month)" if limit_month else ""
            detail = upstream_msg or f"Monthly RailRadar API quota{quota_label} exceeded."
            message = f"{detail} Update or upgrade RAILRADAR_API_KEY in .env."
        elif upstream_msg and "rate limit" not in upstream_msg.lower():
            message = f"RailRadar API rate limit exceeded: {upstream_msg}"
        else:
            message = "RailRadar API request rate limit exceeded. Please try again shortly."

        return RateLimitExceededError(message, retry_after=retry_after)

    async def _request_json(
        self,
        url: str,
        params: Optional[Dict[str, Any]] = None,
        cache_key: Optional[str] = None,
        cache_ttl: Optional[int] = None,
        not_found_message: str = "Requested railway resource not found.",
    ) -> Tuple[Dict[str, Any], bool]:
        """Shared async GET helper with TTL caching and unified RailRadar error handling."""
        if cache_key and self.cache is not None:
            cached_payload = self.cache.get(cache_key)
            if cached_payload is not None:
                logger.info("Cache hit for %s", cache_key)
                return cached_payload, True

        async def _fetch_and_cache() -> Dict[str, Any]:
            headers = {
                "Accept": "application/json",
                "User-Agent": f"{self.settings.APP_NAME}/{self.settings.APP_VERSION}",
            }
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"

            try:
                if self.client is not None:
                    response = await self.client.get(url, params=params, headers=headers, timeout=self.timeout)
                else:
                    async with httpx.AsyncClient() as client:
                        response = await client.get(url, params=params, headers=headers, timeout=self.timeout)
            except httpx.TimeoutException as exc:
                logger.error("Timeout contacting RailRadar (%s): %s", url, exc)
                raise UpstreamTimeoutError("RailRadar API timed out while fetching railway information.") from exc
            except httpx.RequestError as exc:
                logger.error("Network error contacting RailRadar (%s): %s", url, exc)
                raise UpstreamAPIError(
                    f"Network communication failure while contacting RailRadar API: {str(exc)}"
                ) from exc

            status = response.status_code
            if status == 200:
                try:
                    payload = response.json()
                except Exception as exc:
                    raise UpstreamAPIError("Invalid JSON returned by upstream Railway API.") from exc
                if cache_key and self.cache is not None and payload.get("success") is not False:
                    self.cache.set(cache_key, payload, ttl_seconds=cache_ttl)
                return payload
            elif status == 400:
                raise InvalidTrainNumberError(f"RailRadar rejected request parameters: {response.text}")
            elif status in (401, 403):
                raise AuthenticationError(
                    "RailRadar API authentication failed. Please configure a valid RAILRADAR_API_KEY in .env."
                )
            elif status == 404:
                raise TrainNotFoundError(not_found_message)
            elif status == 429:
                raise self._build_rate_limit_error(response)
            elif status >= 500:
                raise UpstreamAPIError(f"RailRadar upstream service unavailable (HTTP {status}).")
            else:
                raise UpstreamAPIError(f"Unexpected response HTTP {status} from RailRadar API.")

        try:
            if cache_key and self.cache is not None and hasattr(self.cache, "coalesce"):
                payload = await self.cache.coalesce(cache_key, _fetch_and_cache)
            else:
                payload = await _fetch_and_cache()
            return payload, False
        except (RateLimitExceededError, UpstreamAPIError, UpstreamTimeoutError) as exc:
            if cache_key and self.cache is not None and hasattr(self.cache, "get_stale"):
                stale_payload = self.cache.get_stale(cache_key)
                if stale_payload is not None:
                    logger.warning(
                        "Serving stale cached RailRadar payload for %s after upstream error: %s",
                        cache_key,
                        exc.message,
                    )
                    return stale_payload, True
            raise

    _WEEKDAY_ABBR = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
    _WEEKDAY_FULL = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

    @classmethod
    def _parse_travel_date(cls, date_str: Optional[str]) -> Optional[Tuple[str, int]]:
        """Validate YYYY-MM-DD and return (normalized_iso_date, weekday_0_mon_to_6_sun)."""
        if not date_str or not date_str.strip():
            return None
        cleaned = date_str.strip()
        try:
            parsed = datetime.strptime(cleaned, "%Y-%m-%d").date()
        except ValueError as exc:
            raise InvalidTrainNumberError(
                f"Invalid date '{cleaned}'. Please use YYYY-MM-DD format (e.g. 2026-12-01)."
            ) from exc
        return parsed.isoformat(), parsed.weekday()

    @classmethod
    def _matches_weekday(cls, run_days: List[str], weekday_idx: int) -> bool:
        """Return True if a train's `run_days` includes `weekday_idx` (0=Mon..6=Sun), or if schedule is unspecified."""
        if not run_days:
            return True
        abbr = cls._WEEKDAY_ABBR[weekday_idx]
        full = cls._WEEKDAY_FULL[weekday_idx]
        normalized = [str(d).strip().lower() for d in run_days if d is not None]
        if any(d in ("daily", "all", "all days", "everyday", "all_days") for d in normalized):
            return True
        if any(d == abbr or d == full or d.startswith(abbr) for d in normalized):
            return True
        # Handle positional 7-char/7-element flag lists like ["Y","N",...] or ["1","0",...]
        if len(run_days) == 7 and all(str(d).strip().upper() in ("Y", "N", "1", "0", "TRUE", "FALSE") for d in run_days):
            flag = str(run_days[weekday_idx]).strip().upper()
            return flag in ("Y", "1", "TRUE")
        return False

    async def search_trains(
        self,
        query: str,
        limit: int = 5,
        date: Optional[str] = None,
    ) -> List[TrainSearchResult]:
        """Search Indian Railways trains by name or partial number via RailRadar lookup."""
        cleaned = query.strip()
        if not cleaned:
            return []

        parsed_date = self._parse_travel_date(date)

        url = f"{self.base_url}/v1/lookup/search/trains"
        payload, _ = await self._request_json(
            url,
            params={"q": cleaned, "limit": limit},
            cache_key=f"search:trains:{cleaned.lower()}:{limit}",
            cache_ttl=1800,
        )
        items = payload.get("data") or []
        results: List[TrainSearchResult] = []
        for item in items:
            if not isinstance(item, dict) or not item.get("number"):
                continue
            run_days = item.get("runDays") or []
            if parsed_date is not None and not self._matches_weekday(run_days, parsed_date[1]):
                continue
            results.append(
                TrainSearchResult(
                    train_number=str(item["number"]),
                    train_name=str(item.get("name") or f"Train {item['number']}"),
                    source_code=item.get("source"),
                    source_name=item.get("sourceName"),
                    destination_code=item.get("dest"),
                    destination_name=item.get("destName") or item.get("destination"),
                    run_days=run_days,
                )
            )
        return results

    async def search_stations(self, query: str, limit: int = 5) -> List[StationSearchResult]:
        """Search Indian Railways stations by city, name, or code via RailRadar lookup."""
        cleaned = query.strip()
        if not cleaned:
            return []

        url = f"{self.base_url}/v1/lookup/search/stations"
        payload, _ = await self._request_json(
            url,
            params={"q": cleaned, "limit": limit},
            cache_key=f"search:stations:{cleaned.lower()}:{limit}",
            cache_ttl=3600,
        )
        items = payload.get("data") or []
        results: List[StationSearchResult] = []
        for item in items:
            if not isinstance(item, dict) or not item.get("code"):
                continue
            results.append(
                StationSearchResult(
                    station_code=str(item["code"]).upper(),
                    station_name=str(item.get("name") or item["code"]),
                    popularity=item.get("popularity"),
                )
            )
        return results

    async def _resolve_station_code(self, station_or_city: str) -> str:
        """Resolve a station name or city (e.g. 'Gorakhpur') to its IR code ('GKP')."""
        cleaned = station_or_city.strip()
        if 2 <= len(cleaned) <= 5 and cleaned.isupper() and cleaned.isalpha():
            return cleaned
        matches = await self.search_stations(cleaned, limit=1)
        if matches:
            return matches[0].station_code
        return cleaned.upper()

    async def get_trains_between(
        self,
        from_query: str,
        to_query: str,
        live: bool = True,
        metro: bool = True,
        date: Optional[str] = None,
    ) -> TrainsBetweenResponse:
        """Find trains running between two stations (accepting names, station codes, and optional YYYY-MM-DD date)."""
        parsed_date = self._parse_travel_date(date)
        from_code = await self._resolve_station_code(from_query)
        to_code = await self._resolve_station_code(to_query)

        if from_code == to_code:
            raise InvalidTrainNumberError(
                f"Origin and destination stations cannot be the same ('{from_code}')."
            )

        url = f"{self.base_url}/v1/trains/between/{from_code}/{to_code}"
        payload, _ = await self._request_json(
            url,
            params={"live": str(live).lower(), "metro": str(metro).lower()},
            cache_key=f"between:{from_code}:{to_code}:{live}:{metro}",
            cache_ttl=self.settings.RAILRADAR_CACHE_TTL_SECONDS,
            not_found_message=f"Could not find station pair '{from_code}' to '{to_code}'.",
        )

        data = payload.get("data") or {}
        from_obj = data.get("from") or {}
        to_obj = data.get("to") or {}
        from_name = str(from_obj.get("name") or from_code)
        to_name = str(to_obj.get("name") or to_code)
        raw_trains = data.get("trains") or []

        parsed_trains: List[TrainBetweenItem] = []
        for entry in raw_trains:
            if not isinstance(entry, dict):
                continue
            tr = entry.get("train") or entry
            fr = entry.get("from") or {}
            to_st = entry.get("to") or {}
            live_obj = entry.get("live") or {}

            num = str(tr.get("number") or tr.get("trainNumber") or "")
            if not num:
                continue
            run_days = tr.get("runDays") or []
            if parsed_date is not None and not self._matches_weekday(run_days, parsed_date[1]):
                continue
            parsed_trains.append(
                TrainBetweenItem(
                    train_number=num,
                    train_name=str(tr.get("name") or tr.get("trainName") or f"Train {num}"),
                    train_type=tr.get("type"),
                    departure_time=fr.get("departure") or entry.get("departureTime"),
                    arrival_time=to_st.get("arrival") or entry.get("arrivalTime"),
                    duration_minutes=entry.get("duration") if isinstance(entry.get("duration"), int) else None,
                    distance_km=float(entry["distance"]) if entry.get("distance") is not None else None,
                    halts_between=entry.get("totalHaltsBetween"),
                    run_days=run_days,
                    live_status_type=live_obj.get("type") if isinstance(live_obj, dict) else None,
                )
            )

        date_label = f" on {parsed_date[0]}" if parsed_date else ""
        if parsed_trains:
            top = parsed_trains[0]
            dep_str = f" departing at {top.departure_time}" if top.departure_time else ""
            voice_summary = (
                f"Found {len(parsed_trains)} trains between {from_name} and {to_name}{date_label}. "
                f"One option is {top.train_number} {top.train_name}{dep_str}."
            )
        else:
            voice_summary = f"No direct trains found between {from_name} and {to_name}{date_label}."

        return TrainsBetweenResponse(
            from_station_code=str(from_obj.get("code") or from_code),
            from_station_name=from_name,
            to_station_code=str(to_obj.get("code") or to_code),
            to_station_name=to_name,
            travel_date=parsed_date[0] if parsed_date else None,
            count=len(parsed_trains),
            trains=parsed_trains,
            voice_summary=voice_summary,
        )

    async def get_live_train_status(
        self, train_number: str, target_station: Optional[str] = None
    ) -> LiveTrainResponse:
        """Retrieve and process live status for a given train number."""
        valid_number = self.validate_train_number(train_number)
        url = f"{self.base_url}/v1/trains/{valid_number}/live"
        payload, cache_hit = await self._request_json(
            url,
            cache_key=f"live:{valid_number}",
            cache_ttl=self.settings.RAILRADAR_CACHE_TTL_SECONDS,
            not_found_message=f"Train {valid_number} not found or no live telemetry available for today's run.",
        )
        return self._parse_train_payload(
            payload,
            valid_number,
            target_station=target_station,
            cache_hit=cache_hit,
        )

    def get_simulated_scenario(
        self, scenario: str, target_station: Optional[str] = None
    ) -> LiveTrainResponse:
        """Return pre-configured realistic train telemetry for voice testing without external API calls.

        Args:
            scenario: Scenario identifier ('on-time', 'delayed', 'stale', 'estimated').
            target_station: Optional station code/name queried by user.

        Returns:
            LiveTrainResponse configured for the requested scenario with full route halts.
        """
        normalized = scenario.lower().strip()
        now_utc = datetime.now(timezone.utc)

        if normalized in ("on-time", "ontime"):
            stations = [
                {"stationCode": "NDLS", "stationName": "New Delhi", "eta": "05:00", "etd": "05:15", "hasDeparted": True, "platform": "3", "distance": 0},
                {"stationCode": "AGC", "stationName": "Agra Cantt", "eta": "10:15", "etd": "10:20", "hasDeparted": True, "platform": "2", "distance": 195},
                {"stationCode": "MTJ", "stationName": "Mathura Jn", "eta": "11:05", "etd": "11:10", "hasDeparted": False, "platform": "1", "distance": 249},
                {"stationCode": "GWL", "stationName": "Gwalior Jn", "eta": "13:10", "etd": "13:15", "hasDeparted": False, "platform": "2", "distance": 313},
                {"stationCode": "VGLJ", "stationName": "VGL Jhansi Jn", "eta": "15:20", "etd": "15:28", "hasDeparted": False, "platform": "3", "distance": 411},
                {"stationCode": "BPL", "stationName": "Bhopal Jn", "eta": "17:30", "etd": "17:35", "hasDeparted": False, "platform": "1", "distance": 703},
                {"stationCode": "UJN", "stationName": "Ujjain Jn", "eta": "20:45", "etd": "20:50", "hasDeparted": False, "platform": "4", "distance": 886},
                {"stationCode": "INDB", "stationName": "Indore Jn", "eta": "22:40", "etd": "22:40", "hasDeparted": False, "platform": "5", "distance": 965},
            ]
            payload = {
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
                "stations": stations,
                "updatedAt": (now_utc - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            meta = {"source": "geospatial-telemetry", "traceId": "sim-on-time"}
            return self._parse_train_payload({"data": payload, "meta": meta}, "12919", target_station=target_station)

        elif normalized == "delayed":
            stations = [
                {"stationCode": "NDLS", "stationName": "New Delhi", "eta": "16:55", "etd": "16:55", "hasDeparted": True, "platform": "1", "distance": 0},
                {"stationCode": "KOTA", "stationName": "Kota Jn", "eta": "21:30", "etd": "21:40", "hasDeparted": True, "platform": "1", "distance": 465},
                {"stationCode": "RTM", "stationName": "Ratlam Jn", "eta": "00:55", "etd": "00:58", "hasDeparted": True, "platform": "4", "distance": 732},
                {"stationCode": "BRC", "stationName": "Vadodara Jn", "eta": "04:10", "etd": "04:20", "hasDeparted": True, "platform": "2", "distance": 993},
                {"stationCode": "ST", "stationName": "Surat", "eta": "05:40", "etd": "05:45", "hasDeparted": True, "platform": "1", "distance": 1122},
                {"stationCode": "BVI", "stationName": "Borivali", "eta": "08:10", "etd": "08:12", "hasDeparted": True, "platform": "7", "distance": 1356},
                {"stationCode": "MMCT", "stationName": "Mumbai Central", "eta": "09:00", "etd": "09:00", "hasDeparted": False, "platform": "4", "distance": 1386},
            ]
            payload = {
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
                "stations": stations,
                "updatedAt": (now_utc - timedelta(minutes=8)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            meta = {"source": "geospatial-telemetry", "traceId": "sim-delayed"}
            return self._parse_train_payload({"data": payload, "meta": meta}, "12952", target_station=target_station)

        elif normalized == "stale":
            stations = [
                {"stationCode": "NDLS", "stationName": "New Delhi", "eta": "06:00", "etd": "06:00", "hasDeparted": True, "platform": "1", "distance": 0},
                {"stationCode": "MTJ", "stationName": "Mathura Jn", "eta": "07:19", "etd": "07:20", "hasDeparted": True, "platform": "1", "distance": 141},
                {"stationCode": "AGC", "stationName": "Agra Cantt", "eta": "07:50", "etd": "07:55", "hasDeparted": True, "platform": "1", "distance": 195},
                {"stationCode": "DHO", "stationName": "Dholpur Jn", "eta": "08:39", "etd": "08:40", "hasDeparted": True, "platform": "2", "distance": 248},
                {"stationCode": "GWL", "stationName": "Gwalior Jn", "eta": "09:23", "etd": "09:28", "hasDeparted": True, "platform": "1", "distance": 313},
                {"stationCode": "VGLJ", "stationName": "VGL Jhansi Jn", "eta": "10:45", "etd": "10:50", "hasDeparted": False, "platform": "2", "distance": 411},
                {"stationCode": "BPL", "stationName": "Bhopal Jn", "eta": "14:20", "etd": "14:25", "hasDeparted": False, "platform": "1", "distance": 703},
            ]
            payload = {
                "trainNumber": "12002",
                "trainName": "Bhopal Shatabdi Express",
                "status": "running",
                "delayMinutes": 10,
                "current_station_code": "GWL",
                "current_station_name": "Gwalior Jn",
                "approaching_station_code": "VGLJ",
                "approaching_station_name": "VGL Jhansi Jn",
                "latitude": 26.2183,
                "longitude": 78.1828,
                "stations": stations,
                "updatedAt": (now_utc - timedelta(minutes=95)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            meta = {"source": "telemetry", "traceId": "sim-stale"}
            return self._parse_train_payload({"data": payload, "meta": meta}, "12002", target_station=target_station)

        elif normalized == "estimated":
            stations = [
                {"stationCode": "NDLS", "stationName": "New Delhi", "eta": "06:00", "etd": "06:00", "hasDeparted": True, "platform": "16", "distance": 0},
                {"stationCode": "CNB", "stationName": "Kanpur Central", "eta": "10:08", "etd": "10:10", "hasDeparted": True, "platform": "5", "distance": 440},
                {"stationCode": "PRYJ", "stationName": "Prayagraj Jn", "eta": "12:08", "etd": "12:10", "hasDeparted": False, "platform": "6", "distance": 635},
                {"stationCode": "BSB", "stationName": "Varanasi Jn", "eta": "14:00", "etd": "14:00", "hasDeparted": False, "platform": "1", "distance": 759},
            ]
            payload = {
                "trainNumber": "22436",
                "trainName": "Vande Bharat Express",
                "status": "running",
                "delayMinutes": 0,
                "current_station_code": "CNB",
                "current_station_name": "Kanpur Central",
                "approaching_station_code": "PRYJ",
                "approaching_station_name": "Prayagraj Jn",
                "stations": stations,
                "updatedAt": (now_utc - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            }
            meta = {"source": "ntes-schedule", "traceId": "sim-estimated"}
            return self._parse_train_payload({"data": payload, "meta": meta}, "22436", target_station=target_station)

        else:
            raise RailwayServiceError(
                f"Unknown simulation scenario '{scenario}'. Available: 'on-time', 'delayed', 'stale', 'estimated'.",
                code="INVALID_SCENARIO",
            )

    def _handle_response(
        self,
        response: httpx.Response,
        train_number: str,
        target_station: Optional[str] = None,
    ) -> LiveTrainResponse:
        """Inspect HTTP status code and parse RailRadar payload."""
        status = response.status_code

        if status == 200:
            try:
                payload = response.json()
            except Exception as exc:
                logger.error("Failed to parse JSON response from RailRadar: %s", exc)
                raise UpstreamAPIError("Invalid JSON returned by upstream Railway API.") from exc

            parsed = self._parse_train_payload(payload, train_number, target_station=target_station, cache_hit=False)
            if self.cache is not None and payload.get("success") is not False:
                self.cache.set(
                    f"live:{train_number}",
                    payload,
                    ttl_seconds=self.settings.RAILRADAR_CACHE_TTL_SECONDS,
                )
            return parsed

        elif status == 400:
            raise InvalidTrainNumberError(
                f"RailRadar rejected train number {train_number} as malformed."
            )

        elif status in (401, 403):
            logger.error("Authentication failed with RailRadar API (HTTP %d)", status)
            raise AuthenticationError(
                "RailRadar API authentication failed. Please configure a valid RAILRADAR_API_KEY in .env."
            )

        elif status == 404:
            raise TrainNotFoundError(
                f"Train {train_number} not found or no live telemetry available for today's run."
            )

        elif status == 429:
            raise self._build_rate_limit_error(response)

        elif status >= 500:
            logger.error("RailRadar upstream server error: HTTP %d - %s", status, response.text)
            raise UpstreamAPIError(
                f"RailRadar upstream service unavailable (HTTP {status})."
            )

        else:
            raise UpstreamAPIError(f"Unexpected response HTTP {status} from RailRadar API.")

    def _parse_train_payload(
        self,
        payload: Dict[str, Any],
        fallback_train_number: str,
        target_station: Optional[str] = None,
        cache_hit: bool = False,
    ) -> LiveTrainResponse:
        """Parse, normalize, and enrich train data with station arrival and location details."""
        if payload.get("success") is False:
            err_msg = payload.get("error", {}).get("message") or payload.get("message") or "Unknown error"
            if "not found" in err_msg.lower():
                raise TrainNotFoundError(f"Train {fallback_train_number} not found in RailRadar database.")
            raise UpstreamAPIError(f"RailRadar reported error: {err_msg}")

        data: Dict[str, Any] = payload.get("data") or payload
        meta: Dict[str, Any] = payload.get("meta") or {}

        # 1. Basic Train Identifiers
        train_number = str(data.get("trainNumber") or data.get("train_number") or fallback_train_number)
        train_name = str(data.get("trainName") or data.get("train_name") or f"Train {train_number}")

        # 2. Delay and Running Status
        raw_delay = data.get("delayMinutes") or data.get("delay_minutes") or data.get("delay") or 0
        try:
            delay_minutes = int(raw_delay)
        except (ValueError, TypeError):
            delay_minutes = 0

        is_delayed = delay_minutes > 0
        raw_status = data.get("status") or data.get("running_status") or data.get("current_status") or "running"
        running_status = self._format_running_status(raw_status, delay_minutes)

        # 3. Stations Extraction & Milestones
        last_reported_station, next_station, all_stations, upcoming_stations = self._extract_all_stations(data)

        # 4. Location Telemetry (with enhanced readable location)
        current_location = self._extract_location(data, last_reported_station, next_station)

        # 5. Expected Arrival (for immediate next stop)
        expected_arrival = (
            self._format_time_str(data.get("expectedArrival") or data.get("expected_arrival"))
            or (next_station.actual_or_estimated_arrival if next_station else None)
            or (next_station.scheduled_arrival if next_station else None)
        )

        # 6. Journey Overview
        journey_overview = self._build_journey_overview(data, all_stations, last_reported_station, next_station)

        # 7. Target Station Resolution (for user's specific station query)
        target_station_status = None
        if target_station:
            target_station_status = self._resolve_target_station(
                target_query=target_station,
                all_stations=all_stations,
                last_station=last_reported_station,
                next_station=next_station,
                delay_minutes=delay_minutes,
                train_number=train_number,
                train_name=train_name,
                running_status=running_status,
            )

        # 8. Timestamps & Freshness
        raw_updated_at = (
            data.get("lastUpdatedAt")
            or data.get("updatedAt")
            or data.get("updated_at")
            or data.get("lastUpdated")
            or meta.get("timestamp")
        )
        data_freshness, parsed_iso = self._calculate_freshness(raw_updated_at, data, meta)
        last_updated_timestamp = parsed_iso or raw_updated_at

        # 9. Data Source
        data_source = (
            meta.get("source")
            or data.get("source")
            or "RailRadar Telemetry"
        )
        if isinstance(data_source, str) and not data_source.lower().startswith("railradar"):
            data_source = f"RailRadar ({data_source})"

        # 10. Voice Summary for Speech Synthesis
        voice_summary = self._generate_voice_summary(
            train_number=train_number,
            train_name=train_name,
            delay_minutes=delay_minutes,
            running_status=running_status,
            current_location=current_location,
            last_station=last_reported_station,
            next_station=next_station,
            expected_arrival=expected_arrival,
            target_station=target_station_status,
            journey_overview=journey_overview,
            freshness=data_freshness,
        )

        return LiveTrainResponse(
            train_number=train_number,
            train_name=train_name,
            running_status=running_status,
            delay_minutes=delay_minutes,
            is_delayed=is_delayed,
            current_location=current_location,
            last_reported_station=last_reported_station,
            next_station=next_station,
            expected_arrival=expected_arrival,
            last_updated_timestamp=last_updated_timestamp,
            data_source=data_source,
            data_freshness=data_freshness,
            voice_summary=voice_summary,
            target_station=target_station_status,
            journey_overview=journey_overview,
            upcoming_stations=upcoming_stations,
            all_stations=all_stations,
            raw_data_summary={
                "trace_id": meta.get("traceId"),
                "status_code_raw": raw_status,
                "has_gps": bool(current_location and current_location.latitude is not None),
                "total_halts": len(all_stations),
                "cache_hit": cache_hit,
            },
        )

    def _format_time_str(self, val: Any) -> Optional[str]:
        """Format ISO timestamp (e.g. 2026-11-27T16:15:00+05:30) to HH:MM, or return string as-is."""
        if not val:
            return None
        s = str(val).strip()
        if "T" in s and len(s) >= 16:
            try:
                dt = datetime.fromisoformat(s)
                return dt.strftime("%H:%M")
            except ValueError:
                pass
        return s

    def _extract_location(
        self,
        data: Dict[str, Any],
        last_station: Optional[StationInfo] = None,
        next_station: Optional[StationInfo] = None,
    ) -> Optional[LocationInfo]:
        """Safely extract location coordinates and build an intuitive readable location description."""
        raw_loc = data.get("currentLocation") or data.get("current_location") or {}

        def _first_present(*vals: Any) -> Any:
            for v in vals:
                if v is not None and v != "":
                    return v
            return None

        lat = _first_present(
            data.get("latitude"),
            data.get("lat"),
            raw_loc.get("latitude"),
            raw_loc.get("lat"),
        )
        lon = _first_present(
            data.get("longitude"),
            data.get("lng"),
            data.get("lon"),
            raw_loc.get("longitude"),
            raw_loc.get("lng"),
            raw_loc.get("lon"),
        )
        speed = _first_present(raw_loc.get("speedKmh"), raw_loc.get("speed_kmh"), data.get("speed"))
        bearing = _first_present(raw_loc.get("bearingDegrees"), raw_loc.get("bearing"), data.get("bearing"))
        progress = _first_present(raw_loc.get("segmentProgress"), raw_loc.get("segment_progress"))

        loc_station_code = raw_loc.get("stationCode")
        loc_station_name = raw_loc.get("stationName")
        loc_status = str(raw_loc.get("status") or "").lower()
        train_status = str(data.get("status") or "").lower()

        def _to_float(val: Any) -> Optional[float]:
            if val is None:
                return None
            try:
                return float(val)
            except (ValueError, TypeError):
                return None

        latitude = _to_float(lat)
        longitude = _to_float(lon)
        speed_kmh = _to_float(speed)
        bearing_degrees = _to_float(bearing)
        segment_progress = _to_float(progress)

        if not any([latitude, longitude, speed_kmh, bearing_degrees, segment_progress, loc_station_code, loc_station_name]):
            return None

        # Build intuitive human-readable location
        readable_desc = ""
        if "not" in train_status and "start" in train_status and (loc_station_name or last_station):
            st_name = loc_station_name or (last_station.station_name if last_station else "")
            st_code = loc_station_code or (last_station.station_code if last_station else "")
            readable_desc = f"At {st_name} ({st_code}) — Not Started Yet"
        elif loc_status == "at-station" and loc_station_name:
            readable_desc = f"Standing at {loc_station_name} ({loc_station_code or ''})"
        elif last_station and next_station:
            if speed_kmh is not None and speed_kmh > 5.0:
                readable_desc = f"Between {last_station.station_name} and {next_station.station_name} (moving at {round(speed_kmh, 1)} km/h)"
            elif speed_kmh is not None and speed_kmh <= 5.0:
                readable_desc = f"Standing near or departing {last_station.station_name} towards {next_station.station_name}"
            else:
                readable_desc = f"Between {last_station.station_name} and {next_station.station_name}"
        elif next_station:
            readable_desc = f"Approaching {next_station.station_name}"
        elif last_station:
            readable_desc = f"At or past {last_station.station_name}"

        # Append coordinates if available
        if latitude is not None and longitude is not None:
            coord_str = f"Coords: ({round(latitude, 4)}, {round(longitude, 4)})"
            readable_location = f"{readable_desc} | {coord_str}" if readable_desc else coord_str
        else:
            readable_location = readable_desc or None

        return LocationInfo(
            latitude=latitude,
            longitude=longitude,
            speed_kmh=speed_kmh,
            bearing_degrees=bearing_degrees,
            segment_progress=segment_progress,
            readable_location=readable_location,
        )

    def _extract_all_stations(
        self, data: Dict[str, Any]
    ) -> Tuple[Optional[StationInfo], Optional[StationInfo], List[StationInfo], List[StationInfo]]:
        """Extract full ordered station route, identifying last departed and next approaching stations."""
        all_stations: List[StationInfo] = []
        upcoming_stations: List[StationInfo] = []
        last_station: Optional[StationInfo] = None
        next_station: Optional[StationInfo] = None

        raw_list = data.get("route") or data.get("stations") or data.get("stationList") or []
        at_station_list: List[StationInfo] = []

        if isinstance(raw_list, list) and raw_list:
            halt_idx = 0
            for idx, st in enumerate(raw_list, start=1):
                if not isinstance(st, dict):
                    continue

                # Skip non-halting passing stations when isHalt is explicitly False
                is_halt = st.get("isHalt", True)
                if is_halt is False:
                    continue

                halt_idx += 1
                code = st.get("stationCode") or st.get("station_code") or st.get("code") or "UNKNOWN"
                name = st.get("stationName") or st.get("station_name") or st.get("name") or code

                st_status = str(st.get("status") or "").lower()
                if "hasDeparted" in st or "departed" in st:
                    has_dep = bool(st.get("hasDeparted") or st.get("departed") or False)
                else:
                    has_dep = st_status in ("departed", "crossed", "passed")

                is_at_station = st_status in ("at-station", "arrived")

                arr_sched = self._format_time_str(
                    st.get("scheduledArrival") or st.get("eta") or st.get("scheduled_arrival") or st.get("sch_arr")
                )
                dep_sched = self._format_time_str(
                    st.get("scheduledDeparture") or st.get("etd") or st.get("scheduled_departure") or st.get("sch_dep")
                )
                arr_act = self._format_time_str(
                    st.get("actualArrival") or st.get("act_arr") or st.get("actual_arrival")
                )
                dep_act = self._format_time_str(
                    st.get("actualDeparture") or st.get("act_dep") or st.get("actual_departure")
                )
                platform = st.get("platform")
                dist = st.get("distance") if st.get("distance") is not None else (st.get("distanceKm") or st.get("distance_km"))
                delay_arr = st.get("delayArrival")
                day_count = st.get("arrivalDay") or st.get("departureDay") or 1

                dist_float = None
                if dist is not None:
                    try:
                        dist_float = float(dist)
                    except (ValueError, TypeError):
                        dist_float = None

                delay_int = None
                if delay_arr is not None:
                    try:
                        delay_int = int(delay_arr)
                    except (ValueError, TypeError):
                        delay_int = None

                station_obj = StationInfo(
                    station_code=str(code).upper(),
                    station_name=str(name),
                    scheduled_arrival=arr_sched,
                    scheduled_departure=dep_sched,
                    actual_or_estimated_arrival=arr_act or arr_sched,
                    actual_or_estimated_departure=dep_act or dep_sched,
                    platform=str(platform) if platform is not None else None,
                    delay_minutes=delay_int,
                    has_departed=has_dep,
                    distance_from_origin_km=dist_float,
                    day_count=int(day_count) if day_count else 1,
                    stop_number=halt_idx,
                    is_halt=True,
                )
                all_stations.append(station_obj)
                if is_at_station:
                    at_station_list.append(station_obj)

            # Find last reported station (departed or currently at-station) and next approaching station
            departed = [s for s in all_stations if s.has_departed]
            not_departed = [s for s in all_stations if not s.has_departed and s not in at_station_list]

            if departed:
                last_station = departed[-1]
            elif at_station_list:
                last_station = at_station_list[-1]

            if not_departed:
                next_station = not_departed[0]
                upcoming_stations = not_departed

        # Fallback to top-level RailRadar fields (currentLocation / nextHalt) or legacy fields
        raw_loc = data.get("currentLocation") or {}
        raw_next = data.get("nextHalt") or {}

        last_code = (
            raw_loc.get("stationCode")
            or data.get("current_station_code")
            or data.get("last_station_code")
            or data.get("lastReportedStationCode")
        )
        last_name = (
            raw_loc.get("stationName")
            or data.get("current_station_name")
            or data.get("last_station_name")
            or data.get("lastReportedStationName")
        )
        next_code = (
            raw_next.get("stationCode")
            or data.get("approaching_station_code")
            or data.get("next_station_code")
            or data.get("nextStationCode")
        )
        next_name = (
            raw_next.get("stationName")
            or data.get("approaching_station_name")
            or data.get("next_station_name")
            or data.get("nextStationName")
        )

        if not last_station and (last_code or last_name):
            last_station = StationInfo(
                station_code=str(last_code or "UNKNOWN").upper(),
                station_name=str(last_name or last_code or "Unknown Station"),
                has_departed=True,
            )
            if not all_stations:
                all_stations.append(last_station)

        if not next_station and (next_code or next_name):
            next_station = StationInfo(
                station_code=str(next_code or "UNKNOWN").upper(),
                station_name=str(next_name or next_code or "Unknown Station"),
                has_departed=False,
            )
            if not upcoming_stations:
                upcoming_stations.append(next_station)
            if next_station not in all_stations:
                all_stations.append(next_station)

        return last_station, next_station, all_stations, upcoming_stations

    def _resolve_target_station(
        self,
        target_query: str,
        all_stations: List[StationInfo],
        last_station: Optional[StationInfo],
        next_station: Optional[StationInfo],
        delay_minutes: int,
        train_number: str,
        train_name: str,
        running_status: str = "Running on Time",
    ) -> Optional[TargetStationStatus]:
        """Search and calculate arrival metrics for the user's specific station."""
        cleaned_query = target_query.strip().upper()
        if not cleaned_query:
            return None

        # Match by station code exactly or station name substring
        matched_station: Optional[StationInfo] = None
        matched_idx: int = -1

        for idx, st in enumerate(all_stations):
            if st.station_code == cleaned_query or cleaned_query in st.station_name.upper():
                matched_station = st
                matched_idx = idx
                break

        if not matched_station:
            # If not found in route list, return informative non-route status
            return TargetStationStatus(
                station_code=cleaned_query,
                station_name=target_query,
                status="Not on Route",
                delay_minutes=delay_minutes,
                stations_remaining_count=0,
                is_next_stop=False,
                has_arrived=False,
                has_departed=False,
                voice_summary_target=f"Train {train_number} {train_name} does not have a scheduled stop at {target_query}.",
            )

        # Count how many upcoming intermediate halts remain before this station
        stops_remaining = 0
        for st in all_stations:
            if (
                not st.has_departed
                and st.station_code != matched_station.station_code
                and not (last_station and st.station_code == last_station.station_code)
            ):
                # Is this station before our target?
                target_pos = matched_station.stop_number or matched_idx
                curr_pos = st.stop_number or all_stations.index(st)
                if curr_pos < target_pos:
                    stops_remaining += 1

        is_next_stop = bool(next_station and next_station.station_code == matched_station.station_code)
        has_departed = bool(matched_station.has_departed)
        has_arrived = is_next_stop and (delay_minutes == 0 or matched_station.actual_or_estimated_arrival is not None)

        # Distance remaining calculation
        distance_remaining = None
        if matched_station.distance_from_origin_km is not None and last_station and last_station.distance_from_origin_km is not None:
            distance_remaining = max(0.0, matched_station.distance_from_origin_km - last_station.distance_from_origin_km)

        # Determine readable status
        if has_departed:
            status_text = "Already Departed"
        elif is_next_stop:
            status_text = "Approaching (Next Stop)"
        else:
            status_text = f"Upcoming Stop ({stops_remaining} stop{'s' if stops_remaining != 1 else ''} away)"

        expected_time = matched_station.actual_or_estimated_arrival or matched_station.scheduled_arrival or "On schedule"
        platform_text = f"Platform {matched_station.platform}" if matched_station.platform else "Platform to be announced"

        # Voice summary tailored to this target station
        if has_departed:
            voice_target = (
                f"Train {train_number} {train_name} has already departed your station, {matched_station.station_name}."
            )
        elif running_status == "Not Started Yet":
            stops_phrase = f"with {stops_remaining} stops in between" if stops_remaining > 0 else "as the first stop"
            voice_target = (
                f"Train {train_number} {train_name} has not started yet. "
                f"It is scheduled to reach your station, {matched_station.station_name}, at {expected_time} on {platform_text}, {stops_phrase}."
            )
        elif is_next_stop:
            voice_target = (
                f"Train {train_number} {train_name} is approaching your station, {matched_station.station_name}, right now. "
                f"Expected arrival is {expected_time} on {platform_text}."
            )
        else:
            delay_phrase = f"running {delay_minutes} minutes late" if delay_minutes > 0 else "running on time"
            stops_phrase = f"with {stops_remaining} stops remaining" if stops_remaining > 0 else "as the next stop"
            voice_target = (
                f"Train {train_number} {train_name} is {delay_phrase}. "
                f"It is expected to reach your station, {matched_station.station_name}, at {expected_time} on {platform_text}, {stops_phrase}."
            )

        return TargetStationStatus(
            station_code=matched_station.station_code,
            station_name=matched_station.station_name,
            status=status_text,
            scheduled_arrival=matched_station.scheduled_arrival,
            expected_arrival=expected_time,
            scheduled_departure=matched_station.scheduled_departure,
            expected_departure=matched_station.actual_or_estimated_departure or matched_station.scheduled_departure,
            platform=matched_station.platform,
            delay_minutes=delay_minutes,
            stations_remaining_count=stops_remaining,
            distance_remaining_km=distance_remaining,
            is_next_stop=is_next_stop,
            has_arrived=has_arrived,
            has_departed=has_departed,
            voice_summary_target=voice_target,
        )

    def _build_journey_overview(
        self,
        data: Dict[str, Any],
        all_stations: List[StationInfo],
        last_station: Optional[StationInfo],
        next_station: Optional[StationInfo],
    ) -> Optional[JourneyOverview]:
        """Build overview of origin to destination progress."""
        if not all_stations:
            return None

        origin = all_stations[0]
        destination = all_stations[-1]

        total_stations = len(all_stations)
        completed = sum(1 for s in all_stations if s.has_departed)
        remaining = total_stations - completed

        progress_pct = round((completed / total_stations) * 100.0, 1) if total_stations > 0 else 0.0

        total_dist = destination.distance_from_origin_km if destination.distance_from_origin_km else None

        return JourneyOverview(
            origin_station_code=origin.station_code,
            origin_station_name=origin.station_name,
            destination_station_code=destination.station_code,
            destination_station_name=destination.station_name,
            total_distance_km=total_dist,
            total_stations_count=total_stations,
            completed_stations_count=completed,
            remaining_stations_count=remaining,
            journey_progress_percent=progress_pct,
        )

    def _format_running_status(self, raw_status: str, delay_minutes: int) -> str:
        """Create clean descriptive status."""
        normalized = raw_status.lower().strip()
        if "reach" in normalized or "arrive" in normalized or "terminated" in normalized:
            return "Arrived at Destination"
        if "not" in normalized and "start" in normalized:
            return "Not Started Yet"
        if "cancel" in normalized:
            return "Cancelled"

        if delay_minutes == 0:
            return "Running on Time"
        elif delay_minutes > 0:
            return f"Running - Delayed by {delay_minutes} min{'s' if delay_minutes != 1 else ''}"
        else:
            return f"Running - Ahead of Schedule by {abs(delay_minutes)} mins"

    def _calculate_freshness(
        self,
        raw_timestamp: Optional[str],
        data: Dict[str, Any],
        meta: Dict[str, Any],
    ) -> Tuple[DataFreshness, Optional[str]]:
        """Calculate telemetry data freshness category (LIVE, ESTIMATED, STALE)."""
        if not raw_timestamp:
            if data.get("currentLocation") or data.get("latitude"):
                return DataFreshness.LIVE, None
            return DataFreshness.ESTIMATED, None

        parsed_dt: Optional[datetime] = None
        for fmt in (
            "%Y-%m-%dT%H:%M:%S%z",
            "%Y-%m-%dT%H:%M:%S.%f%z",
            "%Y-%m-%dT%H:%M:%SZ",
            "%Y-%m-%d %H:%M:%S",
        ):
            try:
                parsed_dt = datetime.strptime(raw_timestamp, fmt)
                break
            except (ValueError, TypeError):
                continue

        if not parsed_dt:
            try:
                parsed_dt = datetime.fromisoformat(raw_timestamp)
            except Exception:
                parsed_dt = None

        if parsed_dt:
            now_utc = datetime.now(timezone.utc)
            if parsed_dt.tzinfo is None:
                parsed_dt = parsed_dt.replace(tzinfo=timezone.utc)

            age_minutes = (now_utc - parsed_dt).total_seconds() / 60.0

            if age_minutes > self.stale_threshold_minutes:
                return DataFreshness.STALE, parsed_dt.isoformat()

            source = str(meta.get("source") or data.get("source") or "").lower()
            tracking_mode = str(data.get("trackingMode") or "").lower()
            train_status = str(data.get("status") or "").lower()
            has_gps = bool(data.get("latitude") or (isinstance(data.get("currentLocation"), dict) and data["currentLocation"].get("latitude")))

            if tracking_mode == "none" or ("not" in train_status and "start" in train_status):
                return DataFreshness.ESTIMATED, parsed_dt.isoformat()

            if "telemetry" in source or "gps" in source or has_gps or tracking_mode in ("gps", "live"):
                return DataFreshness.LIVE, parsed_dt.isoformat()
            return DataFreshness.ESTIMATED, parsed_dt.isoformat()

        return DataFreshness.ESTIMATED, None

    def _generate_voice_summary(
        self,
        train_number: str,
        train_name: str,
        delay_minutes: int,
        running_status: str,
        current_location: Optional[LocationInfo],
        last_station: Optional[StationInfo],
        next_station: Optional[StationInfo],
        expected_arrival: Optional[str],
        target_station: Optional[TargetStationStatus],
        journey_overview: Optional[JourneyOverview],
        freshness: DataFreshness,
    ) -> str:
        """Generate a natural voice response sentence answering both location and station arrival."""
        parts = []

        # Case 1: Caller asked about their specific target station
        if target_station and target_station.status != "Not on Route":
            parts.append(target_station.voice_summary_target)

            # Add current location context to ground the response
            if current_location and current_location.readable_location:
                loc_desc = current_location.readable_location.split('|')[0].strip()
                parts.append(f"Currently, the train is {loc_desc}.")
            elif last_station and next_station:
                parts.append(f"It was last reported passing {last_station.station_name} and is heading towards {next_station.station_name}.")

        elif target_station and target_station.status == "Not on Route":
            parts.append(target_station.voice_summary_target)
            if journey_overview and journey_overview.origin_station_name and journey_overview.destination_station_name:
                parts.append(f"This train operates between {journey_overview.origin_station_name} and {journey_overview.destination_station_name}.")

        # Case 2: General query (no target station specified)
        else:
            # Identity and operational status
            if running_status == "Not Started Yet":
                parts.append(f"Train {train_number} {train_name} has not started yet.")
                if last_station:
                    dep_text = f" at {last_station.scheduled_departure}" if last_station.scheduled_departure else ""
                    pf_text = f" from Platform {last_station.platform}" if last_station.platform else ""
                    parts.append(f"It is scheduled to depart from {last_station.station_name}{dep_text}{pf_text}.")
            elif running_status == "Cancelled":
                parts.append(f"Train {train_number} {train_name} has been cancelled.")
            elif running_status == "Arrived at Destination":
                parts.append(f"Train {train_number} {train_name} has arrived at its destination.")
            elif delay_minutes == 0:
                parts.append(f"Train {train_number} {train_name} is running on time.")
            elif delay_minutes > 0:
                parts.append(f"Train {train_number} {train_name} is currently running {delay_minutes} minutes late.")
            else:
                parts.append(f"Train {train_number} {train_name} is running {abs(delay_minutes)} minutes ahead of schedule.")

            # Where it is currently (for running trains)
            if running_status not in ("Not Started Yet", "Cancelled", "Arrived at Destination"):
                if current_location and current_location.readable_location:
                    loc_text = current_location.readable_location.split("|")[0].strip()
                    parts.append(f"It is currently {loc_text}.")
                elif last_station and next_station:
                    parts.append(f"It was last reported at {last_station.station_name} and is heading towards {next_station.station_name}.")
                elif last_station:
                    parts.append(f"It was last reported departing {last_station.station_name}.")
                else:
                    parts.append(f"Current operational status is {running_status}.")

            # Next stop ETA
            if next_station and running_status not in ("Cancelled", "Arrived at Destination"):
                eta_text = f" at {expected_arrival}" if expected_arrival else ""
                platform_text = f" on Platform {next_station.platform}" if next_station.platform else ""
                parts.append(f"Its next stop is {next_station.station_name}{eta_text}{platform_text}.")

            # Destination milestone if available
            if journey_overview and journey_overview.destination_station_name and next_station and next_station.station_name != journey_overview.destination_station_name:
                parts.append(f"Its final destination is {journey_overview.destination_station_name}.")

        # Stale disclaimer
        if freshness == DataFreshness.STALE:
            parts.append("Please note that this tracking information was updated over 45 minutes ago.")

        return " ".join(parts)
