"""Exotel Voicebot Applet bidirectional WebSocket handler for Indian phone calling."""

import asyncio
import base64
import json
import logging
from typing import Any, Dict, Optional

from fastapi import WebSocket, WebSocketDisconnect

from app.config import Settings, get_settings
from app.models.assistant import AssistantQueryRequest, normalize_sarvam_language_code
from app.services.assistant_service import AssistantService
from app.services.sarvam_tts_service import SarvamTTSError
from app.services.telephony_audio import (
    SimpleEnergyVAD,
    chunk_pcm_for_exotel,
    compute_pcm16_rms,
    pcm16_to_wav,
    wav_to_pcm16,
)

logger = logging.getLogger(__name__)


class ExotelCallSession:
    """Manages a single live Exotel bidirectional WebSocket voice call."""

    def __init__(
        self,
        websocket: WebSocket,
        assistant_service: AssistantService,
        settings: Optional[Settings] = None,
    ):
        self.ws = websocket
        self.assistant = assistant_service
        self.settings = settings or get_settings()

        self.stream_sid: Optional[str] = None
        self.call_sid: str = "exotel-unknown"
        self.sample_rate: int = self.settings.EXOTEL_SAMPLE_RATE
        self.chunk_bytes: int = self.settings.EXOTEL_CHUNK_BYTES

        self.vad = SimpleEnergyVAD(
            sample_rate=self.sample_rate,
            rms_threshold=self.settings.EXOTEL_VAD_RMS_THRESHOLD,
            silence_duration_ms=self.settings.EXOTEL_VAD_SILENCE_MS,
            min_speech_ms=self.settings.EXOTEL_VAD_MIN_SPEECH_MS,
        )
        self._dtmf_buffer: str = ""
        self._bot_speaking: bool = False
        self._playback_task: Optional[asyncio.Task] = None
        self._processing_lock = asyncio.Lock()

    async def run(self) -> None:
        """Accept WebSocket and process Exotel Voicebot JSON events until call ends."""
        await self.ws.accept()
        logger.info("Exotel WebSocket connection accepted")

        try:
            while True:
                raw_msg = await self.ws.receive_text()
                try:
                    event_data: Dict[str, Any] = json.loads(raw_msg)
                except json.JSONDecodeError:
                    logger.warning("Ignoring non-JSON message from Exotel: %s", raw_msg[:120])
                    continue

                event_type = str(event_data.get("event") or "").lower()

                if event_type == "connected":
                    logger.debug("Exotel handshake connected event received")

                elif event_type == "start":
                    await self._handle_start(event_data)

                elif event_type == "media":
                    await self._handle_media(event_data)

                elif event_type == "dtmf":
                    await self._handle_dtmf(event_data)

                elif event_type == "mark":
                    self._bot_speaking = False

                elif event_type == "stop":
                    logger.info("Exotel stop event received for call_sid=%s", self.call_sid)
                    break

        except WebSocketDisconnect:
            logger.info("Exotel WebSocket disconnected for call_sid=%s", self.call_sid)
        finally:
            await self._cleanup()

    async def _handle_start(self, msg: Dict[str, Any]) -> None:
        """Initialize call metadata, session mapping, and play welcome prompt."""
        start_obj = msg.get("start") or {}
        self.stream_sid = msg.get("stream_sid") or start_obj.get("stream_sid")
        self.call_sid = str(start_obj.get("call_sid") or self.stream_sid or "exotel-call")

        media_fmt = start_obj.get("media_format") or {}
        if media_fmt.get("sample_rate"):
            try:
                self.sample_rate = int(media_fmt["sample_rate"])
            except (ValueError, TypeError):
                self.sample_rate = self.settings.EXOTEL_SAMPLE_RATE

        self.vad = SimpleEnergyVAD(
            sample_rate=self.sample_rate,
            rms_threshold=self.settings.EXOTEL_VAD_RMS_THRESHOLD,
            silence_duration_ms=self.settings.EXOTEL_VAD_SILENCE_MS,
            min_speech_ms=self.settings.EXOTEL_VAD_MIN_SPEECH_MS,
        )

        logger.info(
            "Exotel call started: call_sid=%s stream_sid=%s sample_rate=%d from=%s",
            self.call_sid,
            self.stream_sid,
            self.sample_rate,
            start_obj.get("from"),
        )

        # Greet caller in Hindi using Sarvam TTS
        await self._speak_text_to_exotel(
            text=self.settings.EXOTEL_WELCOME_TEXT,
            language_code="hi-IN",
            mark_name="welcome",
        )

    async def _handle_media(self, msg: Dict[str, Any]) -> None:
        """Decode caller PCM audio, check barge-in, and run VAD end-of-speech."""
        media_obj = msg.get("media") or {}
        payload_b64 = media_obj.get("payload")
        if not payload_b64:
            return

        try:
            pcm_bytes = base64.b64decode(payload_b64)
        except Exception:
            return

        # Barge-in: if caller speaks clearly while bot is streaming audio, flush Exotel buffer
        if self._bot_speaking:
            rms = compute_pcm16_rms(pcm_bytes)
            if rms >= self.vad.rms_threshold * 1.5:
                await self._send_clear()

        utterance_pcm = self.vad.add_chunk(pcm_bytes)
        if utterance_pcm:
            await self._process_spoken_utterance(utterance_pcm)

    async def _handle_dtmf(self, msg: Dict[str, Any]) -> None:
        """Allow callers to enter a 4 or 5-digit train number via phone keypad."""
        dtmf_obj = msg.get("dtmf") or {}
        digit = str(dtmf_obj.get("digit") or "").strip()
        if not digit:
            return

        if digit == "#":
            digits = self._dtmf_buffer
            self._dtmf_buffer = ""
            if digits:
                await self._process_text_turn(f"Train {digits} live status")
            return

        if digit.isdigit():
            self._dtmf_buffer += digit
            if len(self._dtmf_buffer) >= 5:
                digits = self._dtmf_buffer[:5]
                self._dtmf_buffer = ""
                await self._process_text_turn(f"Train {digits} live status")

    async def _process_spoken_utterance(self, pcm_bytes: bytes) -> None:
        """Convert caller PCM -> WAV -> Sarvam STT -> Assistant -> 8kHz TTS -> Exotel."""
        wav_bytes = pcm16_to_wav(pcm_bytes, sample_rate=self.sample_rate, channels=1)

        async with self._processing_lock:
            try:
                res = await self.assistant.handle_voice_query(
                    audio_bytes=wav_bytes,
                    filename="caller.wav",
                    content_type="audio/wav",
                    session_id=self.call_sid,
                    include_audio=False,
                )
            except Exception as exc:
                logger.error("Error processing Exotel voice turn (call_sid=%s): %s", self.call_sid, exc)
                return

            await self._speak_text_to_exotel(
                text=res.reply_text,
                language_code=res.language_code,
                mark_name="reply",
            )

    async def _process_text_turn(self, text: str) -> None:
        """Process a DTMF-derived or synthetic text turn and speak reply back in caller's language (default Hindi)."""
        async with self._processing_lock:
            session_ctx = self.assistant.session_store.get(self.call_sid)
            prior_raw = getattr(session_ctx, "last_language", None)
            prior_lang = normalize_sarvam_language_code(prior_raw) if isinstance(prior_raw, str) else None
            lang_override = prior_lang or "hi-IN"
            try:
                res = await self.assistant.handle_text_query(
                    AssistantQueryRequest(
                        text=text,
                        include_audio=False,
                        language_override=lang_override,
                        session_id=self.call_sid,
                    )
                )
            except Exception as exc:
                logger.error("Error processing Exotel text turn (call_sid=%s): %s", self.call_sid, exc)
                return

            await self._speak_text_to_exotel(
                text=res.reply_text,
                language_code=res.language_code,
                mark_name="dtmf-reply",
            )

    async def _speak_text_to_exotel(self, text: str, language_code: str, mark_name: str) -> None:
        """Synthesize reply at telephony sample rate (8kHz) and stream 320-byte aligned PCM frames."""
        if not self.assistant.tts_service.is_configured:
            logger.info("Skipping Exotel audio output: SARVAM_API_KEY not configured")
            return

        try:
            audio_b64, _req_id, _spk, _sr, _codec = await self.assistant.tts_service.synthesize_speech(
                text=text,
                language_code=language_code,
                sample_rate=self.sample_rate,
                output_codec="wav",
            )
            wav_bytes = base64.b64decode(audio_b64)
            pcm_bytes, _ = wav_to_pcm16(wav_bytes)
        except SarvamTTSError as exc:
            logger.warning("Sarvam TTS failed during Exotel call (%s): %s", self.call_sid, exc.message)
            return
        except Exception as exc:
            logger.warning("Audio conversion error during Exotel call (%s): %s", self.call_sid, exc)
            return

        chunks = chunk_pcm_for_exotel(pcm_bytes, chunk_size=self.chunk_bytes)
        if not chunks:
            return

        await self._cancel_playback()
        self._bot_speaking = True
        self._playback_task = asyncio.create_task(self._stream_chunks(chunks, mark_name))

    async def _stream_chunks(self, chunks: list[bytes], mark_name: str) -> None:
        """Stream base64 PCM chunks to Exotel followed by a mark checkpoint."""
        try:
            for chunk in chunks:
                frame = {
                    "event": "media",
                    "stream_sid": self.stream_sid,
                    "media": {"payload": base64.b64encode(chunk).decode("ascii")},
                }
                await self.ws.send_text(json.dumps(frame))
                # Yield to event loop so incoming barge-in frames can be read smoothly
                await asyncio.sleep(0)

            await self.ws.send_text(
                json.dumps(
                    {
                        "event": "mark",
                        "stream_sid": self.stream_sid,
                        "mark": {"name": mark_name},
                    }
                )
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("Stopped streaming audio to Exotel (%s): %s", self.call_sid, exc)
        finally:
            self._bot_speaking = False

    async def _send_clear(self) -> None:
        """Cancel active playback and tell Exotel to flush buffered outgoing audio (barge-in)."""
        await self._cancel_playback()
        try:
            await self.ws.send_text(
                json.dumps({"event": "clear", "stream_sid": self.stream_sid})
            )
        except Exception:
            pass

    async def _cancel_playback(self) -> None:
        """Cancel active streaming task if running."""
        self._bot_speaking = False
        if self._playback_task and not self._playback_task.done():
            self._playback_task.cancel()
            try:
                await self._playback_task
            except (asyncio.CancelledError, Exception):
                pass
        self._playback_task = None

    async def _cleanup(self) -> None:
        """Release playback tasks and session memory when call ends."""
        await self._cancel_playback()
        self.assistant.session_store.clear(self.call_sid)
