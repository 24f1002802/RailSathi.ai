"""Configuration settings for RailSaathi."""

from functools import lru_cache
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    # RailRadar API Configuration
    RAILRADAR_API_KEY: str = ""
    RAILRADAR_BASE_URL: str = "https://api.railradar.in"
    RAILRADAR_TIMEOUT_SECONDS: float = 10.0

    # Google Gemini LLM Configuration (Phase 2)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    GEMINI_TIMEOUT_SECONDS: float = 15.0

    # Sarvam AI Speech Configuration (Phase 2)
    SARVAM_API_KEY: str = ""
    SARVAM_BASE_URL: str = "https://api.sarvam.ai"
    SARVAM_TTS_MODEL: str = "bulbul:v3"
    SARVAM_TTS_SPEAKER: str = "priya"
    SARVAM_TTS_SAMPLE_RATE: int = 22050
    SARVAM_TTS_CODEC: str = "wav"
    SARVAM_STT_MODEL: str = "saaras:v4"
    SARVAM_TIMEOUT_SECONDS: float = 15.0

    # Data Freshness & Cache/Session Thresholds
    STALE_DATA_THRESHOLD_MINUTES: int = 45
    RAILRADAR_CACHE_TTL_SECONDS: int = 60
    TTS_CACHE_TTL_SECONDS: int = 3600
    CACHE_MAX_ENTRIES: int = 10000
    SESSION_TTL_MINUTES: int = 30
    SESSION_MAX_TURNS: int = 10

    # High-Traffic Scale & Rate Limiting
    HTTP_POOL_MAX_CONNECTIONS: int = 200
    HTTP_POOL_MAX_KEEPALIVE: int = 50
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_PER_MINUTE: int = 120
    REDIS_URL: str = ""

    # Authentication & Paid Subscription (AI Voice Chatbot)
    AUTH_SECRET_KEY: str = "railsaathi-dev-secret-change-in-production"
    AUTH_TOKEN_EXPIRE_HOURS: int = 168
    DATABASE_PATH: str = "railsaathi.db"
    SUBSCRIPTION_ENFORCEMENT_ENABLED: bool = True
    FREE_AI_TRIAL_LIMIT: int = 3
    PRO_MONTHLY_PRICE_INR: int = 149
    PRO_ANNUAL_PRICE_INR: int = 999

    # Exotel Telephony Configuration (Phase 3)
    EXOTEL_SAMPLE_RATE: int = 8000
    EXOTEL_CHUNK_BYTES: int = 3200
    EXOTEL_VAD_RMS_THRESHOLD: float = 450.0
    EXOTEL_VAD_SILENCE_MS: int = 700
    EXOTEL_VAD_MIN_SPEECH_MS: int = 300
    EXOTEL_WELCOME_TEXT: str = (
        "नमस्ते, रेलसाथी में आपका स्वागत है। कृपया अपनी ट्रेन का नंबर या नाम बताएं।"
    )

    # Application Settings
    APP_NAME: str = "RailSaathi"
    APP_VERSION: str = "2.0.0-alpha"
    ENVIRONMENT: str = "development"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    DEBUG: bool = False

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache(maxsize=1)
def _cached_settings(env_mtime: Optional[float]) -> Settings:
    """Return a cached Settings instance keyed by the .env file mtime."""
    return Settings()


def get_settings() -> Settings:
    """Return a cached singleton instance of Settings, reloading if .env changes."""
    env_path = Path(".env")
    try:
        env_mtime: Optional[float] = env_path.stat().st_mtime
    except OSError:
        env_mtime = None
    return _cached_settings(env_mtime)
