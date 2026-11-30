"""Sarvam AI Text-to-Speech (TTS) service for Indian languages and Hinglish voice output."""

import hashlib
import logging
from typing import Optional, Tuple

import httpx

from app.config import Settings, get_settings
from app.services.cache_service import TTLCache

logger = logging.getLogger(__name__)


class SarvamTTSError(Exception):
    """Base exception for Sarvam AI TTS errors."""

    def __init__(self, message: str, code: str = "SARVAM_TTS_ERROR"):
        super().__init__(message)
        self.message = message
        self.code = code


class SarvamConfigurationError(SarvamTTSError):
    """Raised when SARVAM_API_KEY is not configured."""

    def __init__(self, message: str = "SARVAM_API_KEY is not configured in .env."):
        super().__init__(message, code="SARVAM_NOT_CONFIGURED")


class SarvamAuthError(SarvamTTSError):
    """Raised when Sarvam AI rejects the subscription key."""

    def __init__(self, message: str = "Sarvam AI authentication failed. Verify SARVAM_API_KEY."):
        super().__init__(message, code="SARVAM_AUTH_FAILED")


class SarvamRateLimitError(SarvamTTSError):
    """Raised when Sarvam AI rate limit is exceeded."""

    def __init__(self, message: str = "Sarvam AI rate limit exceeded."):
        super().__init__(message, code="SARVAM_RATE_LIMITED")


class SarvamTimeoutError(SarvamTTSError):
    """Raised when Sarvam AI request times out."""

    def __init__(self, message: str = "Request to Sarvam AI TTS timed out."):
        super().__init__(message, code="SARVAM_TIMEOUT")


class SarvamAPIError(SarvamTTSError):
    """Raised when Sarvam AI returns an unexpected error."""

    def __init__(self, message: str = "Sarvam AI TTS API returned an error."):
        super().__init__(message, code="SARVAM_API_ERROR")


class SarvamTTSService:
    """Async client for Sarvam AI Bulbul Text-to-Speech API."""

    MAX_TEXT_LENGTH = 2500

    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Optional[httpx.AsyncClient] = None,
        cache: Optional[TTLCache] = None,
    ):
        self.settings = settings or get_settings()
        self.client = client
        self.cache = cache
        self.base_url = self.settings.SARVAM_BASE_URL.rstrip("/")
        self.api_key = self.settings.SARVAM_API_KEY
        self.default_model = self.settings.SARVAM_TTS_MODEL
        self.default_speaker = self.settings.SARVAM_TTS_SPEAKER
        self.default_sample_rate = self.settings.SARVAM_TTS_SAMPLE_RATE
        self.default_codec = self.settings.SARVAM_TTS_CODEC
        self.timeout = self.settings.SARVAM_TIMEOUT_SECONDS

    @property
    def is_configured(self) -> bool:
        """Return True if a non-empty Sarvam API key is configured."""
        return bool(self.api_key and self.api_key.strip())

    async def synthesize_speech(
        self,
        text: str,
        language_code: str = "hi-IN",
        speaker: Optional[str] = None,
        pace: float = 1.0,
        sample_rate: Optional[int] = None,
        output_codec: Optional[str] = None,
    ) -> Tuple[str, Optional[str], str, int, str]:
        """Convert text into base64-encoded speech audio using Sarvam AI TTS.

        Returns:
            Tuple of (audio_base64, request_id, speaker_used, sample_rate_used, codec_used)
        """
        if not self.is_configured:
            raise SarvamConfigurationError(
                "SARVAM_API_KEY is not configured. Please add your Sarvam subscription key to .env."
            )

        cleaned_text = text.strip()[: self.MAX_TEXT_LENGTH]
        if not cleaned_text:
            raise SarvamAPIError("Cannot synthesize empty text.")

        chosen_speaker = (speaker or self.default_speaker).strip()
        chosen_sample_rate = sample_rate or self.default_sample_rate
        chosen_codec = output_codec or self.default_codec

        cache_key: Optional[str] = None
        if self.cache is not None:
            digest = hashlib.sha256(
                f"{cleaned_text}|{language_code}|{self.default_model}|{chosen_speaker}|{pace}|{chosen_sample_rate}|{chosen_codec}".encode("utf-8")
            ).hexdigest()
            cache_key = f"tts:{digest}"
            cached = self.cache.get(cache_key)
            if cached is not None:
                return cached

        endpoint = f"{self.base_url}/text-to-speech"
        headers = {
            "api-subscription-key": self.api_key.strip(),
            "Content-Type": "application/json",
        }
        payload = {
            "text": cleaned_text,
            "language_code": language_code,
            "model": self.default_model,
            "speaker": chosen_speaker,
            "pace": pace,
            "speech_sample_rate": chosen_sample_rate,
            "output_audio_codec": chosen_codec,
        }

        try:
            if self.client is not None:
                response = await self.client.post(endpoint, json=payload, headers=headers, timeout=self.timeout)
            else:
                async with httpx.AsyncClient() as client:
                    response = await client.post(endpoint, json=payload, headers=headers, timeout=self.timeout)

        except httpx.TimeoutException as exc:
            logger.error("Timeout contacting Sarvam TTS: %s", exc)
            raise SarvamTimeoutError("Sarvam AI TTS request timed out.") from exc
        except httpx.RequestError as exc:
            logger.error("Network error contacting Sarvam TTS: %s", exc)
            raise SarvamAPIError(f"Network error contacting Sarvam AI TTS: {str(exc)}") from exc

        result = self._handle_response(response, chosen_speaker, chosen_sample_rate, chosen_codec)
        if cache_key is not None and self.cache is not None:
            self.cache.set(cache_key, result, ttl_seconds=self.settings.TTS_CACHE_TTL_SECONDS)
        return result

    def _handle_response(
        self,
        response: httpx.Response,
        speaker: str,
        sample_rate: int,
        codec: str,
    ) -> Tuple[str, Optional[str], str, int, str]:
        """Validate Sarvam HTTP response and extract base64 audio."""
        status = response.status_code

        if status == 200:
            try:
                body = response.json()
            except Exception as exc:
                raise SarvamAPIError("Invalid JSON returned by Sarvam AI TTS.") from exc

            audios = body.get("audios") or []
            if not audios or not isinstance(audios, list):
                raise SarvamAPIError("Sarvam AI response did not include audio data.")

            return str(audios[0]), body.get("request_id"), speaker, sample_rate, codec

        elif status in (401, 403):
            raise SarvamAuthError("Sarvam AI authentication failed. Check SARVAM_API_KEY in .env.")

        elif status == 429:
            raise SarvamRateLimitError("Sarvam AI rate limit exceeded. Please retry shortly.")

        elif status == 400:
            raise SarvamAPIError(f"Sarvam AI rejected the TTS payload: {response.text}")

        else:
            raise SarvamAPIError(f"Sarvam AI TTS error (HTTP {status}): {response.text}")
