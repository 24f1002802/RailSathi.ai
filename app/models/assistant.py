"""Schemas for Phase 2 LLM understanding and Sarvam AI voice output."""

from typing import List, Literal, Optional
from pydantic import BaseModel, Field

from app.models.train import LiveTrainResponse, TrainSearchResult, TrainsBetweenResponse


class ParsedTrainIntent(BaseModel):
    """Structured intent extracted by Gemini LLM from natural language user input."""

    intent: Literal[
        "live_status",
        "station_eta",
        "train_name_lookup",
        "trains_between",
        "clarification_needed",
        "unsupported",
    ] = Field(
        ...,
        description=(
            "'live_status' if user asks live running status of a train by number; "
            "'station_eta' if user asks when a train reaches a specific station; "
            "'train_name_lookup' if user mentions a train NAME without its 5-digit number (e.g. 'Malwa Express kahan hai?'); "
            "'trains_between' if user asks which trains run between two cities/stations (e.g. 'Gorakhpur se Banaras kaunsi train hai?'); "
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
        description="Origin/source station name or code when user asks for trains between two stations (e.g. 'Gorakhpur', 'NDLS').",
    )
    target_station: Optional[str] = Field(
        None,
        description="Target/destination station code (e.g. 'BPL', 'BNRS') or station name (e.g. 'Bhopal', 'Banaras').",
    )
    detected_language: Literal["hi", "hinglish", "en"] = Field(
        "hinglish",
        description="Language style of the user's input: 'hi' (Hindi), 'hinglish' (Hindi-English mix), or 'en' (English).",
    )
    tts_language_code: Literal["hi-IN", "en-IN"] = Field(
        "hi-IN",
        description="BCP-47 language code for Sarvam AI TTS ('hi-IN' for Hindi/Hinglish, 'en-IN' for English).",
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
    language_override: Optional[Literal["hi-IN", "en-IN"]] = Field(
        None,
        description="Optional BCP-47 language override for TTS output.",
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
    language_code: Literal["hi-IN", "en-IN"] = Field(..., description="Language code used for TTS output")
    train_data: Optional[LiveTrainResponse] = Field(
        None, description="Live railway data retrieved from RailRadar (if applicable)"
    )
    trains_between_data: Optional[TrainsBetweenResponse] = Field(
        None, description="Trains between two stations when user asks for route options"
    )
    matched_trains: List[TrainSearchResult] = Field(
        default_factory=list, description="Candidate trains when resolving a train name query"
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
    language_code: Literal["hi-IN", "en-IN"] = Field("hi-IN", description="BCP-47 language code")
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
