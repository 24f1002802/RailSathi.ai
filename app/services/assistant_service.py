"""End-to-end Assistant Orchestrator connecting STT, Gemini NLU, RailRadar data, Session memory, and Sarvam AI TTS."""

import logging
import re
from datetime import date, timedelta
from typing import Any, Dict, List, Optional
from uuid import uuid4

from app.config import Settings, get_settings
from app.models.assistant import (
    AssistantQueryRequest,
    AssistantQueryResponse,
    ParsedTrainIntent,
    normalize_sarvam_language_code,
)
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
        effective_lang_override = normalize_sarvam_language_code(language_override)
        if not effective_lang_override:
            effective_lang_override = normalize_sarvam_language_code(detected_stt_lang)

        text_req = AssistantQueryRequest(
            text=transcript,
            include_audio=include_audio,
            speaker=speaker,
            pace=pace,
            language_override=effective_lang_override,
            session_id=session_id,
        )
        return await self.handle_text_query(text_req)

    _NUMERIC_FAST_PATH_RE = re.compile(r"^\s*(\d{4,5})(?:\s+([A-Za-z]{2,5}))?\s*$")
    _GREETING_WORDS = {
        "hi", "hello", "hey", "hii", "hlo", "namaste", "namaskar", "pranam",
        "haan", "hanji", "ji", "yes", "ok", "okay",
        "हेलो", "हैलो", "हाय", "नमस्ते", "नमस्कार", "प्रणाम", "हाँ", "हां", "जी", "हाँ जी",
    }
    _FOOD_CATALOG_KEYWORDS = (
        ("thali", "Deluxe Veg Rail Thali", "thali", 140),
        ("biryani", "Hyderabadi Veg Dum Biryani + Raita", "biryani", 165),
        ("dosa", "South Indian Masala Dosa & Sambar", "masala-dosa", 95),
        ("chai", "2x Hot Samosa + Masala Chai Flask", "chai-samosa", 60),
        ("samosa", "2x Hot Samosa + Masala Chai Flask", "chai-samosa", 60),
        ("tea", "2x Hot Samosa + Masala Chai Flask", "chai-samosa", 60),
        ("paneer", "Paneer Butter Masala + 3 Butter Roti", "paneer-combo", 185),
        ("water", "Rail Neer 1L + Sandwich Combo", "water-snack", 75),
        ("sandwich", "Rail Neer 1L + Sandwich Combo", "water-snack", 75),
        ("food", "Deluxe Veg Rail Thali", "thali", 140),
        ("khana", "Deluxe Veg Rail Thali", "thali", 140),
        ("meal", "Deluxe Veg Rail Thali", "thali", 140),
    )

    @classmethod
    def _try_greeting_fast_path(cls, text: str) -> Optional[ParsedTrainIntent]:
        """Bypass Gemini NLU for simple greetings/acknowledgements on voice/phone calls."""
        cleaned = re.sub(r"[!.,?।]+", "", (text or "").strip().lower())
        if cleaned not in cls._GREETING_WORDS:
            return None
        is_hindi = any("\u0900" <= ch <= "\u097f" for ch in cleaned) or cleaned in {
            "namaste", "namaskar", "pranam", "haan", "hanji", "ji",
        }
        return ParsedTrainIntent(
            intent="clarification_needed",
            detected_language="hi" if is_hindi else "en",
            tts_language_code="hi-IN" if is_hindi else "en-IN",
            clarification_question=(
                "नमस्ते! कृपया अपनी ट्रेन का नंबर, ट्रेन का नाम, या कहाँ से कहाँ जाना है बताएं।"
                if is_hindi
                else "Hello! Please tell me your train number, train name, or your origin and destination stations."
            ),
        )

    @classmethod
    def _try_numeric_fast_path(cls, text: str) -> Optional[ParsedTrainIntent]:
        """Bypass Gemini NLU for bare numeric train queries (e.g. '15103', '15104!', or '15103 BNRS')."""
        cleaned = re.sub(r"[!.,?।]+", " ", (text or "")).strip()
        match = cls._NUMERIC_FAST_PATH_RE.match(cleaned)
        if not match:
            return None
        train_num = match.group(1)
        station_code = match.group(2).upper() if match.group(2) else None
        return ParsedTrainIntent(
            intent="station_eta" if station_code else "live_status",
            train_number=train_num,
            target_station=station_code,
            detected_language="en",
            tts_language_code="en-IN",
        )

    @classmethod
    def _try_action_fast_path(cls, text: str, session_ctx: Any) -> Optional[ParsedTrainIntent]:
        """Fast-path deterministic voice commands for ticket booking."""
        raw = (text or "").strip()
        lower = raw.lower()

        is_book = any(p in lower for p in ("book ticket", "ticket book", "book a ticket", "book train", "reserve seat"))

        if not is_book:
            return None

        is_hinglish = any(w in lower for w in ("mujhe", "karna", "chahiye", "se", "ko", "kal", "aaj"))
        detected_lang = "hinglish" if is_hinglish else "en"
        tts_lang = "hi-IN" if is_hinglish else "en-IN"

        train_match = re.search(r"\b(\d{4,5})\b", raw)
        train_num = train_match.group(1) if train_match else getattr(session_ctx, "last_train_number", None)

        # Ticket booking extraction
        route_match = re.search(
            r"\b(?:from|se)\s+([A-Za-z][A-Za-z\s]{1,24}?)\s+(?:to|se)\s+([A-Za-z][A-Za-z\s]{1,24}?)(?=\s+(?:in|on|for|tomorrow|today|\d{4,5}|class|sl|3a|2a|1a|cc|2s)|$)",
            raw,
            re.IGNORECASE,
        )
        origin = route_match.group(1).strip() if route_match else None
        dest = route_match.group(2).strip() if route_match else getattr(session_ctx, "last_target_station", None)

        cls_match = re.search(r"\b(1A|2A|3A|SL|CC|2S|sleeper|ac)\b", raw, re.IGNORECASE)
        cls_raw = cls_match.group(1).upper() if cls_match else "3A"
        if cls_raw == "SLEEPER":
            cls_raw = "SL"
        elif cls_raw == "AC":
            cls_raw = "3A"

        travel_date = None
        if "tomorrow" in lower or "kal" in lower:
            travel_date = (date.today() + timedelta(days=1)).isoformat()
        elif "today" in lower or "aaj" in lower:
            travel_date = date.today().isoformat()
        else:
            iso_m = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", raw)
            if iso_m:
                travel_date = iso_m.group(1)

        pax_match = re.search(r"\b(?:for|passenger|name)\s+([A-Za-z][A-Za-z\s]{1,30}?)(?=\s+(?:from|to|in|on|tomorrow|today|\d{4,5})|$)", raw, re.IGNORECASE)
        pax_name = pax_match.group(1).strip() if pax_match else None

        return ParsedTrainIntent(
            intent="book_ticket",
            train_number=train_num,
            origin_station=origin,
            target_station=dest,
            travel_date=travel_date,
            travel_class=cls_raw,
            passenger_name=pax_name,
            detected_language=detected_lang,
            tts_language_code=tts_lang,
        )

    def _build_action_payload(self, parsed_intent: ParsedTrainIntent) -> tuple[Optional[str], Optional[Dict[str, Any]]]:
        """Construct structured UI confirmation payload for voice ticket booking."""
        if parsed_intent.intent == "book_ticket":
            return (
                "book_ticket",
                {
                    "train_number": parsed_intent.train_number or "",
                    "train_name": parsed_intent.train_name_query or "",
                    "from_station": parsed_intent.origin_station or "",
                    "to_station": parsed_intent.target_station or "",
                    "travel_date": parsed_intent.travel_date or date.today().isoformat(),
                    "travel_class": parsed_intent.travel_class or "3A",
                    "passenger_name": parsed_intent.passenger_name or "",
                },
            )
        return None, None

    async def handle_text_query(self, request: AssistantQueryRequest) -> AssistantQueryResponse:
        """Process natural-language text query with session memory and return grounded text + Sarvam audio."""
        session_id = (request.session_id or "").strip() or uuid4().hex
        session_ctx = self.session_store.get_or_create(session_id)

        # 1. Fast-path bare numeric queries, greetings & clear booking/food voice actions; otherwise use Gemini NLU
        fast_intent = (
            self._try_numeric_fast_path(request.text)
            or self._try_greeting_fast_path(request.text)
            or self._try_action_fast_path(request.text, session_ctx)
        )
        used_fast_path = fast_intent is not None
        parsed_intent = (
            fast_intent
            if fast_intent is not None
            else await self.llm_service.parse_user_query(request.text, session_context=session_ctx)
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

        # 2D. Voice Booking Action Payload
        action_type, action_data = self._build_action_payload(parsed_intent)

        # 3. Generate natural spoken reply grounded strictly in verified RailRadar data
        tts_language = normalize_sarvam_language_code(request.language_override) or parsed_intent.tts_language_code

        if action_type == "book_ticket" and action_data is not None:
            t_label = f"train {action_data['train_number']}" if action_data.get("train_number") else "your selected train"
            route_label = (
                f" from {action_data['from_station']} to {action_data['to_station']}"
                if action_data.get("from_station") and action_data.get("to_station")
                else ""
            )
            booking_templates = {
                "hi-IN": f"मैंने {t_label}{route_label} के लिए {action_data['travel_class']} क्लास टिकट का विवरण तैयार कर दिया है। कृपया स्क्रीन पर विवरण जांचकर कन्फर्म बटन दबाएं।",
                "bn-IN": f"আমি {t_label}{route_label}-এর জন্য {action_data['travel_class']} ক্লাস টিকিটের বিবরণ তৈরি করেছি। অনুগ্রহ করে স্ক্রিনে দেখে কনফার্ম করুন।",
                "ta-IN": f"{t_label}{route_label} ரயிலுக்கான {action_data['travel_class']} வகுப்பு டிக்கெட் விவரங்கள் தயாராக உள்ளன. திரையில் சரிபார்த்து உறுதிப்படுத்தவும்.",
                "te-IN": f"{t_label}{route_label} కోసం {action_data['travel_class']} తరగతి టికెట్ వివరాలను సిద్ధం చేశాను. దయచేసి స్క్రీన్‌పై సరిచూసి కన్ఫర్మ్ చేయండి.",
                "mr-IN": f"मी {t_label}{route_label} साठी {action_data['travel_class']} क्लास तिकीट तपशील तयार केले आहेत. कृपया स्क्रीनवर तपासून कन्फर्म करा.",
                "gu-IN": f"મેં {t_label}{route_label} માટે {action_data['travel_class']} ક્લાસ ટિકિટની વિગતો તૈયાર કરી છે. કૃપા કરીને સ્ક્રીન પર તપાસીને કન્ફર્મ કરો.",
                "kn-IN": f"{t_label}{route_label} ಗಾಗಿ {action_data['travel_class']} ದರ್ಜೆಯ ಟಿಕೆಟ್ ವಿವರಗಳನ್ನು ಸಿದ್ಧಪಡಿಸಲಾಗಿದೆ. ದಯವಿಟ್ಟು ಪರದೆಯ ಮೇಲೆ ಪರಿಶೀಲಿಸಿ ದೃಢೀಕರಿಸಿ.",
                "ml-IN": f"{t_label}{route_label} ട്രെയിനിനുള്ള {action_data['travel_class']} ക്ലാസ് ടിക്കറ്റ് വിവരങ്ങൾ തയ്യാറാണ്. ദയവായി സ്ക്രീനിൽ പരിശോധിച്ച് സ്ഥിരീകരിക്കുക.",
                "pa-IN": f"ਮੈਂ {t_label}{route_label} ਲਈ {action_data['travel_class']} ਕਲਾਸ ਟਿਕਟ ਦੇ ਵੇਰਵੇ ਤਿਆਰ ਕਰ ਦਿੱਤੇ ਹਨ। ਕਿਰਪਾ ਕਰਕੇ ਸਕ੍ਰੀਨ 'ਤੇ ਜਾਂਚ ਕਰਕੇ ਪੁਸ਼ਟੀ ਕਰੋ।",
                "od-IN": f"ମୁଁ {t_label}{route_label} ପାଇଁ {action_data['travel_class']} କ୍ଲାସ୍ ଟିକେଟ୍ ବିବରଣୀ ପ୍ରସ୍ତୁତ କରିଛି। ଦୟାକରି ସ୍କ୍ରିନରେ ଯାଞ୍ଚ କରି କନଫର୍ମ କରନ୍ତୁ।",
            }
            reply_text = booking_templates.get(
                tts_language,
                f"I have prepared your {action_data['travel_class']} ticket booking for {t_label}{route_label}. Please review and confirm your booking on screen.",
            )
        elif used_fast_path and train_data is not None and (not request.language_override or request.language_override == "en-IN"):
            reply_text = (
                train_data.target_station.voice_summary_target
                if train_data.target_station
                else train_data.voice_summary
            )
        elif used_fast_path and railway_error_msg and (not request.language_override or request.language_override == "en-IN"):
            reply_text = railway_error_msg
        else:
            reply_text = await self.llm_service.generate_spoken_reply(
                user_text=request.text,
                parsed_intent=parsed_intent,
                train_data=train_data,
                error_message=railway_error_msg,
                session_context=session_ctx,
                trains_between_data=trains_between_data,
                matched_trains=matched_trains,
                target_language_code=request.language_override,
            )

        # Save turn into session memory
        self.session_store.record_turn(
            session_id=session_id,
            user_text=request.text,
            assistant_reply=reply_text,
            train_number=parsed_intent.train_number,
            target_station=parsed_intent.target_station,
            language=request.language_override or parsed_intent.detected_language,
        )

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
            action_type=action_type,
            action_data=action_data,
            audio_base64=audio_base64,
            audio_format=audio_format,
            audio_sample_rate=audio_sample_rate,
            tts_provider="sarvam",
            tts_status=tts_status,
            tts_error=tts_error,
        )
