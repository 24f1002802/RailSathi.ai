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


def test_search_trains_and_stations_and_between(client: TestClient):
    """Test GET /api/trains/search, /api/stations/search, and /api/trains/between/{from}/{to}."""
    async def fake_get(url, *args, **kwargs):
        if "/v1/lookup/search/trains" in url:
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "data": [
                        {
                            "number": "12919",
                            "name": "Malwa SF Express",
                            "source": "INDB",
                            "sourceName": "Indore Jn",
                            "dest": "SVDK",
                            "destName": "Shri Mata Vaishno Devi Katra",
                            "runDays": ["mon", "tue"],
                        }
                    ],
                },
                request=httpx.Request("GET", url),
            )
        if "/v1/lookup/search/stations" in url:
            q = (kwargs.get("params") or {}).get("q", "").lower()
            code, name = ("GKP", "Gorakhpur Jn") if "gorakh" in q else ("BNRS", "Banaras")
            return httpx.Response(
                200,
                json={"success": True, "data": [{"code": code, "name": name, "popularity": 400}]},
                request=httpx.Request("GET", url),
            )
        if "/v1/trains/between/GKP/BNRS" in url:
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "from": {"code": "GKP", "name": "Gorakhpur Jn"},
                        "to": {"code": "BNRS", "name": "Banaras"},
                        "trains": [
                            {
                                "train": {"number": "15103", "name": "Banaras InterCity Express", "type": "Express", "runDays": ["mon", "tue"]},
                                "from": {"code": "GKP", "departure": "16:15"},
                                "to": {"code": "BNRS", "arrival": "22:00"},
                                "distance": 234.5,
                                "duration": 345,
                                "totalHaltsBetween": 15,
                                "live": {"type": "not-started"},
                            }
                        ],
                    },
                },
                request=httpx.Request("GET", url),
            )
        raise AssertionError(f"Unexpected URL: {url}")

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, side_effect=fake_get):
        r_train = client.get("/api/trains/search?q=Malwa")
        assert r_train.status_code == 200
        assert r_train.json()[0]["train_number"] == "12919"

        r_st = client.get("/api/stations/search?q=Gorakhpur")
        assert r_st.status_code == 200
        assert r_st.json()[0]["station_code"] == "GKP"

        r_btw = client.get("/api/trains/between/Gorakhpur/Banaras")
        assert r_btw.status_code == 200
        btw = r_btw.json()
        assert btw["from_station_code"] == "GKP"
        assert btw["to_station_code"] == "BNRS"
        assert btw["count"] == 1
        assert btw["trains"][0]["train_number"] == "15103"


def test_assistant_train_name_lookup_and_between_intents(client: TestClient):
    """Test AssistantService handles train_name_lookup and trains_between without train numbers."""
    from app.services.cache_service import TTLCache
    from app.services.session_service import SessionStore

    settings = Settings(RAILRADAR_API_KEY="mock_rail", GEMINI_API_KEY="mock_gemini", SARVAM_API_KEY="")
    store = SessionStore()
    cache = TTLCache(default_ttl_seconds=60)

    async def fake_generate_content(*, model, contents, config):
        if getattr(config, "response_schema", None) is not None:
            if "Malwa" in contents:
                intent = ParsedTrainIntent(
                    intent="train_name_lookup",
                    train_name_query="Malwa Express",
                    target_station="MTJ",
                    detected_language="hinglish",
                    tts_language_code="hi-IN",
                )
            else:
                intent = ParsedTrainIntent(
                    intent="trains_between",
                    origin_station="Gorakhpur",
                    target_station="Banaras",
                    detected_language="hinglish",
                    tts_language_code="hi-IN",
                )
            return SimpleNamespace(parsed=intent, text=intent.model_dump_json())
        return SimpleNamespace(parsed=None, text="ट्रेन नंबर 1 2 9 1 9 मालवा एक्सप्रेस समय पर है।")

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

    async def fake_rail_get(url, *args, **kwargs):
        if "/v1/lookup/search/trains" in url:
            return httpx.Response(200, json={"success": True, "data": [{"number": "12919", "name": "Malwa SF Express"}]}, request=httpx.Request("GET", url))
        if "/v1/trains/12919/live" in url:
            return httpx.Response(200, json=MOCK_LIVE_ON_TIME_PAYLOAD, request=httpx.Request("GET", url))
        if "/v1/lookup/search/stations" in url:
            q = (kwargs.get("params") or {}).get("q", "").lower()
            code, name = ("GKP", "Gorakhpur Jn") if "gorakh" in q else ("BNRS", "Banaras")
            return httpx.Response(200, json={"success": True, "data": [{"code": code, "name": name}]}, request=httpx.Request("GET", url))
        if "/v1/trains/between/GKP/BNRS" in url:
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "from": {"code": "GKP", "name": "Gorakhpur Jn"},
                        "to": {"code": "BNRS", "name": "Banaras"},
                        "trains": [
                            {
                                "train": {"number": "15103", "name": "Banaras InterCity Express"},
                                "from": {"departure": "16:15"},
                                "to": {"arrival": "22:00"},
                                "duration": 345,
                            }
                        ],
                    },
                },
                request=httpx.Request("GET", url),
            )
        raise AssertionError(f"Unexpected URL: {url}")

    try:
        with patch("httpx.AsyncClient.get", new_callable=AsyncMock, side_effect=fake_rail_get):
            # 1. Train Name Lookup
            r_name = client.post(
                "/api/assistant/query",
                json={"text": "Malwa Express Mathura kab aayegi?", "include_audio": False},
            )
            assert r_name.status_code == 200
            b1 = r_name.json()
            assert b1["parsed_intent"]["train_number"] == "12919"
            assert b1["train_data"]["train_number"] == "12919"
            assert len(b1["matched_trains"]) == 1

            # 2. Trains Between Stations
            r_btw = client.post(
                "/api/assistant/query",
                json={"text": "Gorakhpur se Banaras kaunsi train hai?", "include_audio": False},
            )
            assert r_btw.status_code == 200
            b2 = r_btw.json()
            assert b2["trains_between_data"]["count"] == 1
            assert b2["trains_between_data"]["trains"][0]["train_number"] == "15103"
    finally:
        app.dependency_overrides.clear()


def test_sarvam_stt_and_voice_to_voice_endpoints(client: TestClient):
    """Test POST /api/voice/stt and POST /api/assistant/voice end-to-end with mocked Sarvam STT/TTS."""
    from app.api.routes import get_stt_service
    from app.services.sarvam_stt_service import SarvamSTTService

    settings = Settings(
        RAILRADAR_API_KEY="mock_rail",
        GEMINI_API_KEY="mock_gemini",
        SARVAM_API_KEY="mock_sarvam",
    )

    # 1. Direct /api/voice/stt
    app.dependency_overrides[get_stt_service] = lambda: SarvamSTTService(settings=settings)
    stt_resp = httpx.Response(
        200,
        json={"request_id": "stt-1", "transcript": "12919 kahan hai?", "language_code": "hi-IN"},
        request=httpx.Request("POST", "https://api.sarvam.ai/speech-to-text"),
    )

    try:
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=stt_resp):
            res_stt = client.post(
                "/api/voice/stt",
                files={"file": ("mic.webm", b"fake-webm-bytes", "audio/webm")},
                data={"language_code": "unknown"},
            )
            assert res_stt.status_code == 200
            assert res_stt.json()["transcript"] == "12919 kahan hai?"
            assert res_stt.json()["language_code"] == "hi-IN"
    finally:
        app.dependency_overrides.clear()

    # 2. Full Voice-to-Voice /api/assistant/voice
    intent = ParsedTrainIntent(
        intent="live_status",
        train_number="12919",
        detected_language="hinglish",
        tts_language_code="hi-IN",
    )
    fake_gemini = _make_fake_gemini_client(
        parsed_intent=intent,
        reply_text="ट्रेन नंबर 1 2 9 1 9 मालवा एक्सप्रेस समय पर चल रही है।",
    )
    assistant = AssistantService(
        settings=settings,
        llm_service=LLMService(settings=settings, client=fake_gemini),
        railway_service=RailwayService(settings=settings),
        tts_service=SarvamTTSService(settings=settings),
        stt_service=SarvamSTTService(settings=settings),
    )
    app.dependency_overrides[get_assistant_service] = lambda: assistant

    rail_resp = httpx.Response(
        200,
        json=MOCK_LIVE_ON_TIME_PAYLOAD,
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12919/live"),
    )

    async def fake_sarvam_post(url, *args, **kwargs):
        if "/speech-to-text" in url:
            return httpx.Response(
                200,
                json={"request_id": "stt-2", "transcript": "12919 kahan hai?", "language_code": "hi-IN"},
                request=httpx.Request("POST", url),
            )
        return httpx.Response(
            200,
            json={"request_id": "tts-2", "audios": ["UklGRvoiceReply=="]},
            request=httpx.Request("POST", url),
        )

    try:
        with (
            patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=rail_resp),
            patch("httpx.AsyncClient.post", new_callable=AsyncMock, side_effect=fake_sarvam_post),
        ):
            res_v = client.post(
                "/api/assistant/voice",
                files={"file": ("mic.webm", b"fake-audio", "audio/webm")},
                data={"include_audio": "true", "speaker": "priya"},
            )
            assert res_v.status_code == 200
            body = res_v.json()
            assert body["user_text"] == "12919 kahan hai?"
            assert body["train_data"]["train_number"] == "12919"
            assert body["tts_status"] == "success"
            assert body["audio_base64"] == "UklGRvoiceReply=="
    finally:
        app.dependency_overrides.clear()


def test_sarvam_stt_strips_codec_parameters_from_content_type(client: TestClient):
    """Browser MediaRecorder sends 'audio/webm;codecs=opus'; verify Sarvam STT receives 'audio/webm'."""
    from app.api.routes import get_stt_service
    from app.services.sarvam_stt_service import SarvamSTTService, _normalize_audio_content_type

    assert _normalize_audio_content_type("audio/webm;codecs=opus") == "audio/webm"
    assert _normalize_audio_content_type("audio/ogg; codecs=opus") == "audio/ogg"
    assert _normalize_audio_content_type("audio/m4a") == "audio/x-m4a"
    assert _normalize_audio_content_type("") == "audio/webm"

    settings = Settings(SARVAM_API_KEY="mock_sarvam")
    app.dependency_overrides[get_stt_service] = lambda: SarvamSTTService(settings=settings)

    captured_files = {}

    async def fake_post(url, *args, **kwargs):
        captured_files["file"] = kwargs.get("files", {}).get("file")
        return httpx.Response(
            200,
            json={"request_id": "stt-codec-1", "transcript": "15103 kahan hai?", "language_code": "hi-IN"},
            request=httpx.Request("POST", url),
        )

    try:
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock, side_effect=fake_post):
            res = client.post(
                "/api/voice/stt",
                files={"file": ("mic_recording.webm", b"fake-opus-webm", "audio/webm;codecs=opus")},
                data={"language_code": "unknown"},
            )
            assert res.status_code == 200
            assert res.json()["transcript"] == "15103 kahan hai?"
            assert captured_files["file"][2] == "audio/webm"
    finally:
        app.dependency_overrides.clear()
