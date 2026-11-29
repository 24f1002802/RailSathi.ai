"""FastAPI route endpoints for RailSaathi."""

from datetime import datetime, timezone
from pathlib import Path as FilePath
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Path, Query, Request, UploadFile, WebSocket
from fastapi.responses import FileResponse

from app.config import Settings, get_settings
from app.models.assistant import (
    AssistantQueryRequest,
    AssistantQueryResponse,
    STTResponse,
    TTSRequest,
    TTSResponse,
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
from app.services.cache_service import get_railway_cache
from app.services.exotel_service import ExotelCallSession
from app.services.railway_service import RailwayService
from app.services.sarvam_stt_service import SarvamSTTService
from app.services.sarvam_tts_service import SarvamTTSService
from app.services.session_service import get_session_store

router = APIRouter()
STATIC_DIR = FilePath(__file__).resolve().parent.parent / "static"


def get_railway_service(settings: Settings = Depends(get_settings)) -> RailwayService:
    """Dependency provider for RailwayService with shared TTL cache."""
    cache = get_railway_cache(default_ttl_seconds=settings.RAILRADAR_CACHE_TTL_SECONDS)
    return RailwayService(settings=settings, cache=cache)


def get_tts_service(settings: Settings = Depends(get_settings)) -> SarvamTTSService:
    """Dependency provider for SarvamTTSService."""
    return SarvamTTSService(settings=settings)


def get_stt_service(settings: Settings = Depends(get_settings)) -> SarvamSTTService:
    """Dependency provider for SarvamSTTService."""
    return SarvamSTTService(settings=settings)


def get_assistant_service(settings: Settings = Depends(get_settings)) -> AssistantService:
    """Dependency provider for AssistantService with shared cache, STT, TTS, and session memory."""
    railway = get_railway_service(settings=settings)
    session_store = get_session_store(
        ttl_minutes=settings.SESSION_TTL_MINUTES,
        max_turns=settings.SESSION_MAX_TURNS,
    )
    return AssistantService(
        settings=settings,
        railway_service=railway,
        tts_service=get_tts_service(settings=settings),
        stt_service=get_stt_service(settings=settings),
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
    summary="Voice Testing Web Console",
    description="Interactive web UI to test mic voice input, natural-language queries, live telemetry, and Sarvam AI speech output.",
)
async def voice_testing_ui() -> FileResponse:
    """Serve the Voice Testing UI HTML single-page console."""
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
    payload: AssistantQueryRequest,
    service: AssistantService = Depends(get_assistant_service),
) -> AssistantQueryResponse:
    """Process a natural-language user query and return grounded reply + Sarvam TTS audio."""
    return await service.handle_text_query(payload)


@router.post(
    "/api/assistant/voice",
    response_model=AssistantQueryResponse,
    summary="Voice-to-Voice Assistant (Mic Audio In -> Sarvam STT -> Gemini + RailRadar -> Sarvam TTS Out)",
    description="Upload recorded microphone audio to transcribe via Sarvam STT, resolve railway query, and reply in voice.",
)
async def voice_assistant_query(
    file: UploadFile = File(..., description="Audio recording (webm, wav, mp3, ogg, m4a)"),
    session_id: Optional[str] = Form(None),
    include_audio: bool = Form(True),
    speaker: Optional[str] = Form(None),
    pace: float = Form(1.0),
    language_override: Optional[str] = Form(None),
    service: AssistantService = Depends(get_assistant_service),
) -> AssistantQueryResponse:
    """Full end-to-end voice-to-voice endpoint for web mic testing and future telephony."""
    audio_bytes = await file.read()
    return await service.handle_voice_query(
        audio_bytes=audio_bytes,
        filename=file.filename or "recording.webm",
        content_type=file.content_type or "audio/webm",
        session_id=session_id,
        include_audio=include_audio,
        speaker=speaker,
        pace=pace,
        language_override=language_override,
    )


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
    file: UploadFile = File(..., description="Audio file (wav, mp3, webm, ogg, m4a)"),
    language_code: str = Form("unknown", description="BCP-47 code (hi-IN, en-IN) or 'unknown' for auto-detect"),
    stt_service: SarvamSTTService = Depends(get_stt_service),
) -> STTResponse:
    """Directly transcribe uploaded audio using Sarvam AI STT."""
    audio_bytes = await file.read()
    transcript, detected_lang, req_id, model_used = await stt_service.transcribe_audio(
        audio_bytes=audio_bytes,
        filename=file.filename or "audio.webm",
        content_type=file.content_type or "audio/webm",
        language_code=language_code,
    )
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
    payload: TTSRequest,
    settings: Settings = Depends(get_settings),
    tts_service: SarvamTTSService = Depends(get_tts_service),
) -> TTSResponse:
    """Directly synthesize text into base64 audio using Sarvam AI."""
    audio_b64, req_id, speaker_used, sample_rate_used, codec_used = await tts_service.synthesize_speech(
        text=payload.text,
        language_code=payload.language_code,
        speaker=payload.speaker,
        pace=payload.pace,
        sample_rate=payload.sample_rate,
        output_codec=payload.output_codec,
    )
    return TTSResponse(
        request_id=req_id,
        audio_base64=audio_b64,
        audio_format=codec_used,
        sample_rate=sample_rate_used,
        language_code=payload.language_code,
        speaker=speaker_used,
        model=settings.SARVAM_TTS_MODEL,
    )


@router.get(
    "/api/trains/search",
    response_model=List[TrainSearchResult],
    summary="Search Trains by Name or Partial Number",
    description="Lookup Indian Railways trains by name (e.g. 'Malwa', 'Intercity') via RailRadar.",
)
async def search_trains(
    q: str = Query(..., min_length=1, description="Train name or partial number", examples=["InterCity"]),
    limit: int = Query(5, ge=1, le=20),
    service: RailwayService = Depends(get_railway_service),
) -> List[TrainSearchResult]:
    """Search trains by name or number."""
    return await service.search_trains(q, limit=limit)


@router.get(
    "/api/stations/search",
    response_model=List[StationSearchResult],
    summary="Search Stations by City, Name, or Code",
    description="Resolve Indian Railways station names/cities to official IR station codes via RailRadar.",
)
async def search_stations(
    q: str = Query(..., min_length=1, description="Station name, city, or code", examples=["Gorakhpur"]),
    limit: int = Query(5, ge=1, le=20),
    service: RailwayService = Depends(get_railway_service),
) -> List[StationSearchResult]:
    """Search stations by name or code."""
    return await service.search_stations(q, limit=limit)


@router.get(
    "/api/trains/between/{from_station}/{to_station}",
    response_model=TrainsBetweenResponse,
    summary="Find Trains Between Two Stations",
    description="Find trains running between origin and destination (accepts station codes like GKP/BNRS or city names).",
)
async def trains_between_stations(
    from_station: str = Path(..., description="Origin station code or city name", examples=["Gorakhpur"]),
    to_station: str = Path(..., description="Destination station code or city name", examples=["Banaras"]),
    live: bool = Query(True, description="Include live running status for each train"),
    metro: bool = Query(True, description="Include co-located metro/city area stations"),
    service: RailwayService = Depends(get_railway_service),
) -> TrainsBetweenResponse:
    """Find trains between two stations."""
    return await service.get_trains_between(from_station, to_station, live=live, metro=metro)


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
    assistant_service = override() if override is not None else get_assistant_service(settings=settings)
    session = ExotelCallSession(
        websocket=websocket,
        assistant_service=assistant_service,
        settings=settings,
    )
    await session.run()
