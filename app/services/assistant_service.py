"""End-to-end Assistant Orchestrator connecting STT, Gemini NLU, RailRadar data, Session memory, and Sarvam AI TTS."""

import logging
from typing import List, Optional
from uuid import uuid4

from app.config import Settings, get_settings
from app.models.assistant import AssistantQueryRequest, AssistantQueryResponse
from app.models.train import LiveTrainResponse, TrainSearchResult, TrainsBetweenResponse
from app.services.llm_service import LLMService
from app.services.railway_service import RailwayService, RailwayServiceError
from app.services.sarvam_stt_service import SarvamSTTService
from app.services.sarvam_tts_service import (
    SarvamConfigurationError,
    SarvamTTSError,
    SarvamTTSService,
)
from app.services.session_service import SessionStore, get_session_store

logger = logging.getLogger(__name__)


class AssistantService:
    """Coordinates voice/text input -> Gemini NLU -> live RailRadar lookup -> Sarvam voice output."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        llm_service: Optional[LLMService] = None,
        railway_service: Optional[RailwayService] = None,
        tts_service: Optional[SarvamTTSService] = None,
        stt_service: Optional[SarvamSTTService] = None,
        session_store: Optional[SessionStore] = None,
    ):
        self.settings = settings or get_settings()
        self.llm_service = llm_service or LLMService(settings=self.settings)
        self.railway_service = railway_service or RailwayService(settings=self.settings)
        self.tts_service = tts_service or SarvamTTSService(settings=self.settings)
        self.stt_service = stt_service or SarvamSTTService(settings=self.settings)
        self.session_store = session_store or get_session_store(
            ttl_minutes=self.settings.SESSION_TTL_MINUTES,
            max_turns=self.settings.SESSION_MAX_TURNS,
        )

    async def handle_voice_query(
        self,
        audio_bytes: bytes,
        filename: str = "audio.webm",
        content_type: str = "audio/webm",
        session_id: Optional[str] = None,
        include_audio: bool = True,
        speaker: Optional[str] = None,
        pace: float = 1.0,
        language_override: Optional[str] = None,
    ) -> AssistantQueryResponse:
        """Transcribe voice input via Sarvam STT and process through the full assistant pipeline."""
        transcript, detected_stt_lang, _req_id, _model = await self.stt_service.transcribe_audio(
            audio_bytes=audio_bytes,
            filename=filename,
            content_type=content_type,
            language_code=language_override or "unknown",
        )
        effective_lang_override = language_override
        if not effective_lang_override and detected_stt_lang in ("hi-IN", "en-IN"):
            effective_lang_override = detected_stt_lang

        text_req = AssistantQueryRequest(
            text=transcript,
            include_audio=include_audio,
            speaker=speaker,
            pace=pace,
            language_override=effective_lang_override,
            session_id=session_id,
        )
        return await self.handle_text_query(text_req)

    async def handle_text_query(self, request: AssistantQueryRequest) -> AssistantQueryResponse:
        """Process natural-language text query with session memory and return grounded text + Sarvam audio."""
        session_id = (request.session_id or "").strip() or uuid4().hex
        session_ctx = self.session_store.get_or_create(session_id)

        # 1. Understand intent, train number/name, route, station, and language using Gemini + Session context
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
        trains_between_data: Optional[TrainsBetweenResponse] = None
        matched_trains: List[TrainSearchResult] = []
        railway_error_msg: Optional[str] = None

        # 2A. Train Name Lookup -> resolve to live status
        if parsed_intent.intent == "train_name_lookup" and parsed_intent.train_name_query:
            try:
                matched_trains = await self.railway_service.search_trains(parsed_intent.train_name_query, limit=3)
                if matched_trains:
                    resolved_num = matched_trains[0].train_number
                    parsed_intent.train_number = resolved_num
                    train_data = await self.railway_service.get_live_train_status(
                        train_number=resolved_num,
                        target_station=parsed_intent.target_station,
                    )
                else:
                    railway_error_msg = (
                        f"No train found matching '{parsed_intent.train_name_query}'. "
                        "Please ask the user for the 5-digit train number."
                    )
            except RailwayServiceError as exc:
                logger.warning("Train name lookup failed (%s): %s", parsed_intent.train_name_query, exc.message)
                railway_error_msg = exc.message

        # 2B. Trains Between Two Stations
        elif parsed_intent.intent == "trains_between" and parsed_intent.origin_station and parsed_intent.target_station:
            try:
                trains_between_data = await self.railway_service.get_trains_between(
                    from_query=parsed_intent.origin_station,
                    to_query=parsed_intent.target_station,
                )
            except RailwayServiceError as exc:
                logger.warning(
                    "Trains between %s -> %s failed: %s",
                    parsed_intent.origin_station,
                    parsed_intent.target_station,
                    exc.message,
                )
                railway_error_msg = exc.message

        # 2C. Direct Live Train Number Lookup
        elif parsed_intent.intent in ("live_status", "station_eta") and parsed_intent.train_number:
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

        # 3. Generate natural spoken reply grounded strictly in verified RailRadar data
        reply_text = await self.llm_service.generate_spoken_reply(
            user_text=request.text,
            parsed_intent=parsed_intent,
            train_data=train_data,
            error_message=railway_error_msg,
            session_context=session_ctx,
            trains_between_data=trains_between_data,
            matched_trains=matched_trains,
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
            trains_between_data=trains_between_data,
            matched_trains=matched_trains,
            audio_base64=audio_base64,
            audio_format=audio_format,
            audio_sample_rate=audio_sample_rate,
            tts_provider="sarvam",
            tts_status=tts_status,
            tts_error=tts_error,
        )
