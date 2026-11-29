"""Sarvam AI Speech-to-Text (STT) service using Saaras models for Hindi, Hinglish, and English audio."""

import logging
from typing import Optional, Tuple

import httpx

from app.config import Settings, get_settings
from app.services.sarvam_tts_service import (
    SarvamAPIError,
    SarvamAuthError,
    SarvamConfigurationError,
    SarvamRateLimitError,
    SarvamTimeoutError,
)

logger = logging.getLogger(__name__)


def _normalize_audio_content_type(content_type: Optional[str]) -> str:
    """Strip MIME parameters (e.g. ';codecs=opus') so Sarvam STT accepts browser recordings."""
    base = (content_type or "").split(";", 1)[0].strip().lower()
    if not base:
        return "audio/webm"
    if base == "audio/m4a":
        return "audio/x-m4a"
    return base


class SarvamSTTService:
    """Async client for Sarvam AI Saaras Speech-to-Text REST API."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Optional[httpx.AsyncClient] = None,
    ):
        self.settings = settings or get_settings()
        self.client = client
        self.base_url = self.settings.SARVAM_BASE_URL.rstrip("/")
        self.api_key = self.settings.SARVAM_API_KEY
        self.default_model = self.settings.SARVAM_STT_MODEL
        self.timeout = self.settings.SARVAM_TIMEOUT_SECONDS

    @property
    def is_configured(self) -> bool:
        """Return True if a non-empty Sarvam API key is configured."""
        return bool(self.api_key and self.api_key.strip())

    async def transcribe_audio(
        self,
        audio_bytes: bytes,
        filename: str = "audio.webm",
        content_type: str = "audio/webm",
        language_code: str = "unknown",
        mode: str = "transcribe",
    ) -> Tuple[str, Optional[str], Optional[str], str]:
        """Transcribe uploaded audio into text via Sarvam AI STT.

        Returns:
            Tuple of (transcript, detected_language_code, request_id, model_used)
        """
        if not self.is_configured:
            raise SarvamConfigurationError(
                "SARVAM_API_KEY is not configured. Please add your Sarvam subscription key to .env."
            )

        if not audio_bytes:
            raise SarvamAPIError("Uploaded audio file is empty.")

        endpoint = f"{self.base_url}/speech-to-text"
        headers = {
            "api-subscription-key": self.api_key.strip(),
        }
        data = {
            "model": self.default_model,
            "mode": mode,
            "language_code": language_code,
        }
        normalized_content_type = _normalize_audio_content_type(content_type)
        files = {
            "file": (filename or "audio.webm", audio_bytes, normalized_content_type),
        }

        try:
            if self.client is not None:
                response = await self.client.post(
                    endpoint, data=data, files=files, headers=headers, timeout=self.timeout
                )
            else:
                async with httpx.AsyncClient() as client:
                    response = await client.post(
                        endpoint, data=data, files=files, headers=headers, timeout=self.timeout
                    )
        except httpx.TimeoutException as exc:
            logger.error("Timeout contacting Sarvam STT: %s", exc)
            raise SarvamTimeoutError("Sarvam AI STT request timed out.") from exc
        except httpx.RequestError as exc:
            logger.error("Network error contacting Sarvam STT: %s", exc)
            raise SarvamAPIError(f"Network error contacting Sarvam AI STT: {str(exc)}") from exc

        status = response.status_code
        if status == 200:
            try:
                body = response.json()
            except Exception as exc:
                raise SarvamAPIError("Invalid JSON returned by Sarvam AI STT.") from exc

            transcript = str(body.get("transcript") or "").strip()
            if not transcript:
                raise SarvamAPIError("Sarvam AI STT could not detect clear speech in the audio.")

            return (
                transcript,
                body.get("language_code"),
                body.get("request_id"),
                self.default_model,
            )

        elif status in (401, 403):
            raise SarvamAuthError("Sarvam AI authentication failed. Check SARVAM_API_KEY in .env.")
        elif status == 429:
            raise SarvamRateLimitError("Sarvam AI rate limit exceeded. Please retry shortly.")
        elif status == 400:
            raise SarvamAPIError(f"Sarvam AI rejected the STT audio payload: {response.text}")
        else:
            raise SarvamAPIError(f"Sarvam AI STT error (HTTP {status}): {response.text}")
