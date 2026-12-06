"""Google Gemini LLM service for understanding user queries and generating spoken railway replies."""

import json
import logging
import re
from datetime import datetime
from typing import Any, List, Optional

from google import genai
from google.genai import types

from app.config import Settings, get_settings
from app.models.assistant import LANGUAGE_LABEL_BY_BCP47, ParsedTrainIntent
from app.models.train import LiveTrainResponse, ScannedTicketInfo, TrainSearchResult, TrainsBetweenResponse
from app.services.session_service import SessionContext

logger = logging.getLogger(__name__)


class LLMServiceError(Exception):
    """Base exception for LLM service errors."""

    def __init__(self, message: str, code: str = "LLM_SERVICE_ERROR"):
        super().__init__(message)
        self.message = message
        self.code = code


class LLMConfigurationError(LLMServiceError):
    """Raised when GEMINI_API_KEY is missing or empty."""

    def __init__(self, message: str = "GEMINI_API_KEY is not configured in .env."):
        super().__init__(message, code="LLM_NOT_CONFIGURED")


class LLMUpstreamError(LLMServiceError):
    """Raised when Gemini API returns an error or times out."""

    def __init__(self, message: str = "Gemini LLM request failed."):
        super().__init__(message, code="LLM_UPSTREAM_ERROR")


NLU_SYSTEM_INSTRUCTION = """You are RailSaathi's Natural Language Understanding (NLU) module for Indian Railways queries.
Users will speak or type in Hindi, Hinglish (Hindi written in Latin script), English, or other Indian languages—often informally, indirectly, or with conversational filler (e.g. on a phone call).

Your job is to understand what the user ACTUALLY wants to know, even when they don't ask straightforwardly:
- Indirect/conversational examples:
  * "Yaar main station pe khada hoon, Malwa wali gaadi kitni der mein aayegi?" -> intent="train_name_lookup", train_name_query="Malwa"
  * "12919 pakadni hai, ghar se niklun ya abhi time hai?" / "Kya 12919 cancel toh nahi hui?" -> intent="live_status", train_number="12919"
  * "Main Bhopal mein hoon, 12919 kab tak milegi?" -> intent="station_eta", train_number="12919", target_station="Bhopal"
  * "Kal subah Banaras pahunchna hai Gorakhpur se, kya karun?" -> intent="trains_between", origin_station="Gorakhpur", target_station="Banaras"
  * "Bhookh lagi hai, coach B2 mein khana aa sakta hai?" -> intent="order_food", coach_seat="B2"

Extract structured intent from the user's text:
1. intent:
   - "station_eta": User asks when/whether a train (identified by number) will reach a specific station, or mentions waiting at/travelling to a station for that train.
   - "live_status": User asks general running status, location, delay, or cancellation/schedule of a train by number without a specific target station.
   - "train_name_lookup": User mentions a train by NAME (even casually like "Malwa wali gaadi", "Intercity", "Rajdhani") without giving its 4 or 5-digit number. Extract train_name_query and optional target_station!
   - "trains_between": User asks which trains run between two cities/stations, or says they need to travel from A to B. Extract origin_station and target_station!
   - "book_ticket": User wants to book a train ticket or reserve a seat. Extract train_number/train_name_query, origin_station, target_station, travel_class (SL/3A/2A/1A/CC/2S), travel_date, passenger_name.
   - "order_food": User wants to order food/meals/snacks on a train or station. Extract food_item, food_quantity, train_number, target_station, coach_seat.
   - "clarification_needed": User's intent is railway-related, OR they gave only partial info (e.g. only destination "Mujhe Bhopal jaana hai", or "Meri train kitni late hai?" with no train/route). NEVER guess or invent a train number!
   - "unsupported": Query is completely unrelated to Indian Railways or trains.
2. train_number: Extract the exact 4 or 5-digit train number if provided (including spoken digits converted to digits). Set null if not provided. NEVER invent or hallucinate a train number.
3. train_name_query: Extract the train name if user didn't give a number (e.g., "Malwa Express", "Banaras InterCity", "Mumbai Rajdhani"). Set null if train_number is already given or no train name is mentioned.
4. origin_station: Extract the source/origin city or station ONLY when user asks for trains between two stations (e.g. "Gorakhpur" in "Gorakhpur se Banaras"). Set null otherwise.
5. target_station: Extract the destination/target station code (e.g., "BPL", "BNRS", "MTJ") or station name (e.g., "Bhopal", "Banaras", "Mathura", "Gorakhpur") if mentioned. Set null if none.
6. MULTI-TURN FOLLOW-UPS: If SESSION_CONTEXT is provided and the user asks a follow-up question WITHOUT repeating the train number (e.g., "Aur Banaras kab pahunchegi?", "Platform kaunsa hai?", "Kitna late hai?", "Ghar se niklun kya?"), carry forward active_train_number from SESSION_CONTEXT! Similarly, if the user asks about platform/timing without naming a station and active_target_station is set, carry forward active_target_station. If the user names a NEW train number or train name or route, replace the previous one.
7. detected_language: "hi" (Hindi), "hinglish" (Hindi words in Latin script / mixed), "en" (English), "bn" (Bengali), "ta" (Tamil), "te" (Telugu), "mr" (Marathi), "gu" (Gujarati), "kn" (Kannada), "ml" (Malayalam), "pa" (Punjabi), or "od" (Odia).
8. tts_language_code: Map detected_language to Sarvam Bulbul BCP-47 code: "hi-IN" (for hi/hinglish), "en-IN" (en), "bn-IN" (bn), "ta-IN" (ta), "te-IN" (te), "mr-IN" (mr), "gu-IN" (gu), "kn-IN" (kn), "ml-IN" (ml), "pa-IN" (pa), "od-IN" (od).
9. clarification_question: If intent is "clarification_needed" or "unsupported", write a warm, context-aware 1-sentence question in the user's detected language asking for the specific missing detail:
   - If they only gave a destination (e.g. "Mujhe Bhopal jaana hai"), ask which station they are travelling from (or their train number).
   - If they only gave an origin (e.g. "Gorakhpur se jaana hai"), ask where they want to go (or their train number).
   - Otherwise, ask politely for the 5-digit train number, train name, or from-and-to stations.
"""

REPLY_SYSTEM_INSTRUCTION = """You are RailSaathi, a polite, helpful, voice-first Indian Railway AI assistant speaking to a passenger (including over phone calls).

STRICT RULES:
1. ZERO HALLUCINATION: Use ONLY facts explicitly present in VERIFIED_RAILWAY_DATA (or VERIFIED_TRAINS_BETWEEN / MATCHED_TRAINS). Never invent station names, platform numbers, arrival times, speeds, or delays. If a field is missing or null, omit it or say it is unavailable.
2. UNDERSTAND INDIRECT QUESTIONS: Address the user's real underlying concern directly using verified facts (e.g. if they ask "ghar se niklun kya?" or "kitni der aur wait karun?", state the verified delay and expected arrival time clearly so they can decide). If MATCHED_TRAINS has multiple trains for a name lookup, state the status of the top match and briefly mention the other matching train numbers/names in case they meant another one.
3. DATA FRESHNESS TRANSPARENCY:
   - If data_freshness is "STALE", explicitly warn the user that the tracking update is old (over 45 minutes ago).
   - If running_status is "Not Started Yet" or data_freshness is "ESTIMATED", clearly convey that it is based on scheduled/estimated data or has not departed yet.
4. VOICE & PRONUNCIATION STYLE (FOR SARVAM TTS):
   - Output PLAIN SPOKEN TEXT ONLY suitable for Sarvam AI Text-to-Speech.
   - NO markdown formatting (*, **, #, bullets), NO emojis, NO URLs.
   - TRAIN NUMBER PRONUNCIATION: Always format 4/5-digit train numbers spaced digit-by-digit or in short pairs so TTS never reads them as large currency/lakh numbers! For example, write "ट्रेन नंबर 1 5 1 0 3" (or "train 1 5 1 0 3"), NEVER "पंद्रह हज़ार एक सौ तीन".
   - Keep responses natural, warm, and concise (2 to 4 short sentences; for trains_between list top 2-3 options concisely).
   - TARGET LANGUAGE: If target_reply_language is provided in context, write your entire response in that exact language & native script! Otherwise respond in the user's detected_language in natural spoken script (e.g., Devanagari for Hindi/Marathi, Bengali for bn, Tamil for ta, Telugu for te, Gujarati for gu, Kannada for kn, Malayalam for ml, Gurmukhi for pa, Odia for od, or clear Indian English for en).
"""


class LLMService:
    """Async wrapper over Google Gemini (`google-genai`) for NLU and grounded voice replies."""

    FALLBACK_MODELS = (
        "gemini-3.5-flash-lite",
        "gemini-3.5-flash",
        "gemini-3.1-flash-lite",
        "gemini-3.8-flash",
    )

    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Optional[Any] = None,
    ):
        self.settings = settings or get_settings()
        self._client = client
        self.model = self.settings.GEMINI_MODEL

    def _get_client(self) -> Any:
        """Return injected client or initialize a Gemini client from settings."""
        if self._client is not None:
            return self._client
        if not self.settings.GEMINI_API_KEY or not self.settings.GEMINI_API_KEY.strip():
            raise LLMConfigurationError(
                "GEMINI_API_KEY is not configured. Please add your Gemini API key to .env."
            )
        timeout_ms = int(self.settings.GEMINI_TIMEOUT_SECONDS * 1000)
        self._client = genai.Client(
            api_key=self.settings.GEMINI_API_KEY.strip(),
            http_options=types.HttpOptions(
                timeout=timeout_ms,
                retry_options=types.HttpRetryOptions(attempts=1),
            ),
        )
        return self._client

    def _candidate_models(self) -> list[str]:
        """Ordered unique model list starting with configured GEMINI_MODEL."""
        seen = set()
        models = []
        for m in (self.model, *self.FALLBACK_MODELS):
            if m and m not in seen:
                seen.add(m)
                models.append(m)
        return models

    async def _generate_with_fallback(self, contents: Any, config: types.GenerateContentConfig) -> Any:
        """Try primary model and automatically fail over on 404/503/429 model-availability errors."""
        client = self._get_client()
        last_exc: Optional[Exception] = None

        for model_name in self._candidate_models():
            try:
                return await client.aio.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
            except Exception as exc:
                last_exc = exc
                err_str = str(exc).upper()
                is_retryable_model_err = any(
                    code in err_str
                    for code in (
                        "503",
                        "UNAVAILABLE",
                        "504",
                        "DEADLINE_EXCEEDED",
                        "TIMEOUT",
                        "404",
                        "NOT_FOUND",
                        "429",
                        "RESOURCE_EXHAUSTED",
                    )
                )
                if is_retryable_model_err:
                    logger.warning("Gemini model '%s' unavailable (%s); trying next fallback.", model_name, str(exc)[:120])
                    continue
                raise

        assert last_exc is not None
        raise last_exc

    async def parse_user_query(
        self,
        user_text: str,
        session_context: Optional[SessionContext] = None,
    ) -> ParsedTrainIntent:
        """Extract train number, target station, intent, and language from natural text."""
        nlu_input = user_text
        if session_context and (session_context.last_train_number or session_context.history):
            ctx_payload = {
                "active_train_number": session_context.last_train_number,
                "active_target_station": session_context.last_target_station,
                "recent_turns": [
                    {"role": t.role, "text": t.text} for t in session_context.history[-4:]
                ],
                "current_user_message": user_text,
            }
            nlu_input = "SESSION_CONTEXT:\n" + json.dumps(ctx_payload, ensure_ascii=False)

        try:
            response = await self._generate_with_fallback(
                contents=nlu_input,
                config=types.GenerateContentConfig(
                    system_instruction=NLU_SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=ParsedTrainIntent,
                    temperature=0.1,
                ),
            )
        except LLMServiceError:
            raise
        except Exception as exc:
            logger.error("Gemini NLU error: %s", exc)
            raise LLMUpstreamError(f"Failed to understand user query via Gemini: {str(exc)}") from exc

        if getattr(response, "parsed", None) is not None:
            if isinstance(response.parsed, ParsedTrainIntent):
                return response.parsed
            return ParsedTrainIntent.model_validate(response.parsed)

        if getattr(response, "text", None):
            try:
                return ParsedTrainIntent.model_validate_json(response.text)
            except Exception as exc:
                logger.error("Failed to parse Gemini structured output JSON: %s", exc)
                raise LLMUpstreamError("Gemini returned malformed structured intent.") from exc

        raise LLMUpstreamError("Gemini returned an empty response during intent extraction.")

    async def generate_spoken_reply(
        self,
        user_text: str,
        parsed_intent: ParsedTrainIntent,
        train_data: Optional[LiveTrainResponse] = None,
        error_message: Optional[str] = None,
        session_context: Optional[SessionContext] = None,
        trains_between_data: Optional[TrainsBetweenResponse] = None,
        matched_trains: Optional[List[TrainSearchResult]] = None,
        target_language_code: Optional[str] = None,
    ) -> str:
        """Generate a factual, TTS-ready conversational reply grounded strictly in railway data."""
        # For clarification or unsupported queries without railway data, return clean prompt
        if (
            train_data is None
            and trains_between_data is None
            and not matched_trains
            and error_message is None
            and parsed_intent.clarification_question
            and not target_language_code
        ):
            return parsed_intent.clarification_question

        # Build lean verified context payload for Gemini
        verified_context: dict[str, Any] = {
            "user_query": user_text,
            "detected_language": parsed_intent.detected_language,
            "intent": parsed_intent.intent,
        }
        effective_bcp47 = target_language_code or parsed_intent.tts_language_code
        if effective_bcp47 in LANGUAGE_LABEL_BY_BCP47:
            verified_context["target_reply_language"] = LANGUAGE_LABEL_BY_BCP47[effective_bcp47]
        if session_context and session_context.history:
            verified_context["recent_conversation"] = [
                {"role": t.role, "text": t.text} for t in session_context.history[-4:]
            ]

        if train_data is not None:
            # Exclude huge full route array; keep target_station + immediate upcoming halts
            data_dict = train_data.model_dump(exclude={"all_stations", "raw_data_summary"})
            data_dict["upcoming_stations"] = data_dict.get("upcoming_stations", [])[:5]
            verified_context["VERIFIED_RAILWAY_DATA"] = data_dict

        if trains_between_data is not None:
            between_dict = trains_between_data.model_dump()
            between_dict["trains"] = between_dict.get("trains", [])[:5]
            verified_context["VERIFIED_TRAINS_BETWEEN"] = between_dict

        if matched_trains:
            verified_context["MATCHED_TRAINS"] = [m.model_dump() for m in matched_trains[:3]]

        if error_message:
            verified_context["ERROR_CONTEXT"] = error_message

        prompt = (
            "Generate a concise, polite spoken response for the caller based strictly on this verified JSON context:\n"
            + json.dumps(verified_context, ensure_ascii=False, indent=2)
        )

        try:
            response = await self._generate_with_fallback(
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=REPLY_SYSTEM_INSTRUCTION,
                    temperature=0.2,
                ),
            )
        except LLMServiceError:
            raise
        except Exception as exc:
            logger.error("Gemini reply generation error: %s", exc)
            raise LLMUpstreamError(f"Failed to generate conversational reply via Gemini: {str(exc)}") from exc

        reply_text = (getattr(response, "text", None) or "").strip()
        if not reply_text:
            if train_data is not None:
                return train_data.voice_summary
            raise LLMUpstreamError("Gemini returned an empty spoken reply.")

        # Strip accidental markdown formatting just in case
        return reply_text.replace("**", "").replace("*", "").replace("#", "").strip()

    _SCAN_PLACEHOLDERS = frozenset({
        "null", "none", "n/a", "na", "nan", "unknown", "not visible", "not available",
        "unavailable", "not shown", "not found", "origin", "destination", "source",
        "from", "to", "station", "city", "address", "tbd", "tba", "passenger",
        "scanned passenger", "coach / seat", "train", "-", "--", "---", "xxx",
    })
    _VALID_TRAVEL_CLASSES = frozenset({"SL", "3A", "2A", "1A", "CC", "2S", "EC", "3E", "GEN", "GN"})

    @classmethod
    def _clean_scan_field(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = " ".join(str(value).strip().split())
        if not cleaned or cleaned.lower() in cls._SCAN_PLACEHOLDERS:
            return None
        return cleaned

    @classmethod
    def sanitize_scanned_ticket(cls, info: ScannedTicketInfo) -> ScannedTicketInfo:
        """Normalize OCR fields and strip synthetic placeholder/invalid values to prevent hallucinations."""
        train_raw = cls._clean_scan_field(info.train_number)
        train_number: Optional[str] = None
        if train_raw:
            match = re.search(r"\b(\d{4,5})\b", train_raw)
            if match and not re.fullmatch(r"0{4,5}", match.group(1)):
                train_number = match.group(1)

        pnr_raw = cls._clean_scan_field(info.pnr)
        pnr: Optional[str] = None
        if pnr_raw:
            digits = re.sub(r"[\s-]+", "", pnr_raw)
            if re.fullmatch(r"\d{10}", digits):
                pnr = digits

        date_raw = cls._clean_scan_field(info.travel_date)
        travel_date: Optional[str] = None
        if date_raw and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_raw):
            try:
                datetime.strptime(date_raw, "%Y-%m-%d")
                travel_date = date_raw
            except ValueError:
                travel_date = None

        cls_raw = cls._clean_scan_field(info.travel_class)
        travel_class = cls_raw.upper() if cls_raw and cls_raw.upper() in cls._VALID_TRAVEL_CLASSES else None

        def _clean_station(raw_val: Optional[str]) -> Optional[str]:
            st = cls._clean_scan_field(raw_val)
            if not st or len(st) > 64 or not re.search(r"[A-Za-z]{2,}", st):
                return None
            if "@" in st or "http://" in st.lower() or "https://" in st.lower():
                return None
            return st

        from_station = _clean_station(info.from_station)
        to_station = _clean_station(info.to_station)

        is_valid = bool(info.is_valid_ticket_or_board)
        rejection_reason = cls._clean_scan_field(info.rejection_reason)
        if from_station and to_station and from_station.lower() == to_station.lower():
            is_valid = False
            rejection_reason = rejection_reason or "Origin and destination stations cannot be the same."

        return ScannedTicketInfo(
            is_valid_ticket_or_board=is_valid,
            rejection_reason=rejection_reason,
            train_number=train_number,
            train_name=cls._clean_scan_field(info.train_name),
            pnr=pnr,
            from_station=from_station,
            to_station=to_station,
            travel_date=travel_date,
            travel_class=travel_class,
            coach_seat=cls._clean_scan_field(info.coach_seat),
            passenger_name=cls._clean_scan_field(info.passenger_name),
            confidence_note=cls._clean_scan_field(info.confidence_note),
            verified_by_railway=bool(info.verified_by_railway),
        )

    async def extract_ticket_from_image(
        self,
        image_bytes: bytes,
        mime_type: str = "image/jpeg",
    ) -> ScannedTicketInfo:
        """Use Gemini multimodal vision to extract train/ticket fields from a ticket or station board image."""
        prompt = (
            "You are a strict Indian Railways document & ticket verifier. First decide whether this image is genuinely "
            "a legible Indian Railways ticket (printed PRS ticket, IRCTC e-ticket screenshot, or SMS reservation) or a "
            "railway station platform indicator board.\n"
            "- Set is_valid_ticket_or_board=false and explain in rejection_reason (leaving all other fields null) if the image "
            "is NOT an Indian Railways ticket/board (for example: random photo, selfie, ID card, bus/flight ticket, bill, meme, "
            "or blurry/unreadable/cropped text missing train or station details).\n"
            "- NEVER guess, infer, or invent missing fields. Extract ONLY text clearly readable in the image:\n"
            "  train_number (exact 4 or 5 digits), train_name, pnr (exact 10 digits), from_station (railway station name/code), "
            "to_station (railway station name/code), travel_date (YYYY-MM-DD if printed), travel_class (SL/3A/2A/1A/CC/2S), "
            "coach_seat (e.g. 'B2 / 34'), passenger_name, and a short confidence_note.\n"
            "- Leave any unreadable or missing field as null."
        )
        try:
            image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
            response = await self._generate_with_fallback(
                contents=[image_part, prompt],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=ScannedTicketInfo,
                    temperature=0.0,
                ),
            )
        except LLMServiceError:
            raise
        except Exception as exc:
            logger.error("Gemini ticket vision scan error: %s", exc)
            raise LLMUpstreamError(f"Failed to scan ticket image via Gemini: {str(exc)}") from exc

        parsed: Optional[ScannedTicketInfo] = None
        if getattr(response, "parsed", None) is not None:
            if isinstance(response.parsed, ScannedTicketInfo):
                parsed = response.parsed
            else:
                parsed = ScannedTicketInfo.model_validate(response.parsed)
        elif getattr(response, "text", None):
            try:
                parsed = ScannedTicketInfo.model_validate_json(response.text)
            except Exception as exc:
                logger.error("Failed to parse Gemini scanned ticket JSON: %s", exc)
                raise LLMUpstreamError("Gemini returned malformed ticket extraction JSON.") from exc

        if parsed is None:
            raise LLMUpstreamError("Gemini returned an empty response while scanning ticket image.")

        return self.sanitize_scanned_ticket(parsed)
