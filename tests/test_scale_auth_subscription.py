"""Tests for high-traffic scaling (LRU/singleflight/rate-limit/fast-path), GPS map UI, optional auth, Pro paywall, Google Sign-In, and Smart Rail features."""

import asyncio
import hashlib
import hmac
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.routes import get_assistant_service, get_auth_svc, get_coach_pulse_svc, get_llm_service, get_railway_service
from app.config import Settings
from app.main import app
from app.models.assistant import ParsedTrainIntent
from app.models.train import ScannedTicketInfo
from app.services.assistant_service import AssistantService
from app.services.auth_service import AuthService
from app.services.cache_service import TTLCache
from app.services.coach_pulse_service import CoachPulseService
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
    """Verify open search access, 3-query free AI trial limit -> 402, then unlimited after verified Pro payment."""
    db_file = str(tmp_path / "test_auth.db")
    settings = Settings(
        RAILRADAR_API_KEY="mock_rail",
        GEMINI_API_KEY="mock_gemini",
        SARVAM_API_KEY="",
        DATABASE_PATH=db_file,
        SUBSCRIPTION_ENFORCEMENT_ENABLED=True,
        FREE_AI_TRIAL_LIMIT=3,
        RAZORPAY_KEY_ID="rzp_test_key",
        RAZORPAY_KEY_SECRET="rzp_test_secret",
        REQUIRE_REAL_PAYMENT=True,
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

            # 4. Register + Login + Verify real payment before activating Pro Monthly subscription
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

            unpaid = client.post(
                "/api/subscriptions/checkout",
                headers=headers,
                json={"plan_id": "pro_monthly", "payment_method": "upi"},
            )
            assert unpaid.status_code == 402
            assert unpaid.json()["code"] == "PAYMENT_REQUIRED"

            rzp_order_resp = httpx.Response(
                200,
                json={"id": "order_test_123", "amount": 14900, "currency": "INR"},
                request=httpx.Request("POST", "https://api.razorpay.com/v1/orders"),
            )
            with patch("httpx.AsyncClient.post", new_callable=AsyncMock, return_value=rzp_order_resp):
                ord_res = client.post(
                    "/api/subscriptions/create-order",
                    headers=headers,
                    json={"plan_id": "pro_monthly", "payment_method": "upi"},
                )
                assert ord_res.status_code == 200
                assert ord_res.json()["order_id"] == "order_test_123"
                assert ord_res.json()["amount_paise"] == 14900

            sig = hmac.new(
                b"rzp_test_secret",
                b"order_test_123|pay_test_999",
                hashlib.sha256,
            ).hexdigest()
            rzp_pay_resp = httpx.Response(
                200,
                json={
                    "id": "pay_test_999",
                    "order_id": "order_test_123",
                    "amount": 14900,
                    "status": "captured",
                },
                request=httpx.Request("GET", "https://api.razorpay.com/v1/payments/pay_test_999"),
            )
            with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=rzp_pay_resp):
                up = client.post(
                    "/api/subscriptions/checkout",
                    headers=headers,
                    json={
                        "plan_id": "pro_monthly",
                        "payment_method": "upi",
                        "razorpay_order_id": "order_test_123",
                        "razorpay_payment_id": "pay_test_999",
                        "razorpay_signature": sig,
                    },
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
    """Verify /ui serves modular assets, front-page voice+search, Rail.ai orb, 3-button dock, and Smart Rail features."""
    res = client.get("/ui")
    assert res.status_code == 200
    html = res.text
    assert "td-gps-map" in html
    assert "vc-gps-map" in html
    assert "setThemeMode('light')" in html
    assert "setThemeMode('dark')" in html
    assert "setThemeMode('system')" in html
    assert "top-auth-btn" in html
    assert "subscription-modal" in html

    # Front page has Voice feature, TWO separate search cards, and Hotel & Share/Post quick cards (Food & Hospital removed)
    home_html = html.split('id="page-home"', 1)[1].split("</section>", 1)[0]
    assert "home-search-cards" in home_html
    assert "card-spot-train" in home_html
    assert "card-between-trains" in home_html
    assert "home-recent-trains-section" in home_html
    assert "home-recent-trains-list" in home_html
    assert "home-quick-services" in home_html
    assert home_html.index('id="home-recent-trains-section"') < home_html.index('id="home-quick-services"')
    assert "home-util-hotel-btn" in home_html
    assert "home-util-hospital-btn" not in html
    assert "home-util-food-btn" not in html
    assert "home-util-share-btn" in home_html
    assert "util-panel-hospital" not in html
    assert "util-panel-food" not in html
    assert "hotel-live-loc-bar" in html
    assert "hospital-live-loc-bar" not in html
    assert "food-live-loc-bar" not in html
    assert "sc-live-loc-bar" in html
    assert "refreshUtilityLiveLocation(" in html
    assert "openVoiceAndStartMic()" in home_html
    assert "home-voice-lang-strip" in home_html
    assert "home-voice-sample-hint" in home_html
    assert "loadScenario(" not in home_html
    assert "launchVoiceWithPrompt(" not in home_html

    # Searched trains expose Ticket Booking option, while bottom Ticket tab shows Booked & History only
    assert "bookCurrentSearchedTrain()" in html
    assert "bookCurrentVoiceTrain()" in html
    assert "bk-booking-flow" in html
    assert "bk-tickets-history-panel" in html
    assert "bk-tab-booked" in html
    assert "bk-tab-history" in html
    assert "bk-autofetch-btn" in html
    assert "bk-irctc-btn" in html
    assert "proceedToIrctcBooking()" in html
    assert 'onclick="openMyTicketsView(\'booked\')"' in html

    # Contact Us keeps Settings & Support Bot only
    assert "contact-utilities-menu" not in html
    assert "contact-util-hotel-btn" not in html
    assert "contact-util-hospital-btn" not in html
    assert "contact-util-food-btn" not in html
    assert "contact-util-share-btn" not in html
    assert "contact-util-settings-btn" in html
    assert "share-complaint-modal" in html
    assert "support-bot-modal" in html

    # Verify modular CSS, JS, PWA manifest & service worker are served cleanly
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
        "/static/js/smart-features.js",
        "/static/js/app.js",
        "/static/manifest.webmanifest",
        "/sw.js",
    ):
        asset_res = client.get(asset_path)
        assert asset_res.status_code == 200, f"Failed to load {asset_path}"

    for smart_id in (
        "home-wake-alarm-btn",
        "offline-network-banner",
        "td-offline-banner",
        "td-wake-alarm-btn",
        "td-coach-pulse-card",
        "bk-scan-ticket-btn",
        "wake-alarm-modal",
    ):
        assert smart_id in html, f"Missing smart UI element {smart_id}"

    # Verify simplified top header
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

    # Verify floating corner circular Rail.ai button opens voice-only live transcribe panel
    assert 'id="rail-ai-corner"' in html
    assert 'id="rail-ai-toggle-btn"' in html
    assert "rounded-full" in html.split('id="rail-ai-toggle-btn"', 1)[1].split(">", 1)[0]
    assert 'id="rail-ai-drawer"' in html
    drawer_html = html.split('id="rail-ai-drawer"', 1)[1].split('id="rail-ai-toggle-btn"', 1)[0]
    assert 'id="rail-ai-mic-btn"' in drawer_html
    assert 'id="rail-ai-plan-bar"' in drawer_html
    assert 'id="rail-ai-limit-badge"' in drawer_html
    assert 'id="rail-ai-upgrade-btn"' in drawer_html
    assert 'id="rail-ai-paywall-banner"' in drawer_html
    assert 'id="rail-ai-live-transcript"' in drawer_html
    assert 'id="rail-ai-reply-box"' in drawer_html
    assert "runRailAiPreset(" not in drawer_html
    assert 'id="rail-ai-strip"' not in html

    # Verify bottom <nav> has ONLY Home, Ticket, and Contact Us
    footer_html = html.split("<footer", 1)[1]
    nav_html = footer_html.split("<nav", 1)[1].split("</nav>", 1)[0]
    for dock_id in ("dock-home-btn", "dock-book-btn", "dock-contact-btn"):
        assert f'id="{dock_id}"' in nav_html
    for removed_dock_id in (
        "dock-search-btn",
        "dock-voice-btn",
        "dock-hotel-btn",
        "dock-hospital-btn",
        "dock-food-btn",
        "dock-share-btn",
        "dock-support-bot-btn",
        "dock-settings-btn",
    ):
        assert f'id="{removed_dock_id}"' not in nav_html

    # Verify icon panels are normal views inside <main>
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

    # Verify upgraded utility header, chatbot, share, Google Sign-In, and Pro indicators
    assert "util-header-icon" in html
    assert "util-header-title" in html
    assert "support-bot-categories" in html
    assert "support-bot-input" in html
    assert "support-bot-clear-btn" in html
    assert "sc-preview-card" in html
    assert "sc-native-share-btn" in html
    assert "google-signin-btn" in html
    assert "google-account-picker" in html
    assert "google-accounts-list" in html
    assert "google-custom-password" in html
    assert "google-selected-password" in html
    assert "top-auth-pro-badge" in html
    assert "acct-email-pro-badge" in html
    assert "sub-gateway-status" in html
    assert "startGoogleSignIn()" in html
    assert "shareToSocial('telegram')" in html
    assert "shareToSocial('sms')" in html
    assert "sendRailwayComplaintEmail('gmail')" in html

    # Verify booking modal, ticket scanner placement, Pro wake-up alarm in voice hero, and connection check removal
    home_html = html.split('id="page-home"', 1)[1].split("</section>", 1)[0]
    assert "Speak in Your Language, Track Every Train" in home_html
    assert 'id="home-wake-alarm-btn"' in home_html
    assert "home-smart-tools" not in html
    assert "home-scan-ticket-btn" not in home_html
    assert "home-conn-check-btn" not in html
    assert "connection-modal" not in html
    assert "Will I Catch My Connecting Train?" not in html

    booking_html = html.split('id="booking-modal"', 1)[1].split("</section>", 1)[0]
    assert 'id="bk-scan-ticket-btn"' in booking_html
    assert 'id="ticket-scan-status"' in booking_html
    assert 'id="wake-alarm-modal"' in main_html

    assert "bk-confirm-step" in html
    assert "food-confirm-step" not in html
    assert "food-payment-select" not in html
    assert "food-phone-input" not in html
    assert "food-delivery-time" not in html
    assert "food-orders-history" not in html
    assert "settings-language" in html
    assert "support-bot-lang" in html
    assert "vc-action-card" in html
    assert "Raw Voice Assistant JSON" not in html
    assert "vc-json-viewer" not in html
    assert "badge-railradar" not in html
    auth_js = client.get("/static/js/auth.js").text
    assert "removeSavedGoogleEmail" in auth_js
    assert "Use →" in auth_js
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


def test_voice_booking_actions_without_food_ordering(client: TestClient):
    """Verify voice AI commands trigger ticket booking and no longer emit food ordering actions."""
    settings = Settings(RAILRADAR_API_KEY="", GEMINI_API_KEY="", SARVAM_API_KEY="")
    assistant = AssistantService(
        settings=settings,
        llm_service=LLMService(settings=settings),
        railway_service=RailwayService(settings=settings),
        tts_service=SarvamTTSService(settings=settings),
    )
    app.dependency_overrides[get_assistant_service] = lambda: assistant

    try:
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

        assert AssistantService._try_action_fast_path("Order 2 Veg Thali at Banaras on 15103 coach B2", None) is None
        r_food = client.post(
            "/api/assistant/query",
            json={
                "text": "Order 2 Veg Thali at Banaras on 15103 coach B2",
                "include_audio": False,
            },
        )
        assert r_food.status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_search_and_between_date_filtering(client: TestClient):
    """Verify ?date=YYYY-MM-DD filters /api/trains/search and /api/trains/between by weekday."""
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


def test_google_signin_and_account_chooser(client: TestClient, tmp_path):
    """Verify Google email validation, password requirement in dev mode, chooser Pro badges, real payment gate, and OAuth."""
    db_file = str(tmp_path / "google_auth.db")
    dev_settings = Settings(
        DATABASE_PATH=db_file,
        GOOGLE_CLIENT_ID="",
        ENVIRONMENT="development",
        RAZORPAY_KEY_ID="",
        RAZORPAY_KEY_SECRET="",
        REQUIRE_REAL_PAYMENT=True,
    )
    dev_auth = AuthService(settings=dev_settings)
    app.dependency_overrides[get_auth_svc] = lambda: dev_auth

    try:
        r_nopw = client.post("/api/auth/google", json={"email": "Passenger1@gmail.com", "name": "Aarav Kumar"})
        assert r_nopw.status_code == 400
        assert r_nopw.json()["code"] == "PASSWORD_REQUIRED"

        r_bad_gmail = client.post("/api/auth/google", json={"email": "bad_user@gmail.com", "password": "password123"})
        assert r_bad_gmail.status_code == 400
        assert r_bad_gmail.json()["code"] == "INVALID_GOOGLE_EMAIL"

        bad_mx_resp = httpx.Response(
            200,
            json={"Status": 3, "Answer": []},
            request=httpx.Request("GET", "https://dns.google/resolve?name=gamil.com&type=MX"),
        )
        with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=bad_mx_resp):
            r_typo = client.post("/api/auth/google", json={"email": "user@gamil.com", "password": "password123"})
            assert r_typo.status_code == 400
            assert r_typo.json()["code"] == "INVALID_GOOGLE_EMAIL"

        r1 = client.post(
            "/api/auth/google",
            json={"email": "Passenger1@gmail.com", "password": "secret123", "name": "Aarav Kumar"},
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["user"]["email"] == "passenger1@gmail.com"
        assert d1["user"]["auth_provider"] == "google"
        headers1 = {"Authorization": f"Bearer {d1['access_token']}"}

        r_wrongpw = client.post(
            "/api/auth/google",
            json={"email": "passenger1@gmail.com", "password": "wrongpassword"},
        )
        assert r_wrongpw.status_code == 401

        pay_cfg = client.get("/api/subscriptions/payment-config").json()
        assert pay_cfg["real_payment_required"] is True
        assert pay_cfg["gateway_configured"] is False
        r_no_gw = client.post("/api/subscriptions/checkout", headers=headers1, json={"plan_id": "pro_monthly"})
        assert r_no_gw.status_code == 503
        assert r_no_gw.json()["code"] == "PAYMENT_GATEWAY_NOT_CONFIGURED"

        dev_auth.activate_subscription(
            user_id=d1["user"]["id"],
            plan_id="pro_monthly",
            payment_method="upi",
            gateway_order_id="order_live_1",
            gateway_payment_id="pay_live_1",
        )

        r2 = client.post("/api/auth/google", json={"email": "second@gmail.com", "password": "password2"})
        assert r2.status_code == 200

        cfg = client.get("/api/auth/google/config").json()
        assert cfg["oauth_configured"] is False
        assert cfg["dev_chooser_enabled"] is True
        by_email = {a["email"]: a for a in cfg["accounts"]}
        assert {"passenger1@gmail.com", "second@gmail.com"}.issubset(set(by_email.keys()))
        assert by_email["passenger1@gmail.com"]["plan"] == "pro"
        assert by_email["second@gmail.com"]["plan"] == "free"

        r1_again = client.post(
            "/api/auth/google",
            json={"email": "passenger1@gmail.com", "password": "secret123"},
        )
        assert r1_again.status_code == 200
        assert r1_again.json()["user"]["plan"] == "pro"

        oauth_settings = Settings(DATABASE_PATH=db_file, GOOGLE_CLIENT_ID="test-client-id.apps.googleusercontent.com", ENVIRONMENT="production")
        oauth_auth = AuthService(settings=oauth_settings)
        app.dependency_overrides[get_auth_svc] = lambda: oauth_auth

        cfg_prod = client.get("/api/auth/google/config").json()
        assert cfg_prod["oauth_configured"] is True
        assert cfg_prod["dev_chooser_enabled"] is False
        assert cfg_prod["accounts"] == []

        r_blocked = client.post("/api/auth/google", json={"email": "spoof@gmail.com", "password": "secret123"})
        assert r_blocked.status_code == 401

        userinfo_resp = httpx.Response(
            200,
            json={"email": "oauth.user@gmail.com", "email_verified": True, "name": "Priya Verma"},
            request=httpx.Request("GET", "https://www.googleapis.com/oauth2/v3/userinfo"),
        )
        with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=userinfo_resp):
            r_oauth = client.post("/api/auth/google", json={"access_token": "valid-google-access-token"})
            assert r_oauth.status_code == 200
            assert r_oauth.json()["user"]["email"] == "oauth.user@gmail.com"
            assert r_oauth.json()["user"]["name"] == "Priya Verma"
            assert r_oauth.json()["user"]["auth_provider"] == "google"
    finally:
        app.dependency_overrides.clear()


def test_ticket_vision_scan_pro_alarm_and_coach_pulse(client: TestClient, tmp_path):
    """Verify Gemini Vision ticket scan, Pro Wake Alarm plan feature, removed connection-check, and SQLite coach pulse."""
    db_file = str(tmp_path / "smart_features.db")
    settings = Settings(RAILRADAR_API_KEY="", GEMINI_API_KEY="mock_gemini", DATABASE_PATH=db_file)

    scanned = ScannedTicketInfo(
        train_number="15103",
        train_name="Gorakhpur Banaras InterCity",
        pnr="4512890123",
        from_station="GKP",
        to_station="BNRS",
        travel_date="2026-12-08",
        travel_class="3A",
        coach_seat="B2 / 34",
        passenger_name="Aarav",
        confidence_note="Extracted clearly",
    )
    fake_gemini = SimpleNamespace(
        aio=SimpleNamespace(
            models=SimpleNamespace(
                generate_content=AsyncMock(return_value=SimpleNamespace(parsed=scanned, text=scanned.model_dump_json()))
            )
        )
    )
    app.dependency_overrides[get_llm_service] = lambda: LLMService(settings=settings, client=fake_gemini)
    app.dependency_overrides[get_railway_service] = lambda: RailwayService(settings=settings)
    pulse_svc = CoachPulseService(settings=settings)
    app.dependency_overrides[get_coach_pulse_svc] = lambda: pulse_svc

    try:
        bad_scan = client.post("/api/tickets/scan", files={"file": ("notes.txt", b"hello", "text/plain")})
        assert bad_scan.status_code == 400

        scan_res = client.post("/api/tickets/scan", files={"file": ("ticket.jpg", b"\xff\xd8\xfffakejpeg", "image/jpeg")})
        assert scan_res.status_code == 200
        sb = scan_res.json()
        assert sb["train_number"] == "15103"
        assert sb["coach_seat"] == "B2 / 34"
        assert sb["pnr"] == "4512890123"

        removed_conn = client.get("/api/trains/connection-check?train_a=12952&train_b=15103&junction=BPL")
        assert removed_conn.status_code == 404

        plans_res = client.get("/api/subscriptions/plans")
        assert plans_res.status_code == 200
        pro_plans = [p for p in plans_res.json() if p["plan_id"] in {"pro_monthly", "pro_annual"}]
        assert len(pro_plans) == 2
        for plan in pro_plans:
            assert any("Wake Me Before My Station" in feat for feat in plan["features"])

        smart_js = client.get("/static/js/smart-features.js").text
        assert "requireProForWakeAlarm" in smart_js
        assert "openConnectionCheckModal" not in smart_js
        assert "'Scanned Passenger'" not in smart_js
        state_js = client.get("/static/js/state.js").text
        assert "isValidTicketRecord" in state_js

        empty_pulse = client.get("/api/trains/15103/coach-pulse")
        assert empty_pulse.status_code == 200
        assert empty_pulse.json()["total_reports"] == 0

        p1 = client.post(
            "/api/trains/15103/coach-pulse",
            json={"coach": "b2", "crowd_level": "packed", "ac_status": "issue", "water_status": "empty"},
        )
        assert p1.status_code == 200
        pb = p1.json()
        assert pb["total_reports"] == 1
        assert pb["coaches"][0]["coach"] == "B2"
        assert pb["coaches"][0]["dominant_crowd"] == "packed"
        assert pb["coaches"][0]["ac_status"] == "issue"
        assert pb["coaches"][0]["water_status"] == "empty"
    finally:
        app.dependency_overrides.clear()


def test_ticket_scan_rejects_invalid_addresses_and_wrong_info(client: TestClient):
    """Ensure non-tickets, missing/placeholder stations, invalid train numbers, and mismatched routes are rejected (422)."""
    settings = Settings(RAILRADAR_API_KEY="mock_rail", GEMINI_API_KEY="mock_gemini")
    mock_result = {"val": None}

    async def fake_generate(*args, **kwargs):
        val = mock_result["val"]
        return SimpleNamespace(parsed=val, text=val.model_dump_json())

    fake_gemini = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=fake_generate)))
    app.dependency_overrides[get_llm_service] = lambda: LLMService(settings=settings, client=fake_gemini)
    app.dependency_overrides[get_railway_service] = lambda: RailwayService(settings=settings)

    try:
        # 1. Image is not a railway ticket or board
        mock_result["val"] = ScannedTicketInfo(
            is_valid_ticket_or_board=False,
            rejection_reason="This image appears to be a restaurant receipt, not an IRCTC ticket.",
            train_number="15103",
            from_station="GKP",
            to_station="BNRS",
        )
        r_not_ticket = client.post("/api/tickets/scan", files={"file": ("receipt.jpg", b"\xff\xd8\xff", "image/jpeg")})
        assert r_not_ticket.status_code == 422

        # 2. Image lacks proper From/To railway station address (only placeholder strings)
        mock_result["val"] = ScannedTicketInfo(
            is_valid_ticket_or_board=True,
            train_number="15103",
            from_station="Origin",
            to_station="N/A",
            pnr="1234",
        )
        r_bad_addr = client.post("/api/tickets/scan", files={"file": ("blurry.jpg", b"\xff\xd8\xff", "image/jpeg")})
        assert r_bad_addr.status_code == 422

        # 3. Wrong / non-existent train number caught via RailRadar 404
        mock_result["val"] = ScannedTicketInfo(
            is_valid_ticket_or_board=True,
            train_number="99999",
            from_station="GKP",
            to_station="BNRS",
        )
        not_found_resp = httpx.Response(
            404,
            json={"success": False, "message": "Train not found"},
            request=httpx.Request("GET", "https://api.railradar.in/v1/trains/99999"),
        )
        with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=not_found_resp):
            r_wrong_train = client.post("/api/tickets/scan", files={"file": ("wrong_no.jpg", b"\xff\xd8\xff", "image/jpeg")})
            assert r_wrong_train.status_code == 422

        # 4. Wrong station addresses (Mumbai -> Pune) on Gorakhpur -> Banaras train 15103
        mock_result["val"] = ScannedTicketInfo(
            is_valid_ticket_or_board=True,
            train_number="15103",
            from_station="Mumbai CSMT",
            to_station="Pune Jn",
        )
        live_15103_resp = httpx.Response(
            200,
            json={
                "success": True,
                "data": {
                    "trainNumber": "15103",
                    "trainName": "Gorakhpur Banaras InterCity Express",
                    "status": "running",
                    "delayMinutes": 0,
                    "stations": [
                        {"stationCode": "GKP", "stationName": "Gorakhpur Jn", "hasDeparted": True},
                        {"stationCode": "BNRS", "stationName": "Banaras", "hasDeparted": False},
                    ],
                },
            },
            request=httpx.Request("GET", "https://api.railradar.in/v1/trains/15103"),
        )
        with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=live_15103_resp):
            r_mismatch = client.post("/api/tickets/scan", files={"file": ("mismatch.jpg", b"\xff\xd8\xff", "image/jpeg")})
            assert r_mismatch.status_code == 422

            # 5. Matching stations pass verification & get verified_by_railway=True
            mock_result["val"] = ScannedTicketInfo(
                is_valid_ticket_or_board=True,
                train_number="15103",
                from_station="Gorakhpur",
                to_station="Banaras",
                pnr="4512890123",
            )
            r_ok = client.post("/api/tickets/scan", files={"file": ("valid.jpg", b"\xff\xd8\xff", "image/jpeg")})
            assert r_ok.status_code == 200
            ok_body = r_ok.json()
            assert ok_body["verified_by_railway"] is True
            assert ok_body["train_name"] == "Gorakhpur Banaras InterCity Express"
    finally:
        app.dependency_overrides.clear()


def test_production_security_hardening(client: TestClient, tmp_path):
    """Verify security headers, production secret enforcement, proxy header spoofing guard, replay block, and upload/schema caps."""
    from app.main import create_app
    from app.models.auth import CheckoutRequest

    # 1. Security headers present on UI and API responses
    r_hdr = client.get("/ui")
    assert r_hdr.status_code == 200
    assert r_hdr.headers.get("x-content-type-options") == "nosniff"
    assert r_hdr.headers.get("x-frame-options") == "SAMEORIGIN"
    assert r_hdr.headers.get("referrer-policy") == "strict-origin-when-cross-origin"

    # 2. Production refuses default/weak AUTH_SECRET_KEY and hides /docs when hardened
    with pytest.raises(RuntimeError, match="AUTH_SECRET_KEY"):
        create_app(Settings(ENVIRONMENT="production", AUTH_SECRET_KEY="railsaathi-dev-secret-change-in-production"))

    prod_app = create_app(
        Settings(
            ENVIRONMENT="production",
            AUTH_SECRET_KEY="prod-super-strong-random-secret-key-0123456789",
            CORS_ALLOWED_ORIGINS="https://railsaathi.in",
        )
    )
    prod_client = TestClient(prod_app)
    assert prod_client.get("/docs").status_code == 404

    # 3. Coach pulse rejects HTML/XSS payloads in coach field
    r_bad_coach = client.post(
        "/api/trains/15103/coach-pulse",
        json={"coach": "<script>", "crowd_level": "low"},
    )
    assert r_bad_coach.status_code == 422

    # 4. Empty audio upload rejected cleanly (400) before invoking STT
    r_empty_audio = client.post(
        "/api/voice/stt",
        files={"file": ("empty.webm", b"", "audio/webm")},
    )
    assert r_empty_audio.status_code == 400

    # 5. X-Forwarded-For spoofing cannot bypass free AI trial when TRUST_PROXY_HEADERS=False
    db_file = str(tmp_path / "sec_auth.db")
    sec_settings = Settings(
        DATABASE_PATH=db_file,
        ENVIRONMENT="development",
        FREE_AI_TRIAL_LIMIT=1,
        SUBSCRIPTION_ENFORCEMENT_ENABLED=True,
        TRUST_PROXY_HEADERS=False,
        GEMINI_API_KEY="",
    )
    sec_auth = AuthService(settings=sec_settings)
    sec_assistant = AssistantService(
        settings=sec_settings,
        llm_service=LLMService(settings=sec_settings),
        railway_service=RailwayService(settings=Settings(RAILRADAR_API_KEY="mock_key")),
        tts_service=SarvamTTSService(settings=Settings(SARVAM_API_KEY="")),
    )
    app.dependency_overrides[get_auth_svc] = lambda: sec_auth
    app.dependency_overrides[get_assistant_service] = lambda: sec_assistant
    rail_resp = httpx.Response(
        200,
        json=MOCK_LIVE_ON_TIME_PAYLOAD,
        request=httpx.Request("GET", "https://api.railradar.in/v1/trains/15103"),
    )
    try:
        with patch("app.api.routes.get_settings", return_value=sec_settings), patch(
            "httpx.AsyncClient.get", new_callable=AsyncMock, return_value=rail_resp
        ):
            r1 = client.post(
                "/api/assistant/query",
                json={"text": "15103", "include_audio": False},
                headers={"X-Forwarded-For": "10.0.0.1"},
            )
            assert r1.status_code == 200
            r2 = client.post(
                "/api/assistant/query",
                json={"text": "15103", "include_audio": False},
                headers={"X-Forwarded-For": "10.0.0.2"},
            )
            assert r2.status_code == 402
    finally:
        app.dependency_overrides.clear()

    # 6. Razorpay payment ID cannot be replayed across accounts
    pay_settings = Settings(
        DATABASE_PATH=db_file,
        RAZORPAY_KEY_ID="rzp_test_key",
        RAZORPAY_KEY_SECRET="rzp_test_secret",
        REQUIRE_REAL_PAYMENT=True,
    )
    pay_auth = AuthService(settings=pay_settings)
    u1 = pay_auth.register("User One", "u1@example.com", "password123").user
    u2 = pay_auth.register("User Two", "u2@example.com", "password123").user
    order_id, payment_id = "order_abc", "pay_xyz"
    sig = hmac.new(b"rzp_test_secret", f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()

    fake_pay_resp = httpx.Response(
        200,
        json={"id": payment_id, "order_id": order_id, "status": "captured", "amount": 14900},
        request=httpx.Request("GET", f"https://api.razorpay.com/v1/payments/{payment_id}"),
    )
    payload = CheckoutRequest(
        plan_id="pro_monthly",
        payment_method="upi",
        razorpay_order_id=order_id,
        razorpay_payment_id=payment_id,
        razorpay_signature=sig,
    )
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock, return_value=fake_pay_resp):
        pro_u1 = asyncio.run(pay_auth.verify_and_activate_subscription(user_id=u1.id, payload=payload))
        assert pro_u1.plan == "pro"
        from app.services.auth_service import AuthServiceError
        with pytest.raises(AuthServiceError) as exc_info:
            asyncio.run(pay_auth.verify_and_activate_subscription(user_id=u2.id, payload=payload))
        assert exc_info.value.code == "PAYMENT_ALREADY_REDEEMED"
