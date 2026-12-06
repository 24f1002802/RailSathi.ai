"""Tests for outbound 'Call Me with Train Status' telephony endpoints and service."""

import asyncio
import base64
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import httpx
import pytest

from app.api.routes import get_assistant_service, get_outbound_call_service, get_tts_service
from app.config import Settings
from app.main import create_app
from app.models.telephony import normalize_phone_number
from app.models.train import (
    DataFreshness,
    LiveTrainResponse,
    LocationInfo,
    StationInfo,
    TargetStationStatus,
)
from app.services.outbound_call_service import OutboundCallService


def test_normalize_phone_number():
    assert normalize_phone_number("9876543210") == "+919876543210"
    assert normalize_phone_number("09876543210") == "+919876543210"
    assert normalize_phone_number("91 98765-43210") == "+919876543210"
    assert normalize_phone_number("+91 98765 43210") == "+919876543210"
    assert normalize_phone_number("+14155552671") == "+14155552671"

    with pytest.raises(ValueError):
        normalize_phone_number("12345")
    with pytest.raises(ValueError):
        normalize_phone_number("abcde12345")


def _mock_live_train() -> LiveTrainResponse:
    return LiveTrainResponse(
        train_number="12919",
        train_name="Malwa SF Express",
        running_status="Running on time",
        delay_minutes=0,
        data_freshness=DataFreshness.LIVE,
        freshness_message="Live GPS telemetry received 1 minute ago.",
        data_source="railradar",
        current_location=LocationInfo(
            latitude=23.25,
            longitude=77.41,
            speed_kmh=95.0,
            readable_location="Near Bhopal Junction (BPL)",
        ),
        next_station=StationInfo(
            station_code="BPL",
            station_name="Bhopal Jn",
            scheduled_arrival="17:20",
            expected_arrival="17:20",
            platform="2",
        ),
        target_station=TargetStationStatus(
            station_code="BPL",
            station_name="Bhopal Jn",
            status="Next Stop",
            scheduled_arrival="17:20",
            expected_arrival="17:20",
            platform="2",
            voice_summary_target="Arriving at Bhopal Jn at 17:20.",
        ),
        voice_summary="Train 12919 Malwa SF Express is running on time near Bhopal Junction.",
        last_updated=datetime.now(timezone.utc),
    )


def test_outbound_call_demo_lifecycle():
    async def _run():
        db_file = Path(".pytest_cache/test_outbound_demo.db")
        db_file.unlink(missing_ok=True)
        settings = Settings(
            DATABASE_PATH=str(db_file),
            EXOTEL_ACCOUNT_SID="",
            TWILIO_ACCOUNT_SID="",
            SARVAM_API_KEY="",
        )

        mock_railway = MagicMock()
        mock_railway.get_live_train_status = AsyncMock(return_value=_mock_live_train())

        fake_wav = b"RIFF\x24\x00\x00\x00WAVEfmt "
        mock_tts = MagicMock()
        mock_tts.is_configured = True
        mock_tts.synthesize_speech = AsyncMock(
            return_value=(base64.b64encode(fake_wav).decode("ascii"), "req-1", "priya", 8000, "wav")
        )

        svc = OutboundCallService(
            settings=settings,
            railway_service=mock_railway,
            tts_service=mock_tts,
        )

        app = create_app()
        app.dependency_overrides[get_outbound_call_service] = lambda: svc

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # 1. Initiate outbound status call (falls back to demo when no provider keys)
            res = await client.post(
                "/api/telephony/call-status",
                json={
                    "phone_number": "9876543210",
                    "train_number": "12919",
                    "station": "BPL",
                    "language": "hi-IN",
                },
            )
            assert res.status_code == 200
            body = res.json()
            call_id = body["call_id"]
            assert body["provider"] == "demo"
            assert body["status"] == "simulated"
            assert body["phone_number"] == "+919****210"
            assert body["train_number"] == "12919"
            assert body["audio_base64"] is not None
            assert "Bhopal Jn" in body["spoken_message"]

            # 2. Fetch call status & list
            get_res = await client.get(f"/api/telephony/calls/{call_id}")
            assert get_res.status_code == 200
            assert get_res.json()["call_id"] == call_id

            list_res = await client.get("/api/telephony/calls")
            assert list_res.status_code == 200
            assert any(c["call_id"] == call_id for c in list_res.json()["calls"])

            # 3. TwiML XML & WAV audio serving
            twiml_res = await client.get(f"/api/telephony/twilio/twiml/{call_id}")
            assert twiml_res.status_code == 200
            assert "<Play>" in twiml_res.text
            assert f"/api/telephony/audio/{call_id}.wav" in twiml_res.text

            audio_res = await client.get(f"/api/telephony/audio/{call_id}.wav")
            assert audio_res.status_code == 200
            assert audio_res.headers["content-type"] == "audio/wav"
            assert audio_res.content == fake_wav

            # 4. Status callback webhook updates SQLite record
            cb_res = await client.post(
                f"/api/telephony/status-callback/{call_id}",
                data={"CallStatus": "completed", "CallDuration": "24", "CallSid": "EXO12345"},
            )
            assert cb_res.status_code == 200
            assert cb_res.json()["status"] == "completed"
            assert cb_res.json()["duration_seconds"] == 24

            updated_res = await client.get(f"/api/telephony/calls/{call_id}")
            assert updated_res.json()["status"] == "completed"
            assert updated_res.json()["provider_call_sid"] == "EXO12345"

    asyncio.run(_run())


def test_outbound_call_twilio_and_exotel_dispatch():
    async def _run():
        mock_railway = MagicMock()
        mock_railway.get_live_train_status = AsyncMock(return_value=_mock_live_train())
        mock_tts = MagicMock()
        mock_tts.is_configured = False

        twilio_db = Path(".pytest_cache/test_twilio.db")
        exotel_db = Path(".pytest_cache/test_exotel.db")
        twilio_db.unlink(missing_ok=True)
        exotel_db.unlink(missing_ok=True)

        # 1. Twilio dispatch
        twilio_settings = Settings(
            DATABASE_PATH=str(twilio_db),
            TELEPHONY_PROVIDER="twilio",
            TWILIO_ACCOUNT_SID="AC123",
            TWILIO_AUTH_TOKEN="tok123",
            TWILIO_FROM_NUMBER="+15005550006",
        )
        mock_http = MagicMock()
        twilio_resp = MagicMock(status_code=201)
        twilio_resp.json.return_value = {"sid": "CA999", "status": "queued"}
        mock_http.post = AsyncMock(return_value=twilio_resp)

        twilio_svc = OutboundCallService(
            settings=twilio_settings,
            railway_service=mock_railway,
            tts_service=mock_tts,
            client=mock_http,
        )
        from app.models.telephony import OutboundCallRequest

        t_res = await twilio_svc.initiate_status_call(
            OutboundCallRequest(phone_number="9876543210", train_number="12919", language="en-IN"),
            base_url="https://railsaathi.example.com",
        )
        assert t_res.provider == "twilio"
        assert t_res.status == "queued"
        assert t_res.provider_call_sid == "CA999"
        assert "Malwa SF Express" in t_res.spoken_message

        # 2. Exotel dispatch
        exotel_settings = Settings(
            DATABASE_PATH=str(exotel_db),
            TELEPHONY_PROVIDER="exotel",
            EXOTEL_ACCOUNT_SID="exo_sid",
            EXOTEL_API_KEY="exo_key",
            EXOTEL_API_TOKEN="exo_tok",
            EXOTEL_CALLER_ID="08012345678",
        )
        exo_resp = MagicMock(status_code=200)
        exo_resp.json.return_value = {"Call": {"Sid": "EXO777"}}
        mock_http.post = AsyncMock(return_value=exo_resp)

        exo_svc = OutboundCallService(
            settings=exotel_settings,
            railway_service=mock_railway,
            tts_service=mock_tts,
            client=mock_http,
        )
        e_res = await exo_svc.initiate_status_call(
            OutboundCallRequest(phone_number="9876543210", train_number="12919", station="BPL", language="hi-IN"),
            base_url="https://railsaathi.example.com",
        )
        assert e_res.provider == "exotel"
        assert e_res.status == "initiated"
        assert e_res.provider_call_sid == "EXO777"

    asyncio.run(_run())


def test_twilio_inbound_and_gather_sarvam_voice():
    async def _run():
        from app.models.assistant import AssistantQueryResponse, ParsedTrainIntent

        fake_wav = b"RIFF\x24\x00\x00\x00WAVEfmt "
        mock_tts = MagicMock()
        mock_tts.is_configured = True
        mock_tts.synthesize_speech = AsyncMock(
            return_value=(base64.b64encode(fake_wav).decode("ascii"), "req-tts", "priya", 8000, "wav")
        )

        mock_assistant = MagicMock()
        mock_assistant.handle_text_query = AsyncMock(
            return_value=AssistantQueryResponse(
                session_id="CA_INBOUND_1",
                user_text="12919 kahan hai",
                parsed_intent=ParsedTrainIntent(
                    intent="live_status",
                    train_number="12919",
                    detected_language="hi",
                ),
                reply_text="ट्रेन 12919 मालवा एक्सप्रेस समय पर चल रही है।",
                language_code="hi-IN",
                tts_status="skipped_disabled",
            )
        )

        app = create_app()
        app.dependency_overrides[get_tts_service] = lambda: mock_tts
        app.dependency_overrides[get_assistant_service] = lambda: mock_assistant

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://example.trycloudflare.com") as client:
            # 1. Inbound call hits /api/telephony/twilio/inbound
            in_res = await client.post("/api/telephony/twilio/inbound", data={"CallSid": "CA_INBOUND_1"})
            assert in_res.status_code == 200
            assert "application/xml" in in_res.headers["content-type"]
            assert "<Gather" in in_res.text
            assert "/api/telephony/audio/inbound-welcome.wav" in in_res.text
            assert "/api/telephony/twilio/gather" in in_res.text

            # 2. Caller speaks or enters digits -> /api/telephony/twilio/gather
            g_res = await client.post(
                "/api/telephony/twilio/gather",
                data={"CallSid": "CA_INBOUND_1", "SpeechResult": "12919 kahan hai"},
            )
            assert g_res.status_code == 200
            assert "<Play>" in g_res.text
            assert "<Gather" in g_res.text
            assert "/api/telephony/audio/inbound-" in g_res.text

            # 3. Verify welcome WAV audio is served
            wav_res = await client.get("/api/telephony/audio/inbound-welcome.wav")
            assert wav_res.status_code == 200
            assert wav_res.content == fake_wav

    asyncio.run(_run())


def test_twilio_gather_defaults_digits_to_hindi_and_respects_session_language():
    async def _run():
        from app.models.assistant import AssistantQueryResponse, ParsedTrainIntent
        from app.services.session_service import SessionStore

        store = SessionStore()
        captured_requests = []

        async def _fake_handle(req):
            captured_requests.append(req)
            lang = req.language_override or ("en-IN" if "where" in req.text.lower() else "hi-IN")
            return AssistantQueryResponse(
                session_id=req.session_id or "s1",
                user_text=req.text,
                parsed_intent=ParsedTrainIntent(
                    intent="live_status",
                    train_number="15104",
                    detected_language="en" if lang == "en-IN" else "hi",
                    tts_language_code=lang,
                ),
                reply_text="Reply text",
                language_code=lang,
                tts_status="skipped_disabled",
            )

        mock_assistant = MagicMock()
        mock_assistant.session_store = store
        mock_assistant.handle_text_query = AsyncMock(side_effect=_fake_handle)

        mock_tts = MagicMock()
        mock_tts.is_configured = False

        app = create_app()
        app.dependency_overrides[get_assistant_service] = lambda: mock_assistant
        app.dependency_overrides[get_tts_service] = lambda: mock_tts

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # 1. Keypad digits -> defaults to Hindi (hi-IN)
            r1 = await client.post("/api/telephony/twilio/gather", data={"CallSid": "CALL_HI", "Digits": "15104"})
            assert r1.status_code == 200
            assert captured_requests[-1].language_override == "hi-IN"

            # 2. Bare spoken train number -> defaults to Hindi (hi-IN)
            r2 = await client.post("/api/telephony/twilio/gather", data={"CallSid": "CALL_HI2", "SpeechResult": "15104!"})
            assert r2.status_code == 200
            assert captured_requests[-1].language_override == "hi-IN"

            # 3. Full English query -> language_override is None (auto-detected)
            r3 = await client.post(
                "/api/telephony/twilio/gather",
                data={"CallSid": "CALL_EN", "SpeechResult": "Where is train 15104?"},
            )
            assert r3.status_code == 200
            assert captured_requests[-1].language_override is None

            # 4. Subsequent keypad entry in English session -> carries forward en-IN
            store.record_turn(session_id="CALL_EN", user_text="Where is 15104?", assistant_reply="On time", language="en")
            r4 = await client.post("/api/telephony/twilio/gather", data={"CallSid": "CALL_EN", "Digits": "12919"})
            assert r4.status_code == 200
            assert captured_requests[-1].language_override == "en-IN"

    asyncio.run(_run())
