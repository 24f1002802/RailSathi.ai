"""FastAPI route endpoints for RailSaathi."""

from datetime import datetime, timezone
from pathlib import Path as FilePath
from typing import Optional

from fastapi import APIRouter, Depends, Path, Query
from fastapi.responses import FileResponse

from app.config import Settings, get_settings
from app.models.assistant import (
    AssistantQueryRequest,
    AssistantQueryResponse,
    TTSRequest,
    TTSResponse,
)
from app.models.common import WelcomeResponse
from app.models.health import HealthResponse
from app.models.train import LiveTrainResponse
from app.services.assistant_service import AssistantService
from app.services.cache_service import get_railway_cache
from app.services.railway_service import RailwayService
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


def get_assistant_service(settings: Settings = Depends(get_settings)) -> AssistantService:
    """Dependency provider for AssistantService with shared cache and session memory."""
    railway = get_railway_service(settings=settings)
    session_store = get_session_store(
        ttl_minutes=settings.SESSION_TTL_MINUTES,
        max_turns=settings.SESSION_MAX_TURNS,
    )
    return AssistantService(
        settings=settings,
        railway_service=railway,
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
    description="Interactive web UI to test natural-language queries, live railway telemetry, and Sarvam AI speech output.",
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
        "Uses Gemini LLM to understand intent/train/station, fetches live RailRadar data, "
        "crafts a factual spoken reply, and synthesizes audio via Sarvam AI TTS."
    ),
)
async def query_assistant(
    payload: AssistantQueryRequest,
    service: AssistantService = Depends(get_assistant_service),
) -> AssistantQueryResponse:
    """Process a natural-language user query and return grounded reply + Sarvam TTS audio."""
    return await service.handle_text_query(payload)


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
