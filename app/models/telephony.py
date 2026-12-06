"""Pydantic schemas for outbound 'Call Me with Train Status' telephony."""

from datetime import datetime
import re
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


_PHONE_CLEAN_RE = re.compile(r"[\s\-()]+")


def normalize_phone_number(raw: str) -> str:
    """Normalize Indian 10-digit or E.164 phone numbers to +<country><digits> format."""
    cleaned = _PHONE_CLEAN_RE.sub("", (raw or "").strip())
    if not cleaned:
        raise ValueError("Phone number is required.")

    if cleaned.startswith("+"):
        digits = cleaned[1:]
        if not digits.isdigit() or not (10 <= len(digits) <= 15):
            raise ValueError("Invalid international phone number. Use format like +919876543210.")
        return f"+{digits}"

    if not cleaned.isdigit():
        raise ValueError("Phone number must contain only digits (or start with +).")

    # Strip leading 0 for Indian local dialing (e.g. 09876543210)
    if len(cleaned) == 11 and cleaned.startswith("0"):
        cleaned = cleaned[1:]

    if len(cleaned) == 10 and cleaned[0] in "6789":
        return f"+91{cleaned}"
    if len(cleaned) == 12 and cleaned.startswith("91") and cleaned[2] in "6789":
        return f"+{cleaned}"

    raise ValueError("Please enter a valid 10-digit Indian mobile number (e.g. 9876543210 or +919876543210).")


class OutboundCallRequest(BaseModel):
    """Request payload to place an outbound phone call with live train status."""

    phone_number: str = Field(..., description="Recipient mobile number (e.g. 9876543210 or +919876543210)")
    train_number: str = Field(..., description="4 or 5-digit Indian Railways train number (e.g. 12919)")
    station: Optional[str] = Field(None, description="Optional target station code or name for ETA")
    language: str = Field("hi-IN", description="Spoken language BCP-47 code (e.g. hi-IN, en-IN)")
    provider: Optional[str] = Field(None, description="Optional provider override: 'exotel', 'twilio', or 'demo'")

    @field_validator("phone_number")
    @classmethod
    def _validate_phone(cls, v: str) -> str:
        return normalize_phone_number(v)

    @field_validator("train_number")
    @classmethod
    def _validate_train_number(cls, v: str) -> str:
        cleaned = (v or "").strip()
        if not cleaned.isdigit() or not (4 <= len(cleaned) <= 5):
            raise ValueError("Train number must be a 4 or 5-digit number.")
        return cleaned


class OutboundCallResponse(BaseModel):
    """Response returned after initiating an outbound train-status phone call."""

    call_id: str
    provider: str
    provider_call_sid: Optional[str] = None
    status: str
    phone_number: str
    train_number: str
    train_name: Optional[str] = None
    station: Optional[str] = None
    language: str
    spoken_message: str
    audio_base64: Optional[str] = None
    detail: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class CallStatusRecord(BaseModel):
    """Persisted outbound call status record."""

    call_id: str
    provider: str
    provider_call_sid: Optional[str] = None
    status: str
    phone_number: str
    train_number: str
    train_name: Optional[str] = None
    station: Optional[str] = None
    language: str
    spoken_message: str
    duration_seconds: Optional[int] = None
    detail: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class CallListResponse(BaseModel):
    """List of recent outbound train-status calls."""

    calls: List[CallStatusRecord]
