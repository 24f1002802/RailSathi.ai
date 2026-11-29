"""Unit and WebSocket integration tests for telephony audio framing and Exotel Voicebot."""

import base64
import json
import struct
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.routes import get_assistant_service
from app.main import app
from app.models.assistant import AssistantQueryResponse, ParsedTrainIntent
from app.services.session_service import get_session_store
from app.services.telephony_audio import (
    EXOTEL_ALIGNMENT_BYTES,
    SimpleEnergyVAD,
    chunk_pcm_for_exotel,
    compute_pcm16_rms,
    pcm16_to_wav,
    wav_to_pcm16,
)


def _make_pcm(amplitude: int, num_samples: int) -> bytes:
    """Generate synthetic 16-bit little-endian mono PCM audio."""
    return struct.pack(f"<{num_samples}h", *([amplitude] * num_samples))


def test_pcm16_wav_roundtrip_and_chunk_alignment():
    """Verify WAV conversion roundtrip and strict 320-byte Exotel PCM alignment."""
    raw_pcm = _make_pcm(1200, 2500)  # 5000 bytes (not a multiple of 320)
    wav_bytes = pcm16_to_wav(raw_pcm, sample_rate=8000, channels=1)
    assert wav_bytes[:4] == b"RIFF"

    extracted_pcm, sr = wav_to_pcm16(wav_bytes)
    assert sr == 8000
    assert extracted_pcm == raw_pcm

    chunks = chunk_pcm_for_exotel(extracted_pcm, chunk_size=3200)
    assert len(chunks) == 2
    assert len(chunks[0]) == 3200
    assert len(chunks[1]) % EXOTEL_ALIGNMENT_BYTES == 0
    assert len(chunks[1]) == 1920  # 1800 bytes padded up to next 320-byte boundary


def test_chunk_pcm_invalid_chunk_size_raises():
    """Reject chunk sizes that are not positive multiples of 320 bytes."""
    with pytest.raises(ValueError):
        chunk_pcm_for_exotel(b"\x00" * 640, chunk_size=500)


def test_compute_rms_and_simple_energy_vad():
    """Verify RMS energy detection and end-of-utterance detection after trailing silence."""
    assert compute_pcm16_rms(b"") == 0.0
    assert compute_pcm16_rms(_make_pcm(0, 800)) == 0.0
    assert compute_pcm16_rms(_make_pcm(2000, 800)) == pytest.approx(2000.0)

    vad = SimpleEnergyVAD(
        sample_rate=8000,
        rms_threshold=500.0,
        silence_duration_ms=400,
        min_speech_ms=200,
    )
    # 100ms chunks = 800 samples = 1600 bytes each
    speech_chunk = _make_pcm(2000, 800)
    silence_chunk = _make_pcm(10, 800)

    # Leading silence is ignored
    assert vad.add_chunk(silence_chunk) is None
    # 300ms speech
    assert vad.add_chunk(speech_chunk) is None
    assert vad.add_chunk(speech_chunk) is None
    assert vad.add_chunk(speech_chunk) is None
    # 300ms silence -> not yet reached 400ms
    assert vad.add_chunk(silence_chunk) is None
    assert vad.add_chunk(silence_chunk) is None
    assert vad.add_chunk(silence_chunk) is None
    # 400ms silence -> triggers utterance emission (3 speech + 4 trailing silence chunks)
    utterance = vad.add_chunk(silence_chunk)
    assert utterance is not None
    assert len(utterance) == 7 * len(speech_chunk)


def test_exotel_dynamic_endpoint():
    """Verify GET /api/telephony/exotel/endpoint builds ws/wss stream URL."""
    client = TestClient(app)
    resp = client.get("/api/telephony/exotel/endpoint", headers={"host": "railsaathi.example.com", "x-forwarded-proto": "https"})
    assert resp.status_code == 200
    assert resp.json() == {"url": "wss://railsaathi.example.com/api/telephony/exotel/stream"}


def _build_mock_assistant():
    """Build a mocked AssistantService returning 8kHz WAV replies without network calls."""
    reply_wav = pcm16_to_wav(_make_pcm(900, 2000), sample_rate=8000, channels=1)
    reply_wav_b64 = base64.b64encode(reply_wav).decode("ascii")

    mock_tts = MagicMock()
    mock_tts.is_configured = True
    mock_tts.synthesize_speech = AsyncMock(
        return_value=(reply_wav_b64, "req-tts-1", "priya", 8000, "wav")
    )

    mock_assistant = MagicMock()
    mock_assistant.tts_service = mock_tts
    mock_assistant.session_store = get_session_store()

    intent = ParsedTrainIntent(
        intent="live_status",
        train_number="15103",
        target_station="BNRS",
        detected_language="hi",
    )

    mock_assistant.handle_text_query = AsyncMock(
        return_value=AssistantQueryResponse(
            session_id="CALL_TEST_123",
            user_text="Train 15103 live status",
            parsed_intent=intent,
            reply_text="Train 1 5 1 0 3 Gorakhpur Banaras Intercity samay par chal rahi hai.",
            language_code="hi-IN",
            tts_status="skipped_disabled",
        )
    )
    mock_assistant.handle_voice_query = AsyncMock(
        return_value=AssistantQueryResponse(
            session_id="CALL_TEST_123",
            user_text="15103 kahan hai?",
            parsed_intent=intent,
            reply_text="Train 1 5 1 0 3 abhi Mau junction ke paas hai.",
            language_code="hi-IN",
            tts_status="skipped_disabled",
        )
    )
    return mock_assistant


def test_exotel_websocket_welcome_dtmf_voice_and_stop():
    """End-to-end Exotel Voicebot WebSocket flow: connected/start -> DTMF -> voice VAD -> stop."""
    mock_assistant = _build_mock_assistant()
    store = get_session_store()
    store.record_turn("CALL_TEST_123", "15103 kahan hai?", "Mau ke paas hai.", train_number="15103")
    assert store.get("CALL_TEST_123") is not None

    app.dependency_overrides[get_assistant_service] = lambda: mock_assistant
    try:
        client = TestClient(app)
        with client.websocket_connect("/api/telephony/exotel/stream") as ws:
            # 1. Connected & Start
            ws.send_text(json.dumps({"event": "connected", "protocol": "Call", "version": "1.0.0"}))
            ws.send_text(
                json.dumps(
                    {
                        "event": "start",
                        "stream_sid": "STRM_001",
                        "start": {
                            "stream_sid": "STRM_001",
                            "call_sid": "CALL_TEST_123",
                            "media_format": {"encoding": "audio/x-raw", "sample_rate": 8000},
                        },
                    }
                )
            )

            # Collect welcome frames until 'mark'
            welcome_media_chunks = []
            while True:
                msg = json.loads(ws.receive_text())
                if msg["event"] == "media":
                    raw = base64.b64decode(msg["media"]["payload"])
                    assert len(raw) % EXOTEL_ALIGNMENT_BYTES == 0
                    welcome_media_chunks.append(raw)
                elif msg["event"] == "mark":
                    assert msg["mark"]["name"] == "welcome"
                    break

            assert len(welcome_media_chunks) >= 1
            ws.send_text(json.dumps({"event": "mark", "mark": {"name": "welcome"}}))

            # 2. DTMF 5-digit train lookup ('15103')
            for digit in "15103":
                ws.send_text(json.dumps({"event": "dtmf", "dtmf": {"digit": digit}}))

            dtmf_chunks = []
            while True:
                msg = json.loads(ws.receive_text())
                if msg["event"] == "media":
                    raw = base64.b64decode(msg["media"]["payload"])
                    assert len(raw) % EXOTEL_ALIGNMENT_BYTES == 0
                    dtmf_chunks.append(raw)
                elif msg["event"] == "mark":
                    assert msg["mark"]["name"] == "dtmf-reply"
                    break

            assert len(dtmf_chunks) >= 1
            mock_assistant.handle_text_query.assert_awaited()
            ws.send_text(json.dumps({"event": "mark", "mark": {"name": "dtmf-reply"}}))

            # 3. Caller voice frames (400ms speech + 800ms silence to cross default 700ms VAD silence)
            speech_100ms = base64.b64encode(_make_pcm(2500, 800)).decode("ascii")
            silence_100ms = base64.b64encode(_make_pcm(0, 800)).decode("ascii")

            for _ in range(4):
                ws.send_text(json.dumps({"event": "media", "media": {"payload": speech_100ms}}))
            for _ in range(8):
                ws.send_text(json.dumps({"event": "media", "media": {"payload": silence_100ms}}))

            voice_chunks = []
            while True:
                msg = json.loads(ws.receive_text())
                if msg["event"] == "media":
                    raw = base64.b64decode(msg["media"]["payload"])
                    assert len(raw) % EXOTEL_ALIGNMENT_BYTES == 0
                    voice_chunks.append(raw)
                elif msg["event"] == "mark":
                    assert msg["mark"]["name"] == "reply"
                    break

            assert len(voice_chunks) >= 1
            mock_assistant.handle_voice_query.assert_awaited()

            # 4. Call Stop clears session memory
            ws.send_text(json.dumps({"event": "stop", "stop": {"call_sid": "CALL_TEST_123"}}))

        assert store.get("CALL_TEST_123") is None
    finally:
        app.dependency_overrides.clear()
