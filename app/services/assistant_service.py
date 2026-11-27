"""End-to-end Assistant Orchestrator connecting Gemini NLU, RailRadar data, Session memory, and Sarvam AI TTS."""

import logging
from typing import Optional
from uuid import uuid4

from app.config import Settings, get_settings
from app.models.assistant import AssistantQueryRequest, AssistantQueryResponse
from app.models.train import LiveTrainResponse
from app.services.llm_service import LLMService
from app.services.railway_service import RailwayService, RailwayServiceError
from app.services.sarvam_tts_service import (
    SarvamConfigurationError,
    SarvamTTSError,
    SarvamTTSService,
)
from app.services.session_service import SessionStore, get_session_store

logger = logging.getLogger(__name__)


class AssistantService:
    """Coordinates text understanding (Gemini) -> live train fetch (RailRadar) -> voice output (Sarvam)."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        llm_service: Optional[LLMService] = None,
        railway_service: Optional[RailwayService] = None,
        tts_service: Optional[SarvamTTSService] = None,
        session_store: Optional[SessionStore] = None,
    ):
        self.settings = settings or get_settings()
        self.llm_service = llm_service or LLMService(settings=self.settings)
        self.railway_service = railway_service or RailwayService(settings=self.settings)
        self.tts_service = tts_service or SarvamTTSService(settings=self.settings)
        self.session_store = session_store or get_session_store(
            ttl_minutes=self.settings.SESSION_TTL_MINUTES,
            max_turns=self.settings.SESSION_MAX_TURNS,
        )

    async def handle_text_query(self, request: AssistantQueryRequest) -> AssistantQueryResponse:
        """Process natural-language text query with session memory and return grounded text + Sarvam audio."""
        session_id = (request.session_id or "").strip() or uuid4().hex
        session_ctx = self.session_store.get_or_create(session_id)

        # 1. Understand intent, train number, station, and language using Gemini + Session context
        parsed_intent = await self.llm_service.parse_user_query(
            request.text,
            session_context=session_ctx,
        )

        # Defensive carry-forward if intent resolved to live/eta without train_number
        if (
            parsed_intent.intent in ("live_status", "station_eta")
            and not parsed_intent.train_number
            and session_ctx.last_train_number
        ):
            parsed_intent.train_number = session_ctx.last_train_number

        train_data: Optional[LiveTrainResponse] = None
        railway_error_msg: Optional[str] = None

        # 2. Fetch real-time railway telemetry if a valid intent & train number were extracted
        if parsed_intent.intent in ("live_status", "station_eta") and parsed_intent.train_number:
            try:
                train_data = await self.railway_service.get_live_train_status(
                    train_number=parsed_intent.train_number,
                    target_station=parsed_intent.target_station,
                )
            except RailwayServiceError as exc:
                logger.warning(
                    "RailwayService lookup failed for train %s: %s",
                    parsed_intent.train_number,
                    exc.message,
                )
                railway_error_msg = exc.message

        # 3. Generate natural spoken reply grounded strictly in RailRadar data (or polite error/clarification)
        reply_text = await self.llm_service.generate_spoken_reply(
            user_text=request.text,
            parsed_intent=parsed_intent,
            train_data=train_data,
            error_message=railway_error_msg,
            session_context=session_ctx,
        )

        # Save turn into session memory
        self.session_store.record_turn(
            session_id=session_id,
            user_text=request.text,
            assistant_reply=reply_text,
            train_number=parsed_intent.train_number,
            target_station=parsed_intent.target_station,
            language=parsed_intent.detected_language,
        )

        # Determine TTS language
        tts_language = request.language_override or parsed_intent.tts_language_code

        # 4. Synthesize speech via Sarvam AI TTS (if requested)
        audio_base64: Optional[str] = None
        audio_format: Optional[str] = None
        audio_sample_rate: Optional[int] = None
        tts_status = "skipped_disabled"
        tts_error: Optional[str] = None

        if request.include_audio:
            try:
                audio_b64, _req_id, _speaker, sample_rate, codec = await self.tts_service.synthesize_speech(
                    text=reply_text,
                    language_code=tts_language,
                    speaker=request.speaker,
                    pace=request.pace,
                )
                audio_base64 = audio_b64
                audio_format = codec
                audio_sample_rate = sample_rate
                tts_status = "success"
            except SarvamConfigurationError as exc:
                logger.info("Sarvam TTS skipped: %s", exc.message)
                tts_status = "skipped_no_api_key"
                tts_error = exc.message
            except SarvamTTSError as exc:
                logger.error("Sarvam TTS synthesis failed: %s", exc.message)
                tts_status = "failed"
                tts_error = exc.message

        return AssistantQueryResponse(
            session_id=session_id,
            user_text=request.text,
            parsed_intent=parsed_intent,
            reply_text=reply_text,
            language_code=tts_language,
            train_data=train_data,
            audio_base64=audio_base64,
            audio_format=audio_format,
            audio_sample_rate=audio_sample_rate,
            tts_provider="sarvam",
            tts_status=tts_status,
            tts_error=tts_error,
        )
