"""Health check schema models."""

from datetime import datetime
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str = Field(..., description="System health status ('healthy' or 'degraded')")
    service: str = Field(..., description="Service name")
    version: str = Field(..., description="Application version")
    railradar_configured: bool = Field(
        ..., description="Indicates whether RailRadar API credentials are set"
    )
    gemini_configured: bool = Field(
        False, description="Indicates whether Gemini LLM API credentials are set"
    )
    sarvam_configured: bool = Field(
        False, description="Indicates whether Sarvam AI TTS credentials are set"
    )
    timestamp: datetime = Field(..., description="Current server time (UTC)")
