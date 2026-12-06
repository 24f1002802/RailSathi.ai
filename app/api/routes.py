"""FastAPI route endpoints for RailSaathi."""

import asyncio
import base64
import logging
import re
from datetime import datetime, timezone
from pathlib import Path as FilePath
from typing import List, Optional
from uuid import uuid4
from xml.sax.saxutils import escape as xml_escape

import httpx
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Path, Query, Request, Response, UploadFile, WebSocket
from fastapi.responses import FileResponse

from app.config import Settings, get_settings
from app.models.assistant import (
    SUPPORTED_INDIAN_LANGUAGES,
    AssistantQueryRequest,
    AssistantQueryResponse,
    STTResponse,
    TTSRequest,
    TTSResponse,
    normalize_sarvam_language_code,
)
from app.models.auth import (
    AuthResponse,
    CheckoutRequest,
    CreateOrderRequest,
    EntitlementStatus,
    GoogleAuthConfigResponse,
    GoogleAuthRequest,
    LoginRequest,
    PaymentConfigResponse,
    PaymentOrderResponse,
    RegisterRequest,
    SubscriptionPlanInfo,
    UserProfile,
)
from app.models.common import WelcomeResponse
from app.models.health import HealthResponse
from app.models.telephony import (
    CallListResponse,
    CallStatusRecord,
    OutboundCallRequest,
    OutboundCallResponse,
)
from app.models.train import (
    CoachPulseReportRequest,
    CoachPulseResponse,
    LiveTrainResponse,
    ScannedTicketInfo,
    StationSearchResult,
    TrainsBetweenResponse,
    TrainSearchResult,
)
from app.services.assistant_service import AssistantService
from app.services.auth_service import AuthService, InvalidCredentialsError, get_auth_service
from app.services.cache_service import get_railway_cache, get_tts_cache
from app.services.coach_pulse_service import CoachPulseService, get_coach_pulse_service
from app.services.exotel_service import ExotelCallSession
from app.services.llm_service import LLMService
from app.services.outbound_call_service import OutboundCallService
from app.services.railway_service import (
    InvalidTrainNumberError,
    RailwayService,
    RailwayServiceError,
    TrainNotFoundError,
)
from app.services.sarvam_stt_service import SarvamSTTService
from app.services.sarvam_tts_service import SarvamTTSService
from app.services.session_service import get_session_store

router = APIRouter()
STATIC_DIR = FilePath(__file__).resolve().parent.parent / "static"


def _get_pooled_http_client(request: Request) -> Optional[httpx.AsyncClient]:
    """Return shared httpx.AsyncClient initialized in lifespan, if available."""
    return getattr(request.app.state, "http_client", None)


MAX_AUDIO_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB


def _get_client_ip(request: Request) -> str:
    cfg = get_settings()
    forwarded = (
        request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if cfg.TRUST_PROXY_HEADERS
        else ""
    )
    return forwarded or (request.client.host if request.client else "unknown")


def get_auth_svc(settings: Settings = Depends(get_settings)) -> AuthService:
    """Dependency provider for AuthService."""
    return get_auth_service(settings=settings)


def get_llm_service(settings: Settings = Depends(get_settings)) -> LLMService:
    """Dependency provider for Gemini LLMService (NLU & Ticket Vision OCR)."""
    return LLMService(settings=settings)


def get_coach_pulse_svc(settings: Settings = Depends(get_settings)) -> CoachPulseService:
    """Dependency provider for CoachPulseService."""
    return get_coach_pulse_service(settings=settings)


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


def get_outbound_call_service(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> OutboundCallService:
    """Dependency provider for OutboundCallService."""
    return OutboundCallService(
        settings=settings,
        railway_service=get_railway_service(request=request, settings=settings),
        tts_service=get_tts_service(request=request, settings=settings),
        client=_get_pooled_http_client(request),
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


@router.post("/", include_in_schema=False)
async def twilio_root_post_fallback(
    request: Request,
    settings: Settings = Depends(get_settings),
    tts_service: SarvamTTSService = Depends(get_tts_service),
) -> Response:
    """Handle Twilio POST webhooks pointed at the root domain cleanly."""
    return await twilio_inbound_call(request=request, settings=settings, tts_service=tts_service)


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


@router.get("/sw.js", include_in_schema=False)
async def service_worker_js() -> FileResponse:
    """Serve PWA service worker from root scope for offline tunnel caching."""
    return FileResponse(
        STATIC_DIR / "sw.js",
        media_type="application/javascript",
        headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
    )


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
    "/api/auth/google/config",
    response_model=GoogleAuthConfigResponse,
    summary="Get Google Sign-In Config & Account Options",
)
async def get_google_auth_config(
    auth_service: AuthService = Depends(get_auth_svc),
) -> GoogleAuthConfigResponse:
    """Return Google OAuth config and (in local dev) available user email accounts."""
    return GoogleAuthConfigResponse(**auth_service.get_google_auth_config())


@router.post(
    "/api/auth/google",
    response_model=AuthResponse,
    summary="Sign In with Google Account",
)
async def google_login_user(
    request: Request,
    payload: GoogleAuthRequest,
    auth_service: AuthService = Depends(get_auth_svc),
) -> AuthResponse:
    """Authenticate via Google OAuth token or validated Google email + password in dev."""
    return await auth_service.login_with_google(
        id_token=payload.id_token,
        access_token=payload.access_token,
        email=payload.email,
        password=payload.password,
        name=payload.name,
        http_client=_get_pooled_http_client(request),
    )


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


@router.get(
    "/api/subscriptions/payment-config",
    response_model=PaymentConfigResponse,
    summary="Get Subscription Payment Gateway Config & Methods",
)
async def get_subscription_payment_config(
    auth_service: AuthService = Depends(get_auth_svc),
) -> PaymentConfigResponse:
    """Return Razorpay configuration readiness and supported payment methods."""
    return PaymentConfigResponse(**auth_service.get_payment_config())


@router.post(
    "/api/subscriptions/create-order",
    response_model=PaymentOrderResponse,
    summary="Create Real Razorpay Payment Order for Pro Plan",
)
async def create_subscription_payment_order(
    request: Request,
    payload: CreateOrderRequest,
    user: UserProfile = Depends(get_required_user),
    auth_service: AuthService = Depends(get_auth_svc),
) -> PaymentOrderResponse:
    """Create a Razorpay order for real UPI / Card / NetBanking / Wallet payment."""
    return await auth_service.create_payment_order(
        user=user,
        plan_id=payload.plan_id,
        payment_method=payload.payment_method,
        http_client=_get_pooled_http_client(request),
    )


@router.post(
    "/api/subscriptions/checkout",
    response_model=UserProfile,
    summary="Verify Real Payment & Activate Pro Subscription",
)
async def checkout_subscription(
    request: Request,
    payload: CheckoutRequest,
    user: UserProfile = Depends(get_required_user),
    auth_service: AuthService = Depends(get_auth_svc),
) -> UserProfile:
    """Verify real Razorpay payment signature & status and activate RailSaathi Pro."""
    return await auth_service.verify_and_activate_subscription(
        user_id=user.id,
        payload=payload,
        http_client=_get_pooled_http_client(request),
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
    if not audio_bytes or len(audio_bytes) > MAX_AUDIO_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="Audio recording must be non-empty and under 10 MB.")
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
    if not audio_bytes or len(audio_bytes) > MAX_AUDIO_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="Audio file must be non-empty and under 10 MB.")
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


def _station_matches_live_route(station_query: Optional[str], live_train: LiveTrainResponse) -> bool:
    """Return True if station_query matches any stop code/name on live_train."""
    if not station_query:
        return False
    raw = station_query.strip()
    paren_match = re.search(r"\(([A-Za-z]{2,5})\)", raw)
    code_candidates = set()
    if paren_match:
        code_candidates.add(paren_match.group(1).upper())
    if re.fullmatch(r"[A-Za-z]{2,5}", raw):
        code_candidates.add(raw.upper())

    stopwords = {"jn", "junction", "terminus", "cantt", "central", "road", "city", "town", "station"}
    cleaned_name = re.sub(r"\([^)]*\)", " ", raw.lower())
    cleaned_words = [
        w for w in re.findall(r"[a-z]{3,}", cleaned_name) if w not in stopwords
    ]
    cleaned_phrase = " ".join(cleaned_words).strip()

    route_candidates = []
    for st in live_train.all_stations or []:
        route_candidates.append(((st.station_code or "").upper(), (st.station_name or "").lower()))
    if live_train.journey_overview:
        ov = live_train.journey_overview
        if ov.origin_station_code or ov.origin_station_name:
            route_candidates.append(((ov.origin_station_code or "").upper(), (ov.origin_station_name or "").lower()))
        if ov.destination_station_code or ov.destination_station_name:
            route_candidates.append(((ov.destination_station_code or "").upper(), (ov.destination_station_name or "").lower()))

    for r_code, r_name in route_candidates:
        if r_code and r_code in code_candidates:
            return True
        if cleaned_phrase and len(cleaned_phrase) >= 3 and r_name:
            if cleaned_phrase in r_name or r_name in cleaned_phrase:
                return True
        if cleaned_words and r_name:
            r_words = set(re.findall(r"[a-z]{4,}", r_name)) - stopwords
            if any(w in r_words for w in cleaned_words if len(w) >= 4):
                return True
    return False


@router.post(
    "/api/tickets/scan",
    response_model=ScannedTicketInfo,
    summary="Scan Physical Ticket or Platform Board Photo (Gemini Vision)",
    description="Upload a photo of a printed IRCTC ticket or station indicator board to extract and verify train number, stations, and coach/seat.",
)
async def scan_ticket_image(
    file: UploadFile = File(..., description="Ticket or board image (jpeg, png, webp)"),
    llm_service: LLMService = Depends(get_llm_service),
    railway_service: RailwayService = Depends(get_railway_service),
) -> ScannedTicketInfo:
    """Extract and validate structured train & route info from an uploaded ticket/board image."""
    content_type = (file.content_type or "image/jpeg").split(";", 1)[0].strip().lower()
    if not content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="Please upload a valid image file (JPEG, PNG, or WEBP).")
    image_bytes = await file.read()
    if not image_bytes or len(image_bytes) > 8 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image must be non-empty and under 8 MB.")

    scanned = LLMService.sanitize_scanned_ticket(
        await llm_service.extract_ticket_from_image(image_bytes=image_bytes, mime_type=content_type)
    )

    if not scanned.is_valid_ticket_or_board:
        raise HTTPException(
            status_code=422,
            detail=scanned.rejection_reason
            or "This image does not look like a legible Indian Railways ticket or station board. Not added to history.",
        )

    if not scanned.train_number:
        raise HTTPException(
            status_code=422,
            detail=scanned.rejection_reason
            or "No valid 4 or 5-digit Indian Railways train number was found in this image. Not added to history.",
        )

    if not scanned.from_station or not scanned.to_station:
        raise HTTPException(
            status_code=422,
            detail="Image does not contain valid From and To railway station details (proper route address required). Not added to history.",
        )

    if (railway_service.settings.RAILRADAR_API_KEY or "").strip():
        try:
            live = await railway_service.get_live_train_status(scanned.train_number)
            if live.all_stations:
                from_ok = _station_matches_live_route(scanned.from_station, live)
                to_ok = _station_matches_live_route(scanned.to_station, live)
                if not from_ok and not to_ok:
                    raise HTTPException(
                        status_code=422,
                        detail=(
                            f"Scanned stations ({scanned.from_station} → {scanned.to_station}) do not match "
                            f"Train {scanned.train_number} ({live.train_name}) on Indian Railways. "
                            "Wrong or mismatched ticket information was not saved to history."
                        ),
                    )
            scanned.verified_by_railway = True
            if not scanned.train_name and live.train_name:
                scanned.train_name = live.train_name
        except (TrainNotFoundError, InvalidTrainNumberError):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Train number {scanned.train_number} does not exist in Indian Railways records. "
                    "Wrong information was not saved to history."
                ),
            )
        except RailwayServiceError as exc:
            logging.getLogger(__name__).debug("Skipping RailRadar verification on ticket scan: %s", exc.message)

    return scanned


@router.get(
    "/api/trains/{train_number}/coach-pulse",
    response_model=CoachPulseResponse,
    summary="Get Live Crowd-Sourced Coach Comfort Pulse",
)
async def get_train_coach_pulse(
    train_number: str = Path(..., description="4 or 5-digit Indian Railways train number"),
    service: RailwayService = Depends(get_railway_service),
    pulse_service: CoachPulseService = Depends(get_coach_pulse_svc),
) -> CoachPulseResponse:
    """Fetch aggregated passenger comfort reports (crowd, AC, water) for a train."""
    valid_no = service.validate_train_number(train_number)
    return pulse_service.get_pulse(valid_no)


@router.post(
    "/api/trains/{train_number}/coach-pulse",
    response_model=CoachPulseResponse,
    summary="Submit Live Coach Comfort Pulse Report",
)
async def submit_train_coach_pulse(
    payload: CoachPulseReportRequest,
    train_number: str = Path(..., description="4 or 5-digit Indian Railways train number"),
    service: RailwayService = Depends(get_railway_service),
    pulse_service: CoachPulseService = Depends(get_coach_pulse_svc),
) -> CoachPulseResponse:
    """Record a 1-tap passenger coach crowd/AC/water report for a train."""
    valid_no = service.validate_train_number(train_number)
    return pulse_service.submit_report(valid_no, payload)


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
    cfg = get_settings()
    proto_hdr = (request.headers.get("x-forwarded-proto") or "").split(",")[0].strip().lower()
    forwarded_proto = proto_hdr if proto_hdr in {"http", "https"} else request.url.scheme
    ws_scheme = "wss" if forwarded_proto == "https" else "ws"
    host = (
        request.headers.get("x-forwarded-host")
        if cfg.TRUST_PROXY_HEADERS
        else None
    ) or request.headers.get("host") or request.url.netloc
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


# ---------------------------------------------------------------------------
# Outbound "Call Me with Train Status" Telephony Endpoints
# ---------------------------------------------------------------------------


def _build_base_url(request: Request) -> str:
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}"


@router.post(
    "/api/telephony/call-status",
    response_model=OutboundCallResponse,
    summary="Call User Phone with Live Train Status",
    description=(
        "Fetches live train status from RailRadar, synthesizes speech via Sarvam TTS, "
        "and places an outbound phone call via Exotel or Twilio (or returns a simulated preview if unconfigured)."
    ),
)
async def call_user_with_train_status(
    request: Request,
    payload: OutboundCallRequest,
    service: OutboundCallService = Depends(get_outbound_call_service),
) -> OutboundCallResponse:
    """Initiate an outbound phone call to speak live train status to the user."""
    return await service.initiate_status_call(
        payload=payload,
        base_url=_build_base_url(request),
    )


@router.get(
    "/api/telephony/calls",
    response_model=CallListResponse,
    summary="List Recent Outbound Train-Status Calls",
)
async def list_outbound_calls(
    limit: int = Query(20, ge=1, le=100),
    service: OutboundCallService = Depends(get_outbound_call_service),
) -> CallListResponse:
    """Return recent outbound train-status call records."""
    return CallListResponse(calls=service.list_recent_calls(limit=limit))


@router.get(
    "/api/telephony/calls/{call_id}",
    response_model=CallStatusRecord,
    summary="Get Outbound Call Status",
)
async def get_outbound_call_status(
    call_id: str = Path(..., description="Call ID returned by /api/telephony/call-status"),
    service: OutboundCallService = Depends(get_outbound_call_service),
) -> CallStatusRecord:
    """Retrieve the current status of an outbound train-status call."""
    rec = service.get_call_status(call_id)
    if not rec:
        raise HTTPException(status_code=404, detail=f"Call '{call_id}' not found.")
    return rec


@router.api_route(
    "/api/telephony/twilio/twiml/{call_id}",
    methods=["GET", "POST"],
    summary="TwiML / Voice Script for Outbound Train Status Call",
)
async def outbound_call_twiml(
    request: Request,
    call_id: str = Path(..., description="Call ID"),
    service: OutboundCallService = Depends(get_outbound_call_service),
) -> Response:
    """Return XML voice instructions (<Play> or <Say>) for Twilio/Exotel."""
    xml_body = service.build_twiml_response(call_id=call_id, base_url=_build_base_url(request))
    return Response(content=xml_body, media_type="application/xml")


@router.get(
    "/api/telephony/audio/{call_id}.wav",
    summary="Serve Synthesized 8kHz WAV Audio for Outbound Call",
)
async def outbound_call_audio(
    call_id: str = Path(..., description="Call ID"),
) -> Response:
    """Serve cached or in-flight 8kHz WAV audio for telephony <Play>."""
    wav_bytes = await OutboundCallService.resolve_audio(call_id)
    if not wav_bytes:
        raise HTTPException(status_code=404, detail="Call audio not found or expired.")
    return Response(content=wav_bytes, media_type="audio/wav")


@router.post(
    "/api/telephony/status-callback/{call_id}",
    summary="Exotel/Twilio Call Status Webhook",
)
async def outbound_call_status_callback(
    request: Request,
    call_id: str = Path(..., description="Call ID"),
    service: OutboundCallService = Depends(get_outbound_call_service),
) -> dict:
    """Receive asynchronous call status updates (ringing, in-progress, completed, failed) from Exotel/Twilio."""
    form = await request.form()
    raw_status = str(form.get("CallStatus") or form.get("Status") or "").strip().lower()
    raw_duration = form.get("CallDuration") or form.get("Duration")
    call_sid = str(form.get("CallSid") or form.get("Sid") or "").strip() or None

    duration_int: Optional[int] = None
    if raw_duration is not None and str(raw_duration).strip().isdigit():
        duration_int = int(str(raw_duration).strip())

    if not raw_status:
        raw_status = "updated"

    updated = service.update_call_status(
        call_id=call_id,
        status=raw_status,
        duration_seconds=duration_int,
        provider_call_sid=call_sid,
    )
    if not updated:
        raise HTTPException(status_code=404, detail=f"Call '{call_id}' not found.")
    return {"call_id": call_id, "status": updated.status, "duration_seconds": updated.duration_seconds}


# ---------------------------------------------------------------------------
# Inbound Twilio Voicebot (User Calls In -> Sarvam TTS + Gemini + RailRadar)
# ---------------------------------------------------------------------------


def _effective_telephony_base_url(request: Request, settings: Settings) -> str:
    return (settings.PUBLIC_BASE_URL or _build_base_url(request)).rstrip("/")


async def _synthesize_and_cache_twiml_prompt(
    *,
    audio_key: str,
    text: str,
    language_code: str,
    tts_service: SarvamTTSService,
    sample_rate: int,
    base_url: str,
    tts_timeout: float = 3.5,
) -> str:
    """Return <Play>...</Play> using Sarvam TTS WAV audio, or <Say> fallback on timeout/error."""
    if tts_service.is_configured:
        try:
            if not OutboundCallService.get_cached_audio(audio_key):
                audio_b64, _req_id, _spk, _sr, _codec = await asyncio.wait_for(
                    tts_service.synthesize_speech(
                        text=text,
                        language_code=language_code,
                        sample_rate=sample_rate,
                        output_codec="wav",
                    ),
                    timeout=tts_timeout,
                )
                OutboundCallService.cache_audio(audio_key, base64.b64decode(audio_b64))
            audio_url = xml_escape(f"{base_url}/api/telephony/audio/{audio_key}.wav")
            return f"<Play>{audio_url}</Play>"
        except Exception:
            pass
    return f'<Say language="{xml_escape(language_code)}">{xml_escape(text)}</Say>'


@router.api_route(
    "/api/telephony/twilio/inbound",
    methods=["GET", "POST"],
    summary="Twilio Inbound Call Webhook (Plays Sarvam Welcome & Gathers Speech/DTMF)",
)
async def twilio_inbound_call(
    request: Request,
    settings: Settings = Depends(get_settings),
    tts_service: SarvamTTSService = Depends(get_tts_service),
) -> Response:
    """Handle an incoming Twilio phone call: greet in Sarvam Hindi voice and listen for train query."""
    base_url = _effective_telephony_base_url(request, settings)
    gather_action = xml_escape(f"{base_url}/api/telephony/twilio/gather")

    # Kick off non-blocking background TTS synthesis so /inbound always returns TwiML in <10ms
    prompts = (
        ("inbound-welcome", settings.EXOTEL_WELCOME_TEXT),
        ("inbound-timeout", "कोई इनपुट नहीं मिला। कृपया दोबारा कॉल करें। धन्यवाद।"),
        ("inbound-followup", "कोई और सवाल हो तो बोलें, अन्यथा कॉल काट सकते हैं।"),
        ("inbound-busy", "क्षमा करें, जानकारी लाने में समय लग रहा है। कृपया ट्रेन नंबर दोबारा बोलें या कीपैड पर दबाएं।"),
    )
    if tts_service.is_configured:
        for audio_key, prompt_text in prompts:
            OutboundCallService.start_background_audio_synthesis(
                audio_id=audio_key,
                text=prompt_text,
                language_code="hi-IN",
                tts_service=tts_service,
                sample_rate=settings.EXOTEL_SAMPLE_RATE,
            )
        welcome_prompt = f"<Play>{xml_escape(f'{base_url}/api/telephony/audio/inbound-welcome.wav')}</Play>"
        timeout_prompt = f"<Play>{xml_escape(f'{base_url}/api/telephony/audio/inbound-timeout.wav')}</Play>"
    else:
        welcome_prompt = f'<Say language="hi-IN">{xml_escape(prompts[0][1])}</Say>'
        timeout_prompt = f'<Say language="hi-IN">{xml_escape(prompts[1][1])}</Say>'

    xml_body = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        f'<Gather input="speech dtmf" language="hi-IN" speechTimeout="auto" timeout="7" numDigits="5" action="{gather_action}" method="POST">'
        f"{welcome_prompt}"
        "</Gather>"
        f"{timeout_prompt}"
        "</Response>"
    )
    return Response(content=xml_body, media_type="application/xml")


@router.post(
    "/api/telephony/twilio/gather",
    summary="Twilio Inbound Speech/DTMF Gather Handler (Replies in Sarvam Voice)",
)
async def twilio_inbound_gather(
    request: Request,
    settings: Settings = Depends(get_settings),
    assistant: AssistantService = Depends(get_assistant_service),
    tts_service: SarvamTTSService = Depends(get_tts_service),
) -> Response:
    """Process caller speech or keypad digits via Gemini + RailRadar and reply using Sarvam TTS."""
    form = await request.form()
    call_sid = str(form.get("CallSid") or f"TWILIO-{uuid4().hex[:8]}").strip()
    speech_result = str(form.get("SpeechResult") or "").strip()
    digits = str(form.get("Digits") or "").strip()

    base_url = _effective_telephony_base_url(request, settings)
    gather_action = xml_escape(f"{base_url}/api/telephony/twilio/gather")

    # Pass bare digits directly so AssistantService hits the 0ms numeric fast-path
    query_text = speech_result or (digits if digits else "")
    if not query_text:
        reprompt = await _synthesize_and_cache_twiml_prompt(
            audio_key="inbound-reprompt",
            text="क्षमा करें, मैं समझ नहीं पाई। कृपया अपनी ट्रेन का नंबर बोलें या कीपैड पर दबाएं।",
            language_code="hi-IN",
            tts_service=tts_service,
            sample_rate=settings.EXOTEL_SAMPLE_RATE,
            base_url=base_url,
        )
        xml_body = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<Response>"
            f'<Gather input="speech dtmf" language="hi-IN" speechTimeout="auto" timeout="7" numDigits="5" action="{gather_action}" method="POST">'
            f"{reprompt}"
            "</Gather>"
            "</Response>"
        )
        return Response(content=xml_body, media_type="application/xml")

    is_bare_number = bool(re.match(r"^\s*\d{4,5}[!.,?।]*\s*$", query_text))
    lang_override: Optional[str] = None
    if digits or is_bare_number:
        store = getattr(assistant, "session_store", None)
        session_ctx = store.get(call_sid) if store is not None else None
        prior_raw = getattr(session_ctx, "last_language", None)
        prior_lang = normalize_sarvam_language_code(prior_raw) if isinstance(prior_raw, str) else None
        lang_override = prior_lang or "hi-IN"

    timed_out_or_failed = False
    try:
        res = await asyncio.wait_for(
            assistant.handle_text_query(
                AssistantQueryRequest(
                    text=query_text,
                    include_audio=False,
                    language_override=lang_override,
                    session_id=call_sid,
                )
            ),
            timeout=6.5,
        )
        reply_text = res.reply_text
        reply_lang = res.language_code or "hi-IN"
    except Exception:
        timed_out_or_failed = True
        reply_text = "क्षमा करें, जानकारी लाने में समय लग रहा है। कृपया ट्रेन नंबर दोबारा बोलें या कीपैड पर दबाएं।"
        reply_lang = "hi-IN"

    audio_key = "inbound-busy" if timed_out_or_failed else f"inbound-{uuid4().hex[:12]}"
    if timed_out_or_failed:
        reply_prompt = await _synthesize_and_cache_twiml_prompt(
            audio_key="inbound-busy",
            text=reply_text,
            language_code=reply_lang,
            tts_service=tts_service,
            sample_rate=settings.EXOTEL_SAMPLE_RATE,
            base_url=base_url,
            tts_timeout=3.5,
        )
    elif tts_service.is_configured:
        OutboundCallService.start_background_audio_synthesis(
            audio_id=audio_key,
            text=reply_text,
            language_code=reply_lang,
            tts_service=tts_service,
            sample_rate=settings.EXOTEL_SAMPLE_RATE,
        )
        reply_prompt = f"<Play>{xml_escape(f'{base_url}/api/telephony/audio/{audio_key}.wav')}</Play>"
    else:
        reply_prompt = f'<Say language="{xml_escape(reply_lang)}">{xml_escape(reply_text)}</Say>'

    if OutboundCallService.get_cached_audio("inbound-followup") is not None:
        followup_prompt = f"<Play>{xml_escape(f'{base_url}/api/telephony/audio/inbound-followup.wav')}</Play>"
    else:
        followup_prompt = '<Say language="hi-IN">कोई और सवाल हो तो बोलें, अन्यथा कॉल काट सकते हैं।</Say>'

    xml_body = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<Response>"
        f"{reply_prompt}"
        f'<Gather input="speech dtmf" language="hi-IN" speechTimeout="auto" timeout="6" numDigits="5" action="{gather_action}" method="POST">'
        f"{followup_prompt}"
        "</Gather>"
        "</Response>"
    )
    return Response(content=xml_body, media_type="application/xml")
