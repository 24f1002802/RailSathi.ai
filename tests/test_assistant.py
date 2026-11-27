"""Tests for Phase 2 Gemini LLM understanding, Sarvam AI TTS, and Assistant orchestrator."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import httpx
from fastapi.testclient import TestClient

from app.api.routes import get_assistant_service, get_tts_service
from app.config import Settings
from app.main import app
from app.models.assistant import ParsedTrainIntent
from app.services.assistant_service import AssistantService
from app.services.llm_service import LLMService
from app.services.railway_service import RailwayService
from app.services.sarvam_tts_service import SarvamTTSService
from tests.conftest import MOCK_LIVE_ON_TIME_PAYLOAD


def _make_fake_gemini_client(parsed_intent: ParsedTrainIntent, reply_text: str):
    """Build an async mock Gemini client returning structured intent first, then spoken text."""
    async def fake_generate_content(*, model, contents, config):
        if getattr(config, "response_schema", None) is not None:
            return SimpleNamespace(parsed=parsed_intent, text=parsed_intent.model_dump_json())
        return SimpleNamespace(parsed=None, text=reply_text)

    aio_models = SimpleNamespace(generate_content=AsyncMock(side_effect=fake_generate_content))
    return SimpleNamespace(aio=SimpleNamespace(models=aio_models))


def test_health_includes_phase2_flags(client: TestClient):
    """Verify /health exposes gemini_configured and sarvam_configured booleans."""
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert "railradar_configured" in body
    assert "gemini_configured" in body
    assert "sarvam_configured" in body


def test_assistant_query_hinglish_end_to_end(client: TestClient):
    """Test full pipeline: Hinglish text -> Gemini NLU -> RailRadar -> Gemini reply -> Sarvam TTS."""
    settings = Settings(
        RAILRADAR_API_KEY="mock_rail",
        GEMINI_API_KEY="mock_gemini",
        SARVAM_API_KEY="mock_sarvam",
    )
    intent = ParsedTrainIntent(
        intent="station_eta",
        train_number="12919",
        target_station="MTJ",
        detected_language="hinglish",
        tts_language_code="hi-IN",
    )
    fake_gemini = _make_fake_gemini_client(
        parsed_intent=intent,
        reply_text="ट्रेन 12919 मालवा एक्सप्रेस समय पर चल रही है और मथुरा जंक्शन 11:05 पर पहुंचेगी।",
    )
    llm_service = LLMService(settings=settings, client=fake_gemini)
    railway_service = RailwayService(settings=settings)
    tts_service = SarvamTTSService(settings=settings)
    assistant = AssistantService(
        settings=settings,
        llm_service=llm_service,
        railway_service=railway_service,
        tts_service=tts_service,
    )

    app.dependency_overrides[get_assistant_service] = lambda: assistant

    rail_resp = httpx.Response(
        200,
        json=MOCK_LIVE_ON_TIME_PAYLOAD,
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12919/live"),
    )
    sarvam_resp = httpx.Response(
        200,
        json={"request_id": "sarvam-req-1", "audios": ["UklGRmockAudioBase64=="]},
        request=httpx.Request("POST", "https://api.sarvam.ai/text-to-speech"),
    )

    try:
        with (
            patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=rail_resp),
            patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=sarvam_resp),
        ):
            res = client.post(
                "/api/assistant/query",
                json={"text": "12919 Mathura kab pahunchegi?", "include_audio": True},
            )
            assert res.status_code == 200
            body = res.json()

            assert body["parsed_intent"]["train_number"] == "12919"
            assert body["parsed_intent"]["target_station"] == "MTJ"
            assert body["language_code"] == "hi-IN"
            assert "12919" in body["reply_text"]
            assert body["train_data"]["train_number"] == "12919"
            assert body["tts_status"] == "success"
            assert body["audio_base64"] == "UklGRmockAudioBase64=="
            assert body["audio_format"] == "wav"
    finally:
        app.dependency_overrides.clear()


def test_assistant_query_clarification_missing_train(client: TestClient):
    """Test missing train number triggers polite clarification without calling RailRadar."""
    settings = Settings(GEMINI_API_KEY="mock_gemini", SARVAM_API_KEY="")
    intent = ParsedTrainIntent(
        intent="clarification_needed",
        train_number=None,
        target_station=None,
        detected_language="hinglish",
        tts_language_code="hi-IN",
        clarification_question="कृपया अपनी ट्रेन का 5 अंकों का नंबर बताएं।",
    )
    fake_gemini = _make_fake_gemini_client(parsed_intent=intent, reply_text="")
    assistant = AssistantService(
        settings=settings,
        llm_service=LLMService(settings=settings, client=fake_gemini),
        railway_service=RailwayService(settings=settings),
        tts_service=SarvamTTSService(settings=settings),
    )
    app.dependency_overrides[get_assistant_service] = lambda: assistant

    try:
        res = client.post("/api/assistant/query", json={"text": "Meri train kahan hai?"})
        assert res.status_code == 200
        body = res.json()

        assert body["parsed_intent"]["intent"] == "clarification_needed"
        assert body["train_data"] is None
        assert "5 अंकों" in body["reply_text"]
        assert body["tts_status"] == "skipped_no_api_key"
        assert body["audio_base64"] is None
    finally:
        app.dependency_overrides.clear()


def test_assistant_missing_gemini_key_returns_503(client: TestClient):
    """Test calling /api/assistant/query without GEMINI_API_KEY returns 503."""
    settings = Settings(GEMINI_API_KEY="", SARVAM_API_KEY="")
    assistant = AssistantService(settings=settings)
    app.dependency_overrides[get_assistant_service] = lambda: assistant

    try:
        res = client.post("/api/assistant/query", json={"text": "Where is 12919?"})
        assert res.status_code == 503
        assert res.json()["code"] == "LLM_NOT_CONFIGURED"
    finally:
        app.dependency_overrides.clear()


def test_direct_sarvam_tts_success(client: TestClient):
    """Test POST /api/voice/tts returns base64 audio from Sarvam AI."""
    settings = Settings(SARVAM_API_KEY="mock_sarvam", SARVAM_TTS_MODEL="bulbul:v3", SARVAM_TTS_SPEAKER="priya")
    app.dependency_overrides[get_tts_service] = lambda: SarvamTTSService(settings=settings)

    sarvam_resp = httpx.Response(
        200,
        json={"request_id": "req-tts-99", "audios": ["QUJDREVGRw=="]},
        request=httpx.Request("POST", "https://api.sarvam.ai/text-to-speech"),
    )

    try:
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=sarvam_resp):
            res = client.post(
                "/api/voice/tts",
                json={"text": "नमस्ते, ट्रेन समय पर है।", "language_code": "hi-IN"},
            )
            assert res.status_code == 200
            body = res.json()
            assert body["request_id"] == "req-tts-99"
            assert body["audio_base64"] == "QUJDREVGRw=="
            assert body["language_code"] == "hi-IN"
            assert body["speaker"] == "priya"
    finally:
        app.dependency_overrides.clear()


def test_direct_sarvam_tts_errors(client: TestClient):
    """Test Sarvam TTS error mappings: missing key, 401 auth failure, 429 rate limit, timeout."""
    # 1. Missing key -> 503
    app.dependency_overrides[get_tts_service] = lambda: SarvamTTSService(settings=Settings(SARVAM_API_KEY=""))
    res_missing = client.post("/api/voice/tts", json={"text": "Hello"})
    assert res_missing.status_code == 503
    assert res_missing.json()["code"] == "SARVAM_NOT_CONFIGURED"

    # Configure mock key for remaining checks
    app.dependency_overrides[get_tts_service] = lambda: SarvamTTSService(settings=Settings(SARVAM_API_KEY="mock_key"))

    try:
        # 2. 401 -> 502 SARVAM_AUTH_FAILED
        auth_resp = httpx.Response(401, json={"error": "Invalid key"}, request=httpx.Request("POST", "https://api.sarvam.ai/text-to-speech"))
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=auth_resp):
            res_auth = client.post("/api/voice/tts", json={"text": "Hello"})
            assert res_auth.status_code == 502
            assert res_auth.json()["code"] == "SARVAM_AUTH_FAILED"

        # 3. 429 -> 429 SARVAM_RATE_LIMITED
        rl_resp = httpx.Response(429, json={"error": "Rate limit"}, request=httpx.Request("POST", "https://api.sarvam.ai/text-to-speech"))
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=rl_resp):
            res_rl = client.post("/api/voice/tts", json={"text": "Hello"})
            assert res_rl.status_code == 429
            assert res_rl.json()["code"] == "SARVAM_RATE_LIMITED"

        # 4. Timeout -> 504 SARVAM_TIMEOUT
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock, side_effect=httpx.TimeoutException("Timed out")):
            res_to = client.post("/api/voice/tts", json={"text": "Hello"})
            assert res_to.status_code == 504
            assert res_to.json()["code"] == "SARVAM_TIMEOUT"
    finally:
        app.dependency_overrides.clear()


def test_llm_automatic_model_fallback(client: TestClient):
    """Test LLMService automatically falls back to backup Gemini model on 503/404."""
    import asyncio

    settings = Settings(GEMINI_API_KEY="mock_gemini", GEMINI_MODEL="gemini-3.8-flash")
    intent = ParsedTrainIntent(
        intent="live_status",
        train_number="15103",
        target_station=None,
        detected_language="hinglish",
        tts_language_code="hi-IN",
    )

    called_models = []

    async def fake_generate_content(*, model, contents, config):
        called_models.append(model)
        if model == "gemini-3.8-flash":
            raise Exception("503 UNAVAILABLE: high demand")
        return SimpleNamespace(parsed=intent, text=intent.model_dump_json())

    fake_client = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=AsyncMock(side_effect=fake_generate_content)))
    )
    llm = LLMService(settings=settings, client=fake_client)
    result = asyncio.run(llm.parse_user_query("15103 kahan hai?"))

    assert result.train_number == "15103"
    assert called_models[0] == "gemini-3.8-flash"
    assert called_models[1] == "gemini-3.5-flash-lite"


def test_ttl_cache_prevents_duplicate_railradar_calls(client: TestClient):
    """Verify RailRadar TTL cache avoids duplicate HTTP calls on repeated or follow-up queries."""
    mock_response = httpx.Response(
        200,
        json=MOCK_LIVE_ON_TIME_PAYLOAD,
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12919/live"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=mock_response) as mock_get:
        res1 = client.get("/api/trains/12919/live")
        assert res1.status_code == 200
        assert res1.json()["raw_data_summary"]["cache_hit"] is False

        # Second call with a target station should reuse cached payload
        res2 = client.get("/api/trains/12919/live?station=MTJ")
        assert res2.status_code == 200
        assert res2.json()["raw_data_summary"]["cache_hit"] is True
        assert res2.json()["target_station"]["station_code"] == "MTJ"
        assert mock_get.call_count == 1


def test_multi_turn_session_memory_and_reset(client: TestClient):
    """Verify multi-turn follow-up passes SessionContext and DELETE /session/{id} resets it."""
    from app.services.cache_service import TTLCache
    from app.services.session_service import get_session_store

    settings = Settings(RAILRADAR_API_KEY="mock_rail", GEMINI_API_KEY="mock_gemini", SARVAM_API_KEY="")
    store = get_session_store()
    cache = TTLCache(default_ttl_seconds=60)

    seen_nlu_inputs = []

    async def fake_generate_content(*, model, contents, config):
        if getattr(config, "response_schema", None) is not None:
            seen_nlu_inputs.append(contents)
            if "12919" in contents and "SESSION_CONTEXT" not in contents:
                intent = ParsedTrainIntent(
                    intent="live_status",
                    train_number="12919",
                    target_station=None,
                    detected_language="hinglish",
                    tts_language_code="hi-IN",
                )
            else:
                # Follow-up omits train_number; simulate Gemini reading active_train_number from SESSION_CONTEXT
                intent = ParsedTrainIntent(
                    intent="station_eta",
                    train_number="12919",
                    target_station="MTJ",
                    detected_language="hinglish",
                    tts_language_code="hi-IN",
                )
            return SimpleNamespace(parsed=intent, text=intent.model_dump_json())
        return SimpleNamespace(parsed=None, text="ट्रेन 12919 मथुरा जंक्शन 11:05 पर पहुंचेगी।")

    fake_gemini = SimpleNamespace(
        aio=SimpleNamespace(models=SimpleNamespace(generate_content=AsyncMock(side_effect=fake_generate_content)))
    )
    assistant = AssistantService(
        settings=settings,
        llm_service=LLMService(settings=settings, client=fake_gemini),
        railway_service=RailwayService(settings=settings, cache=cache),
        tts_service=SarvamTTSService(settings=settings),
        session_store=store,
    )
    app.dependency_overrides[get_assistant_service] = lambda: assistant

    rail_resp = httpx.Response(
        200,
        json=MOCK_LIVE_ON_TIME_PAYLOAD,
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12919/live"),
    )

    try:
        with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=rail_resp) as mock_get:
            # Turn 1
            r1 = client.post(
                "/api/assistant/query",
                json={"text": "12919 kahan hai?", "include_audio": False, "session_id": "call-sid-42"},
            )
            assert r1.status_code == 200
            assert r1.json()["session_id"] == "call-sid-42"

            # Turn 2 (follow-up without train number)
            r2 = client.post(
                "/api/assistant/query",
                json={"text": "Mathura kab pahunchegi?", "include_audio": False, "session_id": "call-sid-42"},
            )
            assert r2.status_code == 200
            assert r2.json()["train_data"]["target_station"]["station_code"] == "MTJ"
            assert "SESSION_CONTEXT" in seen_nlu_inputs[1]
            assert '"active_train_number": "12919"' in seen_nlu_inputs[1]
            # Cache prevented second RailRadar HTTP hit!
            assert mock_get.call_count == 1

            # Reset session
            r_del = client.delete("/api/assistant/session/call-sid-42")
            assert r_del.status_code == 200
            assert r_del.json()["cleared"] is True
            assert store.get("call-sid-42") is None
    finally:
        app.dependency_overrides.clear()
