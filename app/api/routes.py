"""FastAPI route endpoints for RailSaathi."""

from datetime import datetime, timezone
from pathlib import Path as FilePath
from typing import List, Optional

import httpx
from fastapi import APIRouter, Depends, File, Form, Header, Path, Query, Request, Response, UploadFile, WebSocket
from fastapi.responses import FileResponse

from app.config import Settings, get_settings
from app.models.assistant import (
    SUPPORTED_INDIAN_LANGUAGES,
    AssistantQueryRequest,
    AssistantQueryResponse,
    STTResponse,
    TTSRequest,
    TTSResponse,
)
from app.models.auth import (
    AuthResponse,
    CheckoutRequest,
    EntitlementStatus,
    LoginRequest,
    RegisterRequest,
    SubscriptionPlanInfo,
    UserProfile,
)
from app.models.common import WelcomeResponse
from app.models.health import HealthResponse
from app.models.train import (
    LiveTrainResponse,
    StationSearchResult,
    TrainsBetweenResponse,
    TrainSearchResult,
)
from app.services.assistant_service import AssistantService
from app.services.auth_service import AuthService, InvalidCredentialsError, get_auth_service
from app.services.cache_service import get_railway_cache, get_tts_cache
from app.services.exotel_service import ExotelCallSession
from app.services.railway_service import RailwayService
from app.services.sarvam_stt_service import SarvamSTTService
from app.services.sarvam_tts_service import SarvamTTSService
from app.services.session_service import get_session_store

router = APIRouter()
STATIC_DIR = FilePath(__file__).resolve().parent.parent / "static"


def _get_pooled_http_client(request: Request) -> Optional[httpx.AsyncClient]:
    """Return shared httpx.AsyncClient initialized in lifespan, if available."""
    return getattr(request.app.state, "http_client", None)


def _get_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


def get_auth_svc(settings: Settings = Depends(get_settings)) -> AuthService:
    """Dependency provider for AuthService."""
    return get_auth_service(settings=settings)


def get_optional_user(
    authorization: Optional[str] = Header(None),
    auth_service: AuthService = Depends(get_auth_svc),
) -> Optional[UserProfile]:
    """Extract and verify optional Bearer token without forcing login."""
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return auth_service.verify_token(parts[1].strip())


def get_required_user(
    user: Optional[UserProfile] = Depends(get_optional_user),
) -> UserProfile:
    """Require a valid signed-in user for account/checkout endpoints."""
    if user is None:
        raise InvalidCredentialsError("Please sign in to access this feature.")
    return user


def get_railway_service(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> RailwayService:
    """Dependency provider for RailwayService with shared LRU TTL cache and connection pool."""
    cache = get_railway_cache(
        default_ttl_seconds=settings.RAILRADAR_CACHE_TTL_SECONDS,
        max_entries=settings.CACHE_MAX_ENTRIES,
    )
    return RailwayService(
        settings=settings,
        client=_get_pooled_http_client(request),
        cache=cache,
    )


def get_tts_service(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> SarvamTTSService:
    """Dependency provider for SarvamTTSService with shared pool and audio cache."""
    tts_cache = get_tts_cache(default_ttl_seconds=settings.TTS_CACHE_TTL_SECONDS)
    return SarvamTTSService(
        settings=settings,
        client=_get_pooled_http_client(request),
        cache=tts_cache,
    )


def get_stt_service(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> SarvamSTTService:
    """Dependency provider for SarvamSTTService with shared pool."""
    return SarvamSTTService(
        settings=settings,
        client=_get_pooled_http_client(request),
    )


def get_assistant_service(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AssistantService:
    """Dependency provider for AssistantService with shared cache, STT, TTS, and session memory."""
    railway = get_railway_service(request=request, settings=settings)
    session_store = get_session_store(
        ttl_minutes=settings.SESSION_TTL_MINUTES,
        max_turns=settings.SESSION_MAX_TURNS,
    )
    return AssistantService(
        settings=settings,
        railway_service=railway,
        tts_service=get_tts_service(request=request, settings=settings),
        stt_service=get_stt_service(request=request, settings=settings),
        session_store=session_store,
    )


@router.get(
    "/",
    response_model=WelcomeResponse,
    summary="API Welcome and Overview",
    description="Returns welcome message, operational status, version, and documentation link.",
)
async def welcome(settings: Settings = Depends(get_settings)) -> WelcomeResponse:
    """Root welcome endpoint providing service information."""
    return WelcomeResponse(
        service=settings.APP_NAME,
        message="Welcome to RailSaathi - Voice-First Indian Railway AI Assistant API",
        status="operational",
        version=settings.APP_VERSION,
        docs_url="/docs",
        ui_url="/ui",
    )


@router.get(
    "/ui",
    response_class=FileResponse,
    summary="Where Is My Train Dashboard & Voice Console",
    description="Interactive web UI for station/train search, live GPS map, dark/light/system theme, optional login, and AI voice chatbot.",
)
async def voice_testing_ui() -> FileResponse:
    """Serve the RailSaathi single-page web application."""
    index_file = STATIC_DIR / "index.html"
    return FileResponse(index_file, media_type="text/html")


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Service Health Check",
    description="Check the system status and verify configured credentials (RailRadar, Gemini, Sarvam AI).",
)
async def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Health check endpoint."""
    railradar_ok = bool(settings.RAILRADAR_API_KEY and settings.RAILRADAR_API_KEY.strip())
    gemini_ok = bool(settings.GEMINI_API_KEY and settings.GEMINI_API_KEY.strip())
    sarvam_ok = bool(settings.SARVAM_API_KEY and settings.SARVAM_API_KEY.strip())
    return HealthResponse(
        status="healthy" if railradar_ok else "degraded",
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
        railradar_configured=railradar_ok,
        gemini_configured=gemini_ok,
        sarvam_configured=sarvam_ok,
        timestamp=datetime.now(timezone.utc),
    )


@router.get(
    "/api/languages",
    summary="Supported Indian Languages (Sarvam Bulbul v3 + Saaras v4 + Gemini)",
    description="Returns supported Indian languages, native labels, and BCP-47 voice codes.",
)
async def list_supported_languages() -> dict:
    """Return Indian languages supported across Voice STT, Gemini NLU, Sarvam TTS, and Support UI."""
    return {
        "tts_provider": "sarvam-bulbul-v3",
        "stt_provider": "sarvam-saaras-v4",
        "languages": SUPPORTED_INDIAN_LANGUAGES,
    }


# ---------------------------------------------------------------------------
# Optional Authentication & Paid Subscription (AI Voice Chatbot)
# ---------------------------------------------------------------------------


@router.post(
    "/api/auth/register",
    response_model=AuthResponse,
    summary="Register Optional Passenger Account",
)
async def register_user(
    payload: RegisterRequest,
    auth_service: AuthService = Depends(get_auth_svc),
) -> AuthResponse:
    """Create an optional passenger account."""
    return auth_service.register(name=payload.name, email=payload.email, password=payload.password)


@router.post(
    "/api/auth/login",
    response_model=AuthResponse,
    summary="Sign In to Passenger Account",
)
async def login_user(
    payload: LoginRequest,
    auth_service: AuthService = Depends(get_auth_svc),
) -> AuthResponse:
    """Authenticate an existing passenger account and return a bearer token."""
    return auth_service.login(email=payload.email, password=payload.password)


@router.get(
    "/api/auth/me",
    response_model=UserProfile,
    summary="Get Current Signed-In Profile",
)
async def get_current_profile(
    user: UserProfile = Depends(get_required_user),
) -> UserProfile:
    """Return signed-in passenger profile and subscription tier."""
    return user


@router.get(
    "/api/subscriptions/plans",
    response_model=List[SubscriptionPlanInfo],
    summary="List Free & Pro Subscription Plans",
)
async def list_subscription_plans(
    auth_service: AuthService = Depends(get_auth_svc),
) -> List[SubscriptionPlanInfo]:
    """Return available RailSaathi subscription tiers."""
    return auth_service.get_plans()


@router.get(
    "/api/subscriptions/entitlement",
    response_model=EntitlementStatus,
    summary="Check AI Voice Chatbot Access & Trial Remaining",
)
async def get_voice_entitlement(
    request: Request,
    user: Optional[UserProfile] = Depends(get_optional_user),
    auth_service: AuthService = Depends(get_auth_svc),
) -> EntitlementStatus:
    """Return current plan and remaining AI Voice Chatbot trial quota for guest or signed-in user."""
    return auth_service.get_entitlement(user=user, guest_key=_get_client_ip(request))


@router.post(
    "/api/subscriptions/checkout",
    response_model=UserProfile,
    summary="Activate Paid Pro Subscription for AI Voice Chatbot",
)
async def checkout_subscription(
    payload: CheckoutRequest,
    user: UserProfile = Depends(get_required_user),
    auth_service: AuthService = Depends(get_auth_svc),
) -> UserProfile:
    """Activate RailSaathi Pro Monthly or Annual for the signed-in user."""
    return auth_service.activate_subscription(
        user_id=user.id,
        plan_id=payload.plan_id,
        payment_method=payload.payment_method,
    )


@router.post(
    "/api/subscriptions/cancel",
    response_model=UserProfile,
    summary="Cancel Active Pro Subscription",
)
async def cancel_subscription(
    user: UserProfile = Depends(get_required_user),
    auth_service: AuthService = Depends(get_auth_svc),
) -> UserProfile:
    """Downgrade user subscription back to Free."""
    return auth_service.cancel_subscription(user_id=user.id)


# ---------------------------------------------------------------------------
# AI Voice Chatbot Endpoints (Free Trial -> Paid Pro Subscription)
# ---------------------------------------------------------------------------


@router.post(
    "/api/assistant/query",
    response_model=AssistantQueryResponse,
    summary="Ask RailSaathi AI Assistant (Text In -> Gemini NLU + RailRadar -> Sarvam Voice Out)",
    description=(
        "Accepts natural-language user text in Hindi, Hinglish, or English. "
        "Supports train numbers, train names, trains between stations, and multi-turn follow-ups."
    ),
)
async def query_assistant(
    request: Request,
    payload: AssistantQueryRequest,
    user: Optional[UserProfile] = Depends(get_optional_user),
    auth_service: AuthService = Depends(get_auth_svc),
    service: AssistantService = Depends(get_assistant_service),
) -> AssistantQueryResponse:
    """Process a natural-language user query and return grounded reply + Sarvam TTS audio."""
    guest_ip = _get_client_ip(request)
    auth_service.ensure_ai_voice_allowed(user=user, guest_key=guest_ip)
    result = await service.handle_text_query(payload)
    auth_service.record_ai_voice_usage(user=user, guest_key=guest_ip)
    return result


@router.post(
    "/api/assistant/voice",
    response_model=AssistantQueryResponse,
    summary="Voice-to-Voice Assistant (Mic Audio In -> Sarvam STT -> Gemini + RailRadar -> Sarvam TTS Out)",
    description="Upload recorded microphone audio to transcribe via Sarvam STT, resolve railway query, and reply in voice.",
)
async def voice_assistant_query(
    request: Request,
    file: UploadFile = File(..., description="Audio recording (webm, wav, mp3, ogg, m4a)"),
    session_id: Optional[str] = Form(None),
    include_audio: bool = Form(True),
    speaker: Optional[str] = Form(None),
    pace: float = Form(1.0),
    language_override: Optional[str] = Form(None),
    user: Optional[UserProfile] = Depends(get_optional_user),
    auth_service: AuthService = Depends(get_auth_svc),
    service: AssistantService = Depends(get_assistant_service),
) -> AssistantQueryResponse:
    """Full end-to-end voice-to-voice endpoint for web mic testing and future telephony."""
    guest_ip = _get_client_ip(request)
    auth_service.ensure_ai_voice_allowed(user=user, guest_key=guest_ip)
    audio_bytes = await file.read()
    result = await service.handle_voice_query(
        audio_bytes=audio_bytes,
        filename=file.filename or "recording.webm",
        content_type=file.content_type or "audio/webm",
        session_id=session_id,
        include_audio=include_audio,
        speaker=speaker,
        pace=pace,
        language_override=language_override,
    )
    auth_service.record_ai_voice_usage(user=user, guest_key=guest_ip)
    return result


@router.delete(
    "/api/assistant/session/{session_id}",
    summary="Clear Conversation Session Memory",
    description="Resets multi-turn context (active train/station/history) for a session.",
)
async def reset_assistant_session(
    session_id: str = Path(..., description="Session ID to clear"),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Reset a multi-turn conversation session."""
    store = get_session_store(
        ttl_minutes=settings.SESSION_TTL_MINUTES,
        max_turns=settings.SESSION_MAX_TURNS,
    )
    existed = store.clear(session_id)
    return {"session_id": session_id, "cleared": existed}


@router.post(
    "/api/voice/stt",
    response_model=STTResponse,
    summary="Transcribe Speech via Sarvam AI Saaras STT",
    description="Direct endpoint to test Sarvam AI Speech-to-Text for Hindi, Hinglish, and English audio.",
)
async def transcribe_voice_stt(
    request: Request,
    file: UploadFile = File(..., description="Audio file (wav, mp3, webm, ogg, m4a)"),
    language_code: str = Form("unknown", description="BCP-47 code (hi-IN, en-IN) or 'unknown' for auto-detect"),
    user: Optional[UserProfile] = Depends(get_optional_user),
    auth_service: AuthService = Depends(get_auth_svc),
    stt_service: SarvamSTTService = Depends(get_stt_service),
) -> STTResponse:
    """Directly transcribe uploaded audio using Sarvam AI STT."""
    guest_ip = _get_client_ip(request)
    auth_service.ensure_ai_voice_allowed(user=user, guest_key=guest_ip)
    audio_bytes = await file.read()
    transcript, detected_lang, req_id, model_used = await stt_service.transcribe_audio(
        audio_bytes=audio_bytes,
        filename=file.filename or "audio.webm",
        content_type=file.content_type or "audio/webm",
        language_code=language_code,
    )
    auth_service.record_ai_voice_usage(user=user, guest_key=guest_ip)
    return STTResponse(
        request_id=req_id,
        transcript=transcript,
        language_code=detected_lang,
        model=model_used,
    )


@router.post(
    "/api/voice/tts",
    response_model=TTSResponse,
    summary="Synthesize Speech via Sarvam AI Bulbul TTS",
    description="Direct endpoint to test Sarvam AI Text-to-Speech conversion for Hindi, Hinglish, and English text.",
)
async def synthesize_voice_tts(
    request: Request,
    payload: TTSRequest,
    user: Optional[UserProfile] = Depends(get_optional_user),
    auth_service: AuthService = Depends(get_auth_svc),
    settings: Settings = Depends(get_settings),
    tts_service: SarvamTTSService = Depends(get_tts_service),
) -> TTSResponse:
    """Directly synthesize text into base64 audio using Sarvam AI."""
    guest_ip = _get_client_ip(request)
    auth_service.ensure_ai_voice_allowed(user=user, guest_key=guest_ip)
    audio_b64, req_id, speaker_used, sample_rate_used, codec_used = await tts_service.synthesize_speech(
        text=payload.text,
        language_code=payload.language_code,
        speaker=payload.speaker,
        pace=payload.pace,
        sample_rate=payload.sample_rate,
        output_codec=payload.output_codec,
    )
    auth_service.record_ai_voice_usage(user=user, guest_key=guest_ip)
    return TTSResponse(
        request_id=req_id,
        audio_base64=audio_b64,
        audio_format=codec_used,
        sample_rate=sample_rate_used,
        language_code=payload.language_code,
        speaker=speaker_used,
        model=settings.SARVAM_TTS_MODEL,
    )


# ---------------------------------------------------------------------------
# Public Train & Station Search / Live Telemetry (CDN Cache-Control Enabled)
# ---------------------------------------------------------------------------


@router.get(
    "/api/trains/search",
    response_model=List[TrainSearchResult],
    summary="Search Trains by Name or Partial Number",
    description="Lookup Indian Railways trains by name (e.g. 'Malwa', 'Intercity') via RailRadar, optionally filtered by date (YYYY-MM-DD).",
)
async def search_trains(
    response: Response,
    q: str = Query(..., min_length=1, description="Train name or partial number", examples=["InterCity"]),
    limit: int = Query(5, ge=1, le=20),
    date: Optional[str] = Query(None, description="Optional journey date (YYYY-MM-DD) to filter trains running on that day"),
    service: RailwayService = Depends(get_railway_service),
) -> List[TrainSearchResult]:
    """Search trains by name or number."""
    response.headers["Cache-Control"] = "public, max-age=300, s-maxage=3600"
    return await service.search_trains(q, limit=limit, date=date)


@router.get(
    "/api/stations/search",
    response_model=List[StationSearchResult],
    summary="Search Stations by City, Name, or Code",
    description="Resolve Indian Railways station names/cities to official IR station codes via RailRadar.",
)
async def search_stations(
    response: Response,
    q: str = Query(..., min_length=1, description="Station name, city, or code", examples=["Gorakhpur"]),
    limit: int = Query(5, ge=1, le=20),
    service: RailwayService = Depends(get_railway_service),
) -> List[StationSearchResult]:
    """Search stations by name or code."""
    response.headers["Cache-Control"] = "public, max-age=300, s-maxage=3600"
    return await service.search_stations(q, limit=limit)


@router.get(
    "/api/trains/between/{from_station}/{to_station}",
    response_model=TrainsBetweenResponse,
    summary="Find Trains Between Two Stations",
    description="Find trains running between origin and destination (accepts station codes like GKP/BNRS or city names), optionally filtered by journey date (YYYY-MM-DD).",
)
async def trains_between_stations(
    response: Response,
    from_station: str = Path(..., description="Origin station code or city name", examples=["Gorakhpur"]),
    to_station: str = Path(..., description="Destination station code or city name", examples=["Banaras"]),
    live: bool = Query(True, description="Include live running status for each train"),
    metro: bool = Query(True, description="Include co-located metro/city area stations"),
    date: Optional[str] = Query(None, description="Optional journey date (YYYY-MM-DD) to filter trains running on that day"),
    service: RailwayService = Depends(get_railway_service),
) -> TrainsBetweenResponse:
    """Find trains between two stations."""
    response.headers["Cache-Control"] = "public, max-age=60, s-maxage=300"
    return await service.get_trains_between(from_station, to_station, live=live, metro=metro, date=date)


@router.get(
    "/api/trains/simulate/{scenario}",
    response_model=LiveTrainResponse,
    summary="Simulated Train Telemetry for Voice Testing",
    description=(
        "Retrieves pre-configured realistic train telemetry, station milestones, and voice summaries "
        "without requiring live RailRadar API calls. Useful for frontend, voice UI, and offline testing."
    ),
)
async def simulate_train_scenario(
    scenario: str = Path(
        ...,
        description="Scenario type: 'on-time', 'delayed', 'stale', 'estimated'",
        examples=["on-time"],
    ),
    station: Optional[str] = Query(
        None,
        description="Optional station code or name (e.g. 'BPL', 'Bhopal', 'MTJ') to calculate ETA and remaining halts",
        examples=["BPL"],
    ),
    service: RailwayService = Depends(get_railway_service),
) -> LiveTrainResponse:
    """Endpoint to fetch simulated scenario for voice testing."""
    return service.get_simulated_scenario(scenario, target_station=station)


@router.get(
    "/api/trains/{train_number}/live",
    response_model=LiveTrainResponse,
    summary="Get Live Train Running Information",
    description=(
        "Retrieves real-time running status, delays, station milestones, telemetry coordinates, "
        "target station arrival predictions (if queried), and a telephony-ready voice summary."
    ),
    responses={
        200: {"description": "Live train status retrieved successfully"},
        400: {"description": "Invalid train number format"},
        404: {"description": "Train not found or no live schedule available"},
        429: {"description": "RailRadar API rate limit exceeded"},
        502: {"description": "Upstream Railway API error or authentication failure"},
        504: {"description": "Upstream Railway API timeout"},
    },
)
async def get_live_train_status(
    response: Response,
    train_number: str = Path(
        ...,
        description="4 or 5-digit Indian Railways train number (e.g. 12919, 12002)",
        examples=["12919"],
    ),
    station: Optional[str] = Query(
        None,
        description="Optional station code or name (e.g. 'BPL', 'Mathura', 'MTJ') to predict arrival at your station",
        examples=["MTJ"],
    ),
    service: RailwayService = Depends(get_railway_service),
) -> LiveTrainResponse:
    """Endpoint to fetch live train details with optional destination station ETA."""
    response.headers["Cache-Control"] = "public, max-age=15, s-maxage=30, stale-while-revalidate=30"
    return await service.get_live_train_status(train_number, target_station=station)


@router.get(
    "/api/telephony/exotel/endpoint",
    summary="Exotel Dynamic WebSocket Endpoint",
    description=(
        "Returns the bidirectional WebSocket URL (`wss://.../api/telephony/exotel/stream`) "
        "in the JSON format expected by Exotel's Voicebot Applet dynamic endpoint configuration."
    ),
)
async def exotel_dynamic_endpoint(request: Request) -> dict:
    """Return the WebSocket stream URL for Exotel Voicebot Applet."""
    forwarded_proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    ws_scheme = "wss" if forwarded_proto == "https" else "ws"
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return {"url": f"{ws_scheme}://{host}/api/telephony/exotel/stream"}


@router.websocket("/api/telephony/exotel/stream")
async def exotel_voicebot_stream(websocket: WebSocket) -> None:
    """Bidirectional WebSocket endpoint for Exotel Voicebot Applet phone calls."""
    settings = get_settings()
    override = websocket.app.dependency_overrides.get(get_assistant_service)
    if override is not None:
        assistant_service = override()
    else:
        http_client = getattr(websocket.app.state, "http_client", None)
        cache = get_railway_cache(
            default_ttl_seconds=settings.RAILRADAR_CACHE_TTL_SECONDS,
            max_entries=settings.CACHE_MAX_ENTRIES,
        )
        tts_cache = get_tts_cache(default_ttl_seconds=settings.TTS_CACHE_TTL_SECONDS)
        assistant_service = AssistantService(
            settings=settings,
            railway_service=RailwayService(settings=settings, client=http_client, cache=cache),
            tts_service=SarvamTTSService(settings=settings, client=http_client, cache=tts_cache),
            stt_service=SarvamSTTService(settings=settings, client=http_client),
            session_store=get_session_store(
                ttl_minutes=settings.SESSION_TTL_MINUTES,
                max_turns=settings.SESSION_MAX_TURNS,
            ),
        )
    session = ExotelCallSession(
        websocket=websocket,
        assistant_service=assistant_service,
        settings=settings,
    )
    await session.run()
