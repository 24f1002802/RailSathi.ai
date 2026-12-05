"""FastAPI application initialization and exception handling for RailSaathi."""

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

import httpx
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.config import get_settings
from app.models.common import ErrorResponse
from app.services.auth_service import AuthServiceError
from app.services.llm_service import LLMConfigurationError, LLMUpstreamError
from app.services.rate_limit_service import get_rate_limiter
from app.services.railway_service import (
    AuthenticationError,
    InvalidTrainNumberError,
    RateLimitExceededError,
    TrainNotFoundError,
    UpstreamAPIError,
    UpstreamTimeoutError,
)
from app.services.sarvam_tts_service import (
    SarvamAPIError,
    SarvamAuthError,
    SarvamConfigurationError,
    SarvamRateLimitError,
    SarvamTimeoutError,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("railsaathi")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan management with shared HTTP connection pool."""
    settings = get_settings()
    logger.info("Starting %s v%s in %s mode", settings.APP_NAME, settings.APP_VERSION, settings.ENVIRONMENT)
    if not settings.RAILRADAR_API_KEY:
        logger.warning(
            "RAILRADAR_API_KEY is not configured! Real upstream calls will fail without a valid key."
        )
    if not settings.GEMINI_API_KEY:
        logger.warning(
            "GEMINI_API_KEY is not configured! Natural language AI assistant endpoints (/api/assistant/query) require it."
        )
    if not settings.SARVAM_API_KEY:
        logger.warning(
            "SARVAM_API_KEY is not configured! Sarvam AI voice output will be skipped until configured."
        )

    app.state.http_client = httpx.AsyncClient(
        limits=httpx.Limits(
            max_connections=settings.HTTP_POOL_MAX_CONNECTIONS,
            max_keepalive_connections=settings.HTTP_POOL_MAX_KEEPALIVE,
        )
    )
    try:
        yield
    finally:
        await app.state.http_client.aclose()
        logger.info("Shutting down %s", settings.APP_NAME)


_DEFAULT_DEV_SECRET = "railsaathi-dev-secret-change-in-production"


def create_app(custom_settings=None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = custom_settings or get_settings()
    is_prod = settings.ENVIRONMENT.strip().lower() == "production"

    if is_prod:
        secret = (settings.AUTH_SECRET_KEY or "").strip()
        if not secret or secret == _DEFAULT_DEV_SECRET or len(secret) < 24:
            raise RuntimeError(
                "Insecure AUTH_SECRET_KEY in production! Set a random >=24-char AUTH_SECRET_KEY in .env before starting in ENVIRONMENT=production."
            )

    app = FastAPI(
        title=f"{settings.APP_NAME} API",
        version=settings.APP_VERSION,
        description=(
            "Voice-first Indian Railway AI Assistant Backend. "
            "Combines Gemini LLM intent understanding, RailRadar live train telemetry, "
            "and Sarvam AI TTS voice generation—ready for Exotel telephony integration."
        ),
        lifespan=lifespan,
        docs_url=None if (is_prod and not settings.DEBUG) else "/docs",
        redoc_url=None if (is_prod and not settings.DEBUG) else "/redoc",
    )

    raw_origins = [o.strip() for o in (settings.CORS_ALLOWED_ORIGINS or "*").split(",") if o.strip()]
    cors_origins = raw_origins or ["*"]
    allow_creds = cors_origins != ["*"]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=allow_creds,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
    )

    @app.middleware("http")
    async def rate_limit_and_security_headers_middleware(request: Request, call_next):
        cfg = get_settings()
        if cfg.RATE_LIMIT_ENABLED and request.url.path.startswith("/api/"):
            forwarded = (
                request.headers.get("x-forwarded-for", "").split(",")[0].strip()
                if cfg.TRUST_PROXY_HEADERS
                else ""
            )
            client_ip = forwarded or (request.client.host if request.client else "unknown")
            limiter = get_rate_limiter(limit_per_minute=cfg.RATE_LIMIT_PER_MINUTE)
            allowed, retry_after = limiter.check(client_ip, limit_override=cfg.RATE_LIMIT_PER_MINUTE)
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": str(retry_after)},
                    content=ErrorResponse(
                        error="Too many requests. Please slow down and try again shortly.",
                        code="CLIENT_RATE_LIMITED",
                        details=f"Rate limit exceeded ({cfg.RATE_LIMIT_PER_MINUTE} requests/min).",
                    ).model_dump(),
                )
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), geolocation=(self), microphone=(self)")
        return response

    # -----------------------------------------------------------------------
    # Railway Service Exception Handlers
    # -----------------------------------------------------------------------

    @app.exception_handler(InvalidTrainNumberError)
    async def invalid_train_handler(request: Request, exc: InvalidTrainNumberError) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content=ErrorResponse(
                error=exc.message,
                code=exc.code,
                details="Please provide a valid 4 or 5-digit Indian Railways train number (e.g. 12919).",
            ).model_dump(),
        )

    @app.exception_handler(TrainNotFoundError)
    async def train_not_found_handler(request: Request, exc: TrainNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content=ErrorResponse(
                error=exc.message,
                code=exc.code,
                details="Please verify the train number. The train may not be scheduled to run today or has completed its journey.",
            ).model_dump(),
        )

    @app.exception_handler(RateLimitExceededError)
    async def rate_limit_handler(request: Request, exc: RateLimitExceededError) -> JSONResponse:
        headers = {}
        if exc.retry_after is not None:
            headers["Retry-After"] = str(exc.retry_after)
        return JSONResponse(
            status_code=429,
            headers=headers,
            content=ErrorResponse(
                error=exc.message,
                code=exc.code,
                details="Upstream RailRadar rate limit reached. Please retry after a brief delay.",
            ).model_dump(),
        )

    @app.exception_handler(AuthenticationError)
    async def auth_error_handler(request: Request, exc: AuthenticationError) -> JSONResponse:
        return JSONResponse(
            status_code=502,
            content=ErrorResponse(
                error=exc.message,
                code=exc.code,
                details="Upstream RailRadar API authentication failed. Verify RAILRADAR_API_KEY in .env.",
            ).model_dump(),
        )

    @app.exception_handler(UpstreamTimeoutError)
    async def timeout_handler(request: Request, exc: UpstreamTimeoutError) -> JSONResponse:
        return JSONResponse(
            status_code=504,
            content=ErrorResponse(
                error=exc.message,
                code=exc.code,
                details="The railway upstream data provider took too long to respond. Please try again.",
            ).model_dump(),
        )

    @app.exception_handler(UpstreamAPIError)
    async def upstream_error_handler(request: Request, exc: UpstreamAPIError) -> JSONResponse:
        return JSONResponse(
            status_code=502,
            content=ErrorResponse(
                error=exc.message,
                code=exc.code,
                details="An error occurred while communicating with the upstream railway data service.",
            ).model_dump(),
        )

    # -----------------------------------------------------------------------
    # LLM & Sarvam TTS Exception Handlers
    # -----------------------------------------------------------------------

    @app.exception_handler(LLMConfigurationError)
    async def llm_config_handler(request: Request, exc: LLMConfigurationError) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content=ErrorResponse(
                error=exc.message,
                code=exc.code,
                details="Set GEMINI_API_KEY in your .env file to enable AI natural-language queries.",
            ).model_dump(),
        )

    @app.exception_handler(LLMUpstreamError)
    async def llm_upstream_handler(request: Request, exc: LLMUpstreamError) -> JSONResponse:
        return JSONResponse(
            status_code=502,
            content=ErrorResponse(
                error=exc.message,
                code=exc.code,
                details="Gemini LLM failed to process the request. Please try again.",
            ).model_dump(),
        )

    @app.exception_handler(SarvamConfigurationError)
    async def sarvam_config_handler(request: Request, exc: SarvamConfigurationError) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content=ErrorResponse(
                error=exc.message,
                code=exc.code,
                details="Set SARVAM_API_KEY in your .env file to enable Sarvam AI voice services.",
            ).model_dump(),
        )

    @app.exception_handler(SarvamAuthError)
    async def sarvam_auth_handler(request: Request, exc: SarvamAuthError) -> JSONResponse:
        return JSONResponse(
            status_code=502,
            content=ErrorResponse(
                error=exc.message,
                code=exc.code,
                details="Verify SARVAM_API_KEY in your .env file.",
            ).model_dump(),
        )

    @app.exception_handler(SarvamRateLimitError)
    async def sarvam_rate_limit_handler(request: Request, exc: SarvamRateLimitError) -> JSONResponse:
        return JSONResponse(
            status_code=429,
            content=ErrorResponse(
                error=exc.message,
                code=exc.code,
                details="Sarvam AI rate limit reached. Please retry shortly.",
            ).model_dump(),
        )

    @app.exception_handler(SarvamTimeoutError)
    async def sarvam_timeout_handler(request: Request, exc: SarvamTimeoutError) -> JSONResponse:
        return JSONResponse(
            status_code=504,
            content=ErrorResponse(
                error=exc.message,
                code=exc.code,
                details="Sarvam AI voice request timed out.",
            ).model_dump(),
        )

    @app.exception_handler(SarvamAPIError)
    async def sarvam_api_handler(request: Request, exc: SarvamAPIError) -> JSONResponse:
        return JSONResponse(
            status_code=502,
            content=ErrorResponse(
                error=exc.message,
                code=exc.code,
                details="Sarvam AI voice service returned an error.",
            ).model_dump(),
        )

    @app.exception_handler(AuthServiceError)
    async def auth_service_error_handler(request: Request, exc: AuthServiceError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(
                error=exc.message,
                code=exc.code,
                details=(
                    "Sign in and upgrade to RailSaathi Pro for unlimited AI Voice Chatbot queries."
                    if exc.status_code == 402
                    else "Authentication or account operation failed."
                ),
            ).model_dump(),
        )

    # Include routes and mount modular frontend static assets
    app.include_router(router)
    static_dir = Path(__file__).resolve().parent / "static"
    if static_dir.exists():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    return app


app = create_app()
