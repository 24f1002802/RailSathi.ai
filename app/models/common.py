"""Common schema models."""

from typing import Optional
from pydantic import BaseModel, Field


class WelcomeResponse(BaseModel):
    """API welcome and operational status response."""

    service: str = Field(..., description="Service name")
    message: str = Field(..., description="Welcome greeting")
    status: str = Field(..., description="API operational status")
    version: str = Field(..., description="API version")
    docs_url: str = Field(..., description="URL to interactive API documentation")
    ui_url: str = Field("/ui", description="URL to Voice Preview & Testing Station")


class ErrorResponse(BaseModel):
    """Standardized error response schema."""

    error: str = Field(..., description="Human-readable error description")
    code: str = Field(..., description="Machine-readable error code")
    details: Optional[str] = Field(None, description="Detailed explanation or actionable guidance")
