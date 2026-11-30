"""Tests for high-traffic scaling (LRU/singleflight/rate-limit/fast-path), GPS map UI, optional auth, and Pro paywall."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.routes import get_assistant_service, get_auth_svc
from app.config import Settings
from app.main import app
from app.models.assistant import ParsedTrainIntent
from app.services.assistant_service import AssistantService
from app.services.auth_service import AuthService
from app.services.cache_service import TTLCache
from app.services.llm_service import LLMService
from app.services.railway_service import RailwayService
from app.services.rate_limit_service import RateLimiter
from app.services.sarvam_tts_service import SarvamTTSService
from tests.conftest import MOCK_LIVE_ON_TIME_PAYLOAD


def test_ttl_cache_lru_eviction():
    """Verify TTLCache caps memory using LRU eviction when max_entries is exceeded."""
    cache = TTLCache(default_ttl_seconds=60, max_entries=2)
    cache.set("k1", "v1")
    cache.set("k2", "v2")
    # Touch k1 so k2 becomes least-recently used
    assert cache.get("k1") == "v1"
    cache.set("k3", "v3")
    assert cache.get("k2") is None
    assert cache.get("k1") == "v1"
    assert cache.get("k3") == "v3"


async def test_ttl_cache_singleflight_coalescing():
    """Verify concurrent misses on the same key trigger only one upstream loader call."""
    cache = TTLCache(default_ttl_seconds=60, max_entries=100)
    calls = 0

    async def slow_loader():
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.03)
        return {"train": "15103"}

    results = await asyncio.gather(*[cache.coalesce("train:15103", slow_loader) for _ in range(10)])
    assert calls == 1
    assert all(r == {"train": "15103"} for r in results)


def test_rate_limiter_enforces_limit():
    """Verify RateLimiter blocks requests past limit_per_minute and returns retry_after."""
    limiter = RateLimiter(limit_per_minute=3, window_seconds=60)
    assert limiter.check("1.2.3.4")[0] is True
    assert limiter.check("1.2.3.4")[0] is True
    assert limiter.check("1.2.3.4")[0] is True
    allowed, retry_after = limiter.check("1.2.3.4")
    assert allowed is False
    assert retry_after >= 1


def test_public_endpoints_include_cache_control_headers(client: TestClient):
    """Verify public search & live endpoints emit CDN Cache-Control headers."""
    mock_resp = httpx.Response(
        200,
        json=MOCK_LIVE_ON_TIME_PAYLOAD,
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12919/live"),
    )
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=mock_resp):
        r_live = client.get("/api/trains/12919/live")
        assert r_live.status_code == 200
        assert "s-maxage=30" in r_live.headers.get("cache-control", "")

    station_resp = httpx.Response(
        200,
        json={"success": True, "data": [{"code": "GKP", "name": "Gorakhpur Jn"}]},
        request=httpx.Request("GET", "https://api.railradar.in/v1/lookup/search/stations"),
    )
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=station_resp):
        r_st = client.get("/api/stations/search?q=Gorakhpur")
        assert r_st.status_code == 200
        assert "s-maxage=3600" in r_st.headers.get("cache-control", "")


async def test_tts_cache_reuses_identical_audio():
    """Verify SarvamTTSService caches identical speech synthesis requests."""
    settings = Settings(SARVAM_API_KEY="mock_sarvam", TTS_CACHE_TTL_SECONDS=3600)
    tts_cache = TTLCache(default_ttl_seconds=3600, max_entries=100)
    tts = SarvamTTSService(settings=settings, cache=tts_cache)

    sarvam_resp = httpx.Response(
        200,
        json={"request_id": "req-1", "audios": ["UklGRcached=="]},
        request=httpx.Request("POST", "https://api.sarvam.ai/text-to-speech"),
    )
    with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=sarvam_resp) as mock_post:
        r1 = await tts.synthesize_speech("Train 12919 is on time.", language_code="en-IN")
        r2 = await tts.synthesize_speech("Train 12919 is on time.", language_code="en-IN")
        assert r1[0] == "UklGRcached=="
        assert r2[0] == "UklGRcached=="
        assert mock_post.call_count == 1


def test_assistant_numeric_fast_path_skips_gemini(client: TestClient):
    """Verify bare '12919 MTJ' query bypasses Gemini LLM calls completely."""
    settings = Settings(RAILRADAR_API_KEY="mock_rail", GEMINI_API_KEY="", SARVAM_API_KEY="")
    fake_llm = LLMService(settings=settings, client=SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=AsyncMock(side_effect=AssertionError("Gemini should not be called"))))))
    assistant = AssistantService(
        settings=settings,
        llm_service=fake_llm,
        railway_service=RailwayService(settings=settings),
        tts_service=SarvamTTSService(settings=settings),
    )
    app.dependency_overrides[get_assistant_service] = lambda: assistant

    rail_resp = httpx.Response(
        200,
        json=MOCK_LIVE_ON_TIME_PAYLOAD,
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12919/live"),
    )
    try:
        with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=rail_resp):
            res = client.post("/api/assistant/query", json={"text": "12919 MTJ", "include_audio": False})
            assert res.status_code == 200
            body = res.json()
            assert body["parsed_intent"]["train_number"] == "12919"
            assert body["parsed_intent"]["target_station"] == "MTJ"
            assert body["train_data"]["train_number"] == "12919"
    finally:
        app.dependency_overrides.clear()


def test_optional_auth_and_pro_subscription_paywall(client: TestClient, tmp_path):
    """Verify open search access, 3-query free AI trial limit -> 402, then unlimited after Pro checkout."""
    db_file = str(tmp_path / "test_auth.db")
    settings = Settings(
        RAILRADAR_API_KEY="mock_rail",
        GEMINI_API_KEY="mock_gemini",
        SARVAM_API_KEY="",
        DATABASE_PATH=db_file,
        SUBSCRIPTION_ENFORCEMENT_ENABLED=True,
        FREE_AI_TRIAL_LIMIT=3,
    )
    auth_svc = AuthService(settings=settings)

    intent = ParsedTrainIntent(
        intent="live_status",
        train_number="12919",
        detected_language="en",
        tts_language_code="en-IN",
    )

    async def fake_gen(*, model, contents, config):
        if getattr(config, "response_schema", None) is not None:
            return SimpleNamespace(parsed=intent, text=intent.model_dump_json())
        return SimpleNamespace(parsed=None, text="Train 12919 is running on time.")

    fake_gemini = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=AsyncMock(side_effect=fake_gen))))
    assistant = AssistantService(
        settings=settings,
        llm_service=LLMService(settings=settings, client=fake_gemini),
        railway_service=RailwayService(settings=settings),
        tts_service=SarvamTTSService(settings=settings),
    )

    app.dependency_overrides[get_auth_svc] = lambda: auth_svc
    app.dependency_overrides[get_assistant_service] = lambda: assistant

    rail_resp = httpx.Response(
        200,
        json=MOCK_LIVE_ON_TIME_PAYLOAD,
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/12919/live"),
    )

    try:
        # 1. Guest can check plans & simulate without logging in
        assert client.get("/api/trains/simulate/on-time").status_code == 200
        plans = client.get("/api/subscriptions/plans").json()
        assert len(plans) == 3

        with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=rail_resp):
            # 2. Guest gets 3 free AI Voice Chatbot trial calls
            for _ in range(3):
                r = client.post("/api/assistant/query", json={"text": "12919 status?", "include_audio": False})
                assert r.status_code == 200

            # 3. 4th call hits 402 Payment Required paywall
            r_blocked = client.post("/api/assistant/query", json={"text": "12919 status?", "include_audio": False})
            assert r_blocked.status_code == 402
            assert r_blocked.json()["code"] == "SUBSCRIPTION_REQUIRED"

            # 4. Register + Login + Activate Pro Monthly subscription
            reg = client.post(
                "/api/auth/register",
                json={"name": "Aarav", "email": "aarav@example.com", "password": "password123"},
            )
            assert reg.status_code == 200
            token = reg.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            me = client.get("/api/auth/me", headers=headers)
            assert me.status_code == 200
            assert me.json()["plan"] == "free"

            up = client.post(
                "/api/subscriptions/checkout",
                headers=headers,
                json={"plan_id": "pro_monthly", "payment_method": "upi_instant"},
            )
            assert up.status_code == 200
            assert up.json()["plan"] == "pro"

            ent = client.get("/api/subscriptions/entitlement", headers=headers).json()
            assert ent["plan"] == "pro"
            assert ent["ai_voice_allowed"] is True

            # 5. Pro subscriber now makes unlimited AI queries cleanly
            for _ in range(5):
                r_pro = client.post(
                    "/api/assistant/query",
                    headers=headers,
                    json={"text": "12919 status?", "include_audio": False},
                )
                assert r_pro.status_code == 200

            # 6. Cancel subscription downgrades back to free
            cancel = client.post("/api/subscriptions/cancel", headers=headers)
            assert cancel.status_code == 200
            assert cancel.json()["plan"] == "free"
    finally:
        app.dependency_overrides.clear()


def test_ui_includes_gps_map_themes_login_and_bottom_strip(client: TestClient):
    """Verify /ui serves modular assets, header-only auth/theme, 4 bottom utility icons, share/complaint, and support bot."""
    res = client.get("/ui")
    assert res.status_code == 200
    html = res.text
    assert "td-gps-map" in html
    assert "vc-gps-map" in html
    assert "setThemeMode('light')" in html
    assert "setThemeMode('dark')" in html
    assert "setThemeMode('system')" in html
    # Login, Pro upgrade, and View Mode live above in header only
    assert "top-auth-btn" in html
    assert "top-upgrade-btn" in html
    assert "bottom-login-btn" not in html
    assert "subscription-modal" in html
    assert "dash-between-date" in html
    assert "dash-spot-date" in html
    assert "results-date-input" in html
    # Bottom utility dock: Hotel, Hospital, Food Order, Settings + Share/Complain & Problem Bot
    assert "dock-hotel-btn" in html
    assert "dock-hospital-btn" in html
    assert "dock-food-btn" in html
    assert "dock-settings-btn" in html
    assert "dock-share-btn" in html
    assert "dock-support-bot-btn" in html
    assert "share-complaint-modal" in html
    assert "support-bot-modal" in html

    # Verify modular CSS and JS files are served cleanly via /static/
    for asset_path in (
        "/static/css/styles.css",
        "/static/js/state.js",
        "/static/js/theme.js",
        "/static/js/auth.js",
        "/static/js/autocomplete.js",
        "/static/js/map.js",
        "/static/js/booking.js",
        "/static/js/train-view.js",
        "/static/js/voice-chat.js",
        "/static/js/utilities.js",
        "/static/js/app.js",
    ):
        asset_res = client.get(asset_path)
        assert asset_res.status_code == 200, f"Failed to load {asset_path}"

    # Verify simplified top header (no static nav icons, shows synced active view indicator, no Help/ViewMode/3-3 badge)
    header_html = html.split("</header>", 1)[0]
    assert "top-plan-badge" not in header_html
    assert "3/3 AI Free" not in header_html
    assert "💬 Help" not in header_html
    assert "data-theme-btn" not in header_html
    assert "nav-home" not in header_html
    assert "nav-book-btn" not in header_html
    assert "top-active-view" in header_html
    assert "top-active-icon" in header_html
    assert "top-active-label" in header_html

    # Verify accessible bottom SVG dock items
    footer_html = html.split("<footer", 1)[1]
    for dock_id in (
        "dock-search-btn",
        "dock-book-btn",
        "dock-voice-btn",
        "dock-hotel-btn",
        "dock-hospital-btn",
        "dock-food-btn",
        "dock-share-btn",
        "dock-support-bot-btn",
        "dock-settings-btn",
    ):
        assert f'id="{dock_id}"' in footer_html

    # Verify icon panels are normal views inside <main> so upper header & bottom dock remain visible
    main_html = html.split("<main", 1)[1].split("</main>", 1)[0]
    assert "fixed inset-0" not in html
    for view_id in (
        "booking-modal",
        "utility-modal",
        "share-complaint-modal",
        "support-bot-modal",
        "auth-modal",
        "subscription-modal",
    ):
        assert f'id="{view_id}"' in main_html

    # Verify upgraded utility header, chatbot composer/categories, and cross-platform compatible share
    assert "util-header-icon" in html
    assert "util-header-title" in html
    assert "support-bot-categories" in html
    assert "support-bot-input" in html
    assert "support-bot-clear-btn" in html
    assert "sc-preview-card" in html
    assert "sc-native-share-btn" in html
    assert "shareToSocial('telegram')" in html
    assert "shareToSocial('sms')" in html
    assert "sendRailwayComplaintEmail('gmail')" in html

    # Verify new booking modal, language selectors (all 11 Indian languages), and food confirmation steps
    assert "bk-confirm-step" in html
    assert "food-confirm-step" in html
    assert "settings-language" in html
    assert "support-bot-lang" in html
    assert "vc-action-card" in html
    assert "badge-railradar" not in html
    for bcp47 in ("bn-IN", "ta-IN", "te-IN", "mr-IN", "gu-IN", "kn-IN", "ml-IN", "pa-IN", "od-IN"):
        assert bcp47 in html


def test_supported_indian_languages_api_and_voice_actions(client: TestClient):
    """Verify /api/languages and regional Indian language support across voice booking & TTS."""
    langs_res = client.get("/api/languages")
    assert langs_res.status_code == 200
    langs_body = langs_res.json()
    bcp_codes = {item["bcp47"] for item in langs_body["languages"]}
    assert {
        "en-IN", "hi-IN", "bn-IN", "ta-IN", "te-IN", "mr-IN",
        "gu-IN", "kn-IN", "ml-IN", "pa-IN", "od-IN",
    }.issubset(bcp_codes)

    settings = Settings(RAILRADAR_API_KEY="", GEMINI_API_KEY="", SARVAM_API_KEY="mock_sarvam")
    assistant = AssistantService(
        settings=settings,
        llm_service=LLMService(settings=settings),
        railway_service=RailwayService(settings=settings),
        tts_service=SarvamTTSService(settings=settings),
    )
    app.dependency_overrides[get_assistant_service] = lambda: assistant

    sarvam_resp = httpx.Response(
        200,
        json={"request_id": "req-ta", "audios": ["UklGRta=="]},
        request=httpx.Request("POST", "https://api.sarvam.ai/text-to-speech"),
    )
    try:
        with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=sarvam_resp):
            r_ta = client.post(
                "/api/assistant/query",
                json={
                    "text": "Book ticket for 15103 from Gorakhpur to Banaras in 3A",
                    "language_override": "ta-IN",
                    "include_audio": True,
                },
            )
            assert r_ta.status_code == 200
            body_ta = r_ta.json()
            assert body_ta["language_code"] == "ta-IN"
            assert body_ta["tts_status"] == "success"
            assert body_ta["action_type"] == "book_ticket"
            assert "15103" in body_ta["reply_text"]
    finally:
        app.dependency_overrides.clear()


def test_voice_booking_and_food_order_actions(client: TestClient):
    """Verify voice AI commands can trigger ticket booking and food ordering with structured action payloads."""
    settings = Settings(RAILRADAR_API_KEY="", GEMINI_API_KEY="", SARVAM_API_KEY="")
    assistant = AssistantService(
        settings=settings,
        llm_service=LLMService(settings=settings),
        railway_service=RailwayService(settings=settings),
        tts_service=SarvamTTSService(settings=settings),
    )
    app.dependency_overrides[get_assistant_service] = lambda: assistant

    try:
        # 1. Voice ticket booking command
        r_book = client.post(
            "/api/assistant/query",
            json={
                "text": "Book ticket for 15103 from Gorakhpur to Banaras in 3A for Aarav",
                "include_audio": False,
            },
        )
        assert r_book.status_code == 200
        b1 = r_book.json()
        assert b1["parsed_intent"]["intent"] == "book_ticket"
        assert b1["action_type"] == "book_ticket"
        assert b1["action_data"]["train_number"] == "15103"
        assert b1["action_data"]["from_station"].lower() == "gorakhpur"
        assert b1["action_data"]["to_station"].lower() == "banaras"
        assert b1["action_data"]["travel_class"] == "3A"

        # 2. Voice food ordering command
        r_food = client.post(
            "/api/assistant/query",
            json={
                "text": "Order 2 Veg Thali at Banaras on 15103 coach B2",
                "include_audio": False,
            },
        )
        assert r_food.status_code == 200
        b2 = r_food.json()
        assert b2["parsed_intent"]["intent"] == "order_food"
        assert b2["action_type"] == "order_food"
        assert b2["action_data"]["quantity"] == 2
        assert "thali" in b2["action_data"]["item_name"].lower()
        assert b2["action_data"]["train_number"] == "15103"
        assert b2["action_data"]["total_price"] == 280
    finally:
        app.dependency_overrides.clear()


def test_search_and_between_date_filtering(client: TestClient):
    """Verify ?date=YYYY-MM-DD filters /api/trains/search and /api/trains/between by weekday."""
    # 2026-12-01 is Tuesday
    train_search_resp = httpx.Response(
        200,
        json={
            "success": True,
            "data": [
                {"number": "15103", "name": "Intercity Exp", "runDays": ["Mon", "Tue", "Fri"]},
                {"number": "12919", "name": "Malwa Exp", "runDays": ["Mon", "Wed"]},
            ],
        },
        request=httpx.Request("GET", "https://api.railradar.in/v1/lookup/search/trains"),
    )
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=train_search_resp):
        r = client.get("/api/trains/search?q=Exp&date=2026-12-01")
        assert r.status_code == 200
        nums = [item["train_number"] for item in r.json()]
        assert nums == ["15103"]

    between_resp = httpx.Response(
        200,
        json={
            "success": True,
            "data": {
                "from": {"code": "GKP", "name": "Gorakhpur Jn"},
                "to": {"code": "BNRS", "name": "Banaras"},
                "trains": [
                    {
                        "train": {"number": "15103", "name": "Intercity Exp", "runDays": ["Tue", "Thu"]},
                        "from": {"departure": "16:15"},
                        "to": {"arrival": "22:00"},
                        "duration": 345,
                    },
                    {
                        "train": {"number": "15004", "name": "Chauri Chaura Exp", "runDays": ["Mon", "Wed"]},
                        "from": {"departure": "23:20"},
                        "to": {"arrival": "04:15"},
                        "duration": 295,
                    },
                ],
            },
        },
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/between/GKP/BNRS"),
    )
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=between_resp):
        r_btw = client.get("/api/trains/between/GKP/BNRS?date=2026-12-01")
        assert r_btw.status_code == 200
        body = r_btw.json()
        assert body["travel_date"] == "2026-12-01"
        assert body["count"] == 1
        assert body["trains"][0]["train_number"] == "15103"

        r_bad = client.get("/api/trains/between/GKP/BNRS?date=not-a-date")
        assert r_bad.status_code == 400

