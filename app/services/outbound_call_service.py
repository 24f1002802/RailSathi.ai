"""Outbound 'Call Me with Train Status' telephony service (Exotel, Twilio, and Demo fallback)."""

import asyncio
import base64
from datetime import datetime, timezone
import logging
from pathlib import Path
import sqlite3
from typing import Dict, List, Optional
from uuid import uuid4
from xml.sax.saxutils import escape as xml_escape

import httpx

from app.config import Settings, get_settings
from app.models.telephony import (
    CallStatusRecord,
    OutboundCallRequest,
    OutboundCallResponse,
)
from app.models.train import LiveTrainResponse
from app.services.railway_service import RailwayService
from app.services.sarvam_tts_service import SarvamTTSError, SarvamTTSService

logger = logging.getLogger(__name__)

# In-memory cache of synthesized 8kHz WAV bytes and in-flight synthesis tasks for <Play>
_CALL_AUDIO_CACHE: Dict[str, bytes] = {}
_PENDING_AUDIO_TASKS: Dict[str, asyncio.Task] = {}
_MAX_AUDIO_CACHE = 200


def _mask_phone(phone: str) -> str:
    """Mask middle digits of a phone number for safe display in logs/lists."""
    if len(phone) <= 6:
        return phone
    return f"{phone[:4]}****{phone[-3:]}"


def _build_spoken_status_message(live: LiveTrainResponse, language: str) -> str:
    """Build a clear, telephony-friendly train status script in Hindi or English."""
    lang_norm = (language or "hi-IN").lower()
    is_hindi = lang_norm.startswith("hi")

    train_spoken = " ".join(list(live.train_number))
    name = live.train_name or f"Train {live.train_number}"
    delay = live.delay_minutes

    if is_hindi:
        parts = [f"नमस्ते, रेलसाथी से आपकी ट्रेन {train_spoken}, {name}, की लाइव स्थिति।"]
        if delay is not None:
            if delay <= 2:
                parts.append("यह ट्रेन समय पर चल रही है।")
            else:
                parts.append(f"यह ट्रेन लगभग {delay} मिनट देरी से चल रही है।")
        elif live.running_status:
            parts.append(f"स्थिति: {live.running_status}।")

        if live.current_location and live.current_location.readable_location:
            parts.append(f"वर्तमान लोकेशन: {live.current_location.readable_location}।")

        if live.target_station:
            st = live.target_station
            eta = st.expected_arrival or st.scheduled_arrival or "उपलब्ध नहीं"
            pf = f", प्लेटफॉर्म {st.platform}" if st.platform else ""
            parts.append(f"{st.station_name} पहुंचने का अनुमानित समय {eta}{pf} है।")
        elif live.next_station:
            parts.append(f"अगला स्टेशन {live.next_station.station_name} है।")

        parts.append("रेलसाथी का उपयोग करने के लिए धन्यवाद।")
        return " ".join(parts)

    # English / default
    parts = [f"Hello from RailSaathi. Live status for train {train_spoken}, {name}."]
    if live.voice_summary:
        parts.append(live.voice_summary)
    else:
        parts.append(f"Status: {live.running_status}.")
    parts.append("Thank you for using RailSaathi.")
    return " ".join(parts)


class OutboundCallService:
    """Places outbound phone calls to speak live train status and tracks call state in SQLite."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        railway_service: Optional[RailwayService] = None,
        tts_service: Optional[SarvamTTSService] = None,
        client: Optional[httpx.AsyncClient] = None,
    ):
        self.settings = settings or get_settings()
        self.railway_service = railway_service or RailwayService(settings=self.settings, client=client)
        self.tts_service = tts_service or SarvamTTSService(settings=self.settings, client=client)
        self.client = client
        self.db_path = self.settings.DATABASE_PATH
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS outbound_calls (
                    call_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    provider_call_sid TEXT,
                    status TEXT NOT NULL,
                    phone_number TEXT NOT NULL,
                    train_number TEXT NOT NULL,
                    train_name TEXT,
                    station TEXT,
                    language TEXT NOT NULL,
                    spoken_message TEXT NOT NULL,
                    duration_seconds INTEGER,
                    detail TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def _exotel_configured(self) -> bool:
        return bool(
            self.settings.EXOTEL_ACCOUNT_SID.strip()
            and self.settings.EXOTEL_API_KEY.strip()
            and self.settings.EXOTEL_API_TOKEN.strip()
            and self.settings.EXOTEL_CALLER_ID.strip()
        )

    def _twilio_configured(self) -> bool:
        return bool(
            self.settings.TWILIO_ACCOUNT_SID.strip()
            and self.settings.TWILIO_AUTH_TOKEN.strip()
            and self.settings.TWILIO_FROM_NUMBER.strip()
        )

    def _select_provider(self, override: Optional[str]) -> str:
        req = (override or "").strip().lower()
        if req in ("exotel", "twilio", "demo"):
            return req

        pref = (self.settings.TELEPHONY_PROVIDER or "auto").strip().lower()
        if pref == "exotel" and self._exotel_configured():
            return "exotel"
        if pref == "twilio" and self._twilio_configured():
            return "twilio"
        if pref == "auto":
            if self._exotel_configured():
                return "exotel"
            if self._twilio_configured():
                return "twilio"
        return "demo"

    async def initiate_status_call(
        self,
        payload: OutboundCallRequest,
        base_url: str,
    ) -> OutboundCallResponse:
        """Fetch live train status, synthesize speech, place call (or simulate), and persist record."""
        live = await self.railway_service.get_live_train_status(
            payload.train_number,
            target_station=payload.station,
        )
        spoken_message = _build_spoken_status_message(live, payload.language)
        call_id = f"CALL-{uuid4().hex[:12].upper()}"
        now = datetime.now(timezone.utc)

        # Pre-generate 8kHz Sarvam TTS audio so telephony <Play> and browser preview both have it
        audio_b64: Optional[str] = None
        if self.tts_service.is_configured:
            try:
                audio_b64, _req_id, _spk, _sr, _codec = await self.tts_service.synthesize_speech(
                    text=spoken_message,
                    language_code=payload.language,
                    sample_rate=self.settings.EXOTEL_SAMPLE_RATE,
                    output_codec="wav",
                )
                wav_bytes = base64.b64decode(audio_b64)
                if len(_CALL_AUDIO_CACHE) >= _MAX_AUDIO_CACHE:
                    oldest_key = next(iter(_CALL_AUDIO_CACHE))
                    _CALL_AUDIO_CACHE.pop(oldest_key, None)
                _CALL_AUDIO_CACHE[call_id] = wav_bytes
            except SarvamTTSError as exc:
                logger.warning("Sarvam TTS skipped for outbound call %s: %s", call_id, exc.message)

        effective_base = (self.settings.PUBLIC_BASE_URL or base_url or "").rstrip("/")
        provider = self._select_provider(payload.provider)

        provider_call_sid: Optional[str] = None
        status = "simulated"
        detail: Optional[str] = None

        if provider == "exotel":
            if not self._exotel_configured():
                status = "failed"
                detail = "Exotel selected but EXOTEL_ACCOUNT_SID/API_KEY/API_TOKEN/CALLER_ID are not set."
            else:
                provider_call_sid, status, detail = await self._place_exotel_call(
                    call_id=call_id,
                    to_number=payload.phone_number,
                    base_url=effective_base,
                )
        elif provider == "twilio":
            if not self._twilio_configured():
                status = "failed"
                detail = "Twilio selected but TWILIO_ACCOUNT_SID/AUTH_TOKEN/FROM_NUMBER are not set."
            else:
                provider_call_sid, status, detail = await self._place_twilio_call(
                    call_id=call_id,
                    to_number=payload.phone_number,
                    base_url=effective_base,
                )
        else:
            status = "simulated"
            detail = (
                "Demo call simulated (live RailRadar status + Sarvam TTS audio generated). "
                "Add EXOTEL_* or TWILIO_* credentials in .env to place real PSTN phone calls."
            )

        masked_phone = _mask_phone(payload.phone_number)
        self._save_call_record(
            call_id=call_id,
            provider=provider,
            provider_call_sid=provider_call_sid,
            status=status,
            phone_number=masked_phone,
            train_number=live.train_number,
            train_name=live.train_name,
            station=payload.station,
            language=payload.language,
            spoken_message=spoken_message,
            detail=detail,
            created_at=now,
            updated_at=now,
        )

        return OutboundCallResponse(
            call_id=call_id,
            provider=provider,
            provider_call_sid=provider_call_sid,
            status=status,
            phone_number=masked_phone,
            train_number=live.train_number,
            train_name=live.train_name,
            station=payload.station,
            language=payload.language,
            spoken_message=spoken_message,
            audio_base64=audio_b64 if provider == "demo" else None,
            detail=detail,
            created_at=now,
            updated_at=now,
        )

    async def _place_exotel_call(
        self,
        call_id: str,
        to_number: str,
        base_url: str,
    ) -> tuple[Optional[str], str, Optional[str]]:
        """Trigger an outbound Exotel call connecting the user to our voicebot/TwiML URL."""
        sid = self.settings.EXOTEL_ACCOUNT_SID.strip()
        subdomain = self.settings.EXOTEL_SUBDOMAIN.strip() or "api.exotel.com"
        url = f"https://{subdomain}/v1/Accounts/{sid}/Calls/connect.json"

        flow_url = (
            f"http://my.exotel.com/{sid}/exoml/start_voice/{self.settings.EXOTEL_APP_ID.strip()}"
            if self.settings.EXOTEL_APP_ID.strip()
            else f"{base_url}/api/telephony/twilio/twiml/{call_id}"
        )

        form_data = {
            "From": to_number,
            "CallerId": self.settings.EXOTEL_CALLER_ID.strip(),
            "Url": flow_url,
            "StatusCallback": f"{base_url}/api/telephony/status-callback/{call_id}",
            "CustomField": call_id,
        }

        try:
            async with self._get_http_client() as http:
                resp = await http.post(
                    url,
                    data=form_data,
                    auth=(self.settings.EXOTEL_API_KEY.strip(), self.settings.EXOTEL_API_TOKEN.strip()),
                    timeout=15.0,
                )
            if resp.status_code in (200, 201):
                body = resp.json()
                call_obj = body.get("Call") or body
                call_sid = call_obj.get("Sid") or call_obj.get("sid")
                return call_sid, "initiated", f"Exotel call initiated to {to_number}."
            return None, "failed", f"Exotel API error ({resp.status_code}): {resp.text[:200]}"
        except Exception as exc:
            logger.error("Exotel outbound call failed (%s): %s", call_id, exc)
            return None, "failed", f"Exotel request error: {exc}"

    async def _place_twilio_call(
        self,
        call_id: str,
        to_number: str,
        base_url: str,
    ) -> tuple[Optional[str], str, Optional[str]]:
        """Trigger an outbound Twilio voice call pointing to our TwiML endpoint."""
        sid = self.settings.TWILIO_ACCOUNT_SID.strip()
        url = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json"

        form_data = {
            "To": to_number,
            "From": self.settings.TWILIO_FROM_NUMBER.strip(),
            "Url": f"{base_url}/api/telephony/twilio/twiml/{call_id}",
            "StatusCallback": f"{base_url}/api/telephony/status-callback/{call_id}",
            "StatusCallbackEvent": ["initiated", "ringing", "answered", "completed"],
        }

        try:
            async with self._get_http_client() as http:
                resp = await http.post(
                    url,
                    data=form_data,
                    auth=(sid, self.settings.TWILIO_AUTH_TOKEN.strip()),
                    timeout=15.0,
                )
            if resp.status_code in (200, 201):
                body = resp.json()
                return body.get("sid"), str(body.get("status") or "queued").lower(), f"Twilio call queued to {to_number}."
            return None, "failed", f"Twilio API error ({resp.status_code}): {resp.text[:200]}"
        except Exception as exc:
            logger.error("Twilio outbound call failed (%s): %s", call_id, exc)
            return None, "failed", f"Twilio request error: {exc}"

    def _get_http_client(self):
        if self.client is not None:
            # Return a no-op async context manager wrapping the shared pooled client
            class _SharedClientCtx:
                def __init__(self, c):
                    self.c = c
                async def __aenter__(self):
                    return self.c
                async def __aexit__(self, *args):
                    return False
            return _SharedClientCtx(self.client)
        return httpx.AsyncClient()

    def _save_call_record(
        self,
        *,
        call_id: str,
        provider: str,
        provider_call_sid: Optional[str],
        status: str,
        phone_number: str,
        train_number: str,
        train_name: Optional[str],
        station: Optional[str],
        language: str,
        spoken_message: str,
        detail: Optional[str],
        created_at: datetime,
        updated_at: datetime,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO outbound_calls (
                    call_id, provider, provider_call_sid, status, phone_number,
                    train_number, train_name, station, language, spoken_message,
                    duration_seconds, detail, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    call_id,
                    provider,
                    provider_call_sid,
                    status,
                    phone_number,
                    train_number,
                    train_name,
                    station,
                    language,
                    spoken_message,
                    None,
                    detail,
                    created_at.isoformat(),
                    updated_at.isoformat(),
                ),
            )

    def get_call_status(self, call_id: str) -> Optional[CallStatusRecord]:
        """Fetch a single outbound call record by call_id."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM outbound_calls WHERE call_id = ?",
                (call_id,),
            ).fetchone()
        return self._row_to_record(row) if row else None

    def list_recent_calls(self, limit: int = 20) -> List[CallStatusRecord]:
        """Return recent outbound train-status calls ordered newest first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM outbound_calls ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
        return [self._row_to_record(r) for r in rows]

    def update_call_status(
        self,
        call_id: str,
        status: str,
        duration_seconds: Optional[int] = None,
        provider_call_sid: Optional[str] = None,
        detail: Optional[str] = None,
    ) -> Optional[CallStatusRecord]:
        """Update status/duration from an Exotel or Twilio webhook callback."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM outbound_calls WHERE call_id = ?",
                (call_id,),
            ).fetchone()
            if not existing:
                return None

            conn.execute(
                """
                UPDATE outbound_calls
                SET status = ?,
                    duration_seconds = COALESCE(?, duration_seconds),
                    provider_call_sid = COALESCE(?, provider_call_sid),
                    detail = COALESCE(?, detail),
                    updated_at = ?
                WHERE call_id = ?
                """,
                (status, duration_seconds, provider_call_sid, detail, now_iso, call_id),
            )
        return self.get_call_status(call_id)

    def build_twiml_response(self, call_id: str, base_url: str) -> str:
        """Build TwiML XML that plays Sarvam WAV audio (or falls back to <Say>)."""
        rec = self.get_call_status(call_id)
        if not rec:
            return '<?xml version="1.0" encoding="UTF-8"?><Response><Say>Sorry, train status call not found.</Say></Response>'

        effective_base = (self.settings.PUBLIC_BASE_URL or base_url or "").rstrip("/")
        if call_id in _CALL_AUDIO_CACHE and effective_base:
            audio_url = xml_escape(f"{effective_base}/api/telephony/audio/{call_id}.wav")
            return f'<?xml version="1.0" encoding="UTF-8"?><Response><Play>{audio_url}</Play></Response>'

        msg = xml_escape(rec.spoken_message)
        lang = xml_escape(rec.language or "hi-IN")
        return f'<?xml version="1.0" encoding="UTF-8"?><Response><Say language="{lang}">{msg}</Say></Response>'

    @staticmethod
    def cache_audio(audio_id: str, wav_bytes: bytes) -> None:
        """Store WAV bytes in the in-memory telephony audio cache for <Play>."""
        if len(_CALL_AUDIO_CACHE) >= _MAX_AUDIO_CACHE:
            oldest_key = next(iter(_CALL_AUDIO_CACHE))
            _CALL_AUDIO_CACHE.pop(oldest_key, None)
        _CALL_AUDIO_CACHE[audio_id] = wav_bytes

    @staticmethod
    def start_background_audio_synthesis(
        audio_id: str,
        text: str,
        language_code: str,
        tts_service: SarvamTTSService,
        sample_rate: int,
    ) -> None:
        """Start Sarvam TTS synthesis in the background so TwiML <Play> returns immediately."""
        if audio_id in _CALL_AUDIO_CACHE or audio_id in _PENDING_AUDIO_TASKS:
            return

        async def _synth() -> Optional[bytes]:
            try:
                audio_b64, _req_id, _spk, _sr, _codec = await tts_service.synthesize_speech(
                    text=text,
                    language_code=language_code,
                    sample_rate=sample_rate,
                    output_codec="wav",
                )
                wav_bytes = base64.b64decode(audio_b64)
                OutboundCallService.cache_audio(audio_id, wav_bytes)
                return wav_bytes
            except Exception as exc:
                logger.warning("Background TTS failed for %s: %s", audio_id, exc)
                return None
            finally:
                _PENDING_AUDIO_TASKS.pop(audio_id, None)

        _PENDING_AUDIO_TASKS[audio_id] = asyncio.create_task(_synth())

    @staticmethod
    async def resolve_audio(audio_id: str) -> Optional[bytes]:
        """Return cached WAV bytes, or await an in-flight background synthesis task."""
        cached = _CALL_AUDIO_CACHE.get(audio_id)
        if cached is not None:
            return cached
        task = _PENDING_AUDIO_TASKS.get(audio_id)
        if task is not None:
            return await task
        return None

    @staticmethod
    def get_cached_audio(call_id: str) -> Optional[bytes]:
        return _CALL_AUDIO_CACHE.get(call_id)

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> CallStatusRecord:
        return CallStatusRecord(
            call_id=row["call_id"],
            provider=row["provider"],
            provider_call_sid=row["provider_call_sid"],
            status=row["status"],
            phone_number=row["phone_number"],
            train_number=row["train_number"],
            train_name=row["train_name"],
            station=row["station"],
            language=row["language"],
            spoken_message=row["spoken_message"],
            duration_seconds=row["duration_seconds"],
            detail=row["detail"],
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
        )
