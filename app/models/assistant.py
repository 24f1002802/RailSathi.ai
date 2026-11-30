"""Schemas for Phase 2 LLM understanding and Sarvam AI voice output."""

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from app.models.train import LiveTrainResponse, TrainSearchResult, TrainsBetweenResponse

SarvamLanguageCode = Literal[
    "en-IN",
    "hi-IN",
    "bn-IN",
    "ta-IN",
    "te-IN",
    "mr-IN",
    "gu-IN",
    "kn-IN",
    "ml-IN",
    "pa-IN",
    "od-IN",
]

DetectedLanguageCode = Literal[
    "en",
    "hi",
    "hinglish",
    "bn",
    "ta",
    "te",
    "mr",
    "gu",
    "kn",
    "ml",
    "pa",
    "od",
]

SUPPORTED_INDIAN_LANGUAGES: List[Dict[str, str]] = [
    {"app_code": "en", "bcp47": "en-IN", "name": "English (India)", "native_name": "English"},
    {"app_code": "hi", "bcp47": "hi-IN", "name": "Hindi", "native_name": "हिंदी"},
    {"app_code": "hinglish", "bcp47": "hi-IN", "name": "Hinglish", "native_name": "Hinglish"},
    {"app_code": "bn", "bcp47": "bn-IN", "name": "Bengali", "native_name": "বাংলা"},
    {"app_code": "ta", "bcp47": "ta-IN", "name": "Tamil", "native_name": "தமிழ்"},
    {"app_code": "te", "bcp47": "te-IN", "name": "Telugu", "native_name": "తెలుగు"},
    {"app_code": "mr", "bcp47": "mr-IN", "name": "Marathi", "native_name": "मराठी"},
    {"app_code": "gu", "bcp47": "gu-IN", "name": "Gujarati", "native_name": "ગુજરાતી"},
    {"app_code": "kn", "bcp47": "kn-IN", "name": "Kannada", "native_name": "ಕನ್ನಡ"},
    {"app_code": "ml", "bcp47": "ml-IN", "name": "Malayalam", "native_name": "മലയാളം"},
    {"app_code": "pa", "bcp47": "pa-IN", "name": "Punjabi", "native_name": "ਪੰਜਾਬੀ"},
    {"app_code": "od", "bcp47": "od-IN", "name": "Odia", "native_name": "ଓଡ଼ିଆ"},
]

LANGUAGE_LABEL_BY_BCP47: Dict[str, str] = {
    "en-IN": "Indian English (Latin script)",
    "hi-IN": "Hindi (Devanagari script)",
    "bn-IN": "Bengali (Bangla script)",
    "ta-IN": "Tamil (Tamil script)",
    "te-IN": "Telugu (Telugu script)",
    "mr-IN": "Marathi (Devanagari script)",
    "gu-IN": "Gujarati (Gujarati script)",
    "kn-IN": "Kannada (Kannada script)",
    "ml-IN": "Malayalam (Malayalam script)",
    "pa-IN": "Punjabi (Gurmukhi script)",
    "od-IN": "Odia (Odia script)",
}


def normalize_sarvam_language_code(code: Optional[str]) -> Optional[str]:
    """Normalize ISO/BCP-47 variants (such as 'or-IN' -> 'od-IN') to Sarvam Bulbul codes."""
    if not code:
        return None
    cleaned = code.strip()
    if cleaned.lower() == "or-in":
        return "od-IN"
    if cleaned in LANGUAGE_LABEL_BY_BCP47:
        return cleaned
    return None


class ParsedTrainIntent(BaseModel):
    """Structured intent extracted by Gemini LLM from natural language user input."""

    intent: Literal[
        "live_status",
        "station_eta",
        "train_name_lookup",
        "trains_between",
        "book_ticket",
        "order_food",
        "clarification_needed",
        "unsupported",
    ] = Field(
        ...,
        description=(
            "'live_status' if user asks live running status of a train by number; "
            "'station_eta' if user asks when a train reaches a specific station; "
            "'train_name_lookup' if user mentions a train NAME without its 5-digit number (e.g. 'Malwa Express kahan hai?'); "
            "'trains_between' if user asks which trains run between two cities/stations (e.g. 'Gorakhpur se Banaras kaunsi train hai?'); "
            "'book_ticket' if user wants to book a train ticket; "
            "'order_food' if user wants to order food/snacks/meals on a train or station; "
            "'clarification_needed' if neither train number, train name, nor route is given; "
            "'unsupported' if unrelated to Indian Railways."
        ),
    )
    train_number: Optional[str] = Field(
        None,
        description="4 or 5-digit Indian Railways train number explicitly mentioned. Never guess.",
    )
    train_name_query: Optional[str] = Field(
        None,
        description="Train name mentioned by the user when train_number is unknown (e.g. 'Malwa Express', 'Banaras InterCity').",
    )
    origin_station: Optional[str] = Field(
        None,
        description="Origin/source station name or code when user asks for trains between two stations or ticket booking.",
    )
    target_station: Optional[str] = Field(
        None,
        description="Target/destination station code (e.g. 'BPL', 'BNRS') or station name (e.g. 'Bhopal', 'Banaras').",
    )
    travel_date: Optional[str] = Field(
        None,
        description="Travel date if mentioned (YYYY-MM-DD, 'today', or 'tomorrow').",
    )
    travel_class: Optional[str] = Field(
        None,
        description="Ticket class if mentioned (SL, 3A, 2A, 1A, CC, 2S).",
    )
    passenger_name: Optional[str] = Field(
        None,
        description="Passenger name if provided during voice ticket booking.",
    )
    food_item: Optional[str] = Field(
        None,
        description="Food item requested if intent is 'order_food' (e.g. 'Veg Thali', 'Biryani', 'Masala Dosa', 'Chai Samosa').",
    )
    food_quantity: int = Field(
        1,
        ge=1,
        le=20,
        description="Quantity of the food item requested.",
    )
    coach_seat: Optional[str] = Field(
        None,
        description="Coach or seat number if mentioned for food delivery (e.g. 'B2 34').",
    )
    detected_language: DetectedLanguageCode = Field(
        "hinglish",
        description=(
            "Language style of the user's input: 'en', 'hi', 'hinglish', "
            "'bn', 'ta', 'te', 'mr', 'gu', 'kn', 'ml', 'pa', or 'od'."
        ),
    )
    tts_language_code: SarvamLanguageCode = Field(
        "hi-IN",
        description="BCP-47 language code for Sarvam AI TTS (11 Indian languages supported by Bulbul v3).",
    )
    clarification_question: Optional[str] = Field(
        None,
        description="Polite question to ask the user in their language if train number is missing.",
    )


class AssistantQueryRequest(BaseModel):
    """User text query into RailSaathi AI Assistant."""

    text: str = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="Natural language query in Hindi, Hinglish, or English.",
        examples=["15103 Banaras kab pahunchegi?"],
    )
    include_audio: bool = Field(
        True, description="Whether to synthesize voice audio using Sarvam AI TTS."
    )
    speaker: Optional[str] = Field(
        None,
        description="Optional Sarvam AI speaker override (e.g. 'priya', 'shubh', 'ritu', 'rahul' for bulbul:v3).",
    )
    pace: float = Field(
        1.0,
        ge=0.5,
        le=2.0,
        description="Speaking speed multiplier for Sarvam TTS (0.5 to 2.0).",
    )
    language_override: Optional[SarvamLanguageCode] = Field(
        None,
        description="Optional BCP-47 language override for TTS output (11 Indian languages + English).",
    )
    session_id: Optional[str] = Field(
        None,
        description="Optional session or future telephony call ID.",
    )


class AssistantQueryResponse(BaseModel):
    """Combined NLU, grounded railway data, conversational reply, and Sarvam TTS audio response."""

    session_id: Optional[str] = Field(
        None, description="Active conversation session ID for multi-turn follow-ups"
    )
    user_text: str = Field(..., description="Original user input text")
    parsed_intent: ParsedTrainIntent = Field(..., description="Structured understanding extracted by LLM")
    reply_text: str = Field(..., description="Natural spoken-ready reply text grounded in real train data")
    language_code: SarvamLanguageCode = Field(..., description="Language code used for TTS output")
    train_data: Optional[LiveTrainResponse] = Field(
        None, description="Live railway data retrieved from RailRadar (if applicable)"
    )
    trains_between_data: Optional[TrainsBetweenResponse] = Field(
        None, description="Trains between two stations when user asks for route options"
    )
    matched_trains: List[TrainSearchResult] = Field(
        default_factory=list, description="Candidate trains when resolving a train name query"
    )
    action_type: Optional[Literal["book_ticket", "order_food"]] = Field(
        None, description="Interactive frontend action triggered by voice command (ticket booking or food order)."
    )
    action_data: Optional[Dict[str, Any]] = Field(
        None, description="Structured pre-filled booking or food order parameters for user confirmation."
    )
    audio_base64: Optional[str] = Field(
        None, description="Base64-encoded audio returned by Sarvam AI TTS"
    )
    audio_format: Optional[str] = Field(
        None, description="Audio codec format (e.g. 'wav', 'mp3')"
    )
    audio_sample_rate: Optional[int] = Field(
        None, description="Audio sampling rate in Hz (e.g. 22050, 8000)"
    )
    tts_provider: str = Field("sarvam", description="Text-to-Speech provider name")
    tts_status: Literal["success", "skipped_disabled", "skipped_no_api_key", "failed"] = Field(
        ..., description="Status of Sarvam TTS audio synthesis"
    )
    tts_error: Optional[str] = Field(
        None, description="Error details if TTS synthesis failed"
    )


class TTSRequest(BaseModel):
    """Direct Sarvam AI Text-to-Speech synthesis request."""

    text: str = Field(..., min_length=1, max_length=2500, description="Text to synthesize")
    language_code: SarvamLanguageCode = Field("hi-IN", description="BCP-47 language code (11 Indian languages + English)")
    speaker: Optional[str] = Field(None, description="Speaker name matching the configured Bulbul model")
    pace: float = Field(1.0, ge=0.5, le=2.0, description="Speaking speed multiplier")
    sample_rate: Optional[int] = Field(None, description="Sample rate in Hz (8000, 16000, 22050, 24000)")
    output_codec: Literal["wav", "mp3", "mulaw", "alaw", "linear16"] = Field(
        "wav", description="Audio format codec"
    )


class TTSResponse(BaseModel):
    """Direct Sarvam AI TTS response."""

    request_id: Optional[str] = Field(None, description="Sarvam AI request trace ID")
    audio_base64: str = Field(..., description="Base64-encoded synthesized audio")
    audio_format: str = Field(..., description="Audio codec format")
    sample_rate: int = Field(..., description="Audio sampling rate in Hz")
    language_code: str = Field(..., description="BCP-47 language code used")
    speaker: str = Field(..., description="Speaker voice used")
    model: str = Field(..., description="Sarvam Bulbul model used")


class STTResponse(BaseModel):
    """Direct Sarvam AI Speech-to-Text transcription response."""

    request_id: Optional[str] = Field(None, description="Sarvam AI request trace ID")
    transcript: str = Field(..., description="Transcribed user speech text")
    language_code: Optional[str] = Field(None, description="Detected or used BCP-47 language code")
    model: str = Field(..., description="Sarvam STT model used")
