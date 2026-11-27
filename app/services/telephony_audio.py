"""Telephony audio framing (8kHz 16-bit PCM), WAV conversion, and energy VAD utilities."""

import array
import io
import math
import wave
from typing import List, Optional, Tuple


EXOTEL_ALIGNMENT_BYTES = 320  # 20ms at 8kHz, 16-bit mono (8000 * 2 * 0.02 = 320)


def pcm16_to_wav(pcm_bytes: bytes, sample_rate: int = 8000, channels: int = 1) -> bytes:
    """Wrap raw 16-bit little-endian PCM bytes in a standard RIFF WAV container."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)  # 16-bit
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


def wav_to_pcm16(audio_bytes: bytes) -> Tuple[bytes, int]:
    """Extract raw 16-bit PCM frames and sample rate from WAV bytes (falls back to raw if no RIFF header)."""
    if not audio_bytes:
        return b"", 8000

    if audio_bytes[:4] == b"RIFF":
        try:
            buf = io.BytesIO(audio_bytes)
            with wave.open(buf, "rb") as wf:
                sample_rate = wf.getframerate()
                frames = wf.readframes(wf.getnframes())
                return frames, sample_rate
        except wave.Error:
            # Fallback if malformed RIFF header
            if len(audio_bytes) > 44:
                return audio_bytes[44:], 8000
    return audio_bytes, 8000


def chunk_pcm_for_exotel(pcm_bytes: bytes, chunk_size: int = 3200) -> List[bytes]:
    """Split raw PCM into Exotel-compliant chunks (strict multiples of 320 bytes).

    Exotel requires bidirectional media payloads to be multiples of 320 bytes
    (recommended 3200 bytes = 100ms at 8kHz mono s16le) to avoid audio gaps.
    """
    if not pcm_bytes:
        return []

    if chunk_size <= 0 or chunk_size % EXOTEL_ALIGNMENT_BYTES != 0:
        raise ValueError(f"chunk_size must be a positive multiple of {EXOTEL_ALIGNMENT_BYTES} bytes.")

    # Ensure even byte count (16-bit samples)
    if len(pcm_bytes) % 2 != 0:
        pcm_bytes = pcm_bytes + b"\x00"

    chunks: List[bytes] = []
    for offset in range(0, len(pcm_bytes), chunk_size):
        chunk = pcm_bytes[offset : offset + chunk_size]
        remainder = len(chunk) % EXOTEL_ALIGNMENT_BYTES
        if remainder != 0:
            pad_len = EXOTEL_ALIGNMENT_BYTES - remainder
            chunk = chunk + (b"\x00" * pad_len)
        chunks.append(chunk)
    return chunks


def compute_pcm16_rms(pcm_bytes: bytes) -> float:
    """Compute Root-Mean-Square (RMS) amplitude of 16-bit little-endian signed PCM frames."""
    usable_len = len(pcm_bytes) - (len(pcm_bytes) % 2)
    if usable_len <= 0:
        return 0.0

    samples = array.array("h")
    samples.frombytes(pcm_bytes[:usable_len])
    if not samples:
        return 0.0

    sum_sq = sum(s * s for s in samples)
    return math.sqrt(sum_sq / len(samples))


class SimpleEnergyVAD:
    """Energy-based Voice Activity Detector for 8kHz/16kHz 16-bit mono PCM streams."""

    def __init__(
        self,
        sample_rate: int = 8000,
        rms_threshold: float = 450.0,
        silence_duration_ms: int = 700,
        min_speech_ms: int = 300,
        max_utterance_ms: int = 12000,
    ):
        self.sample_rate = sample_rate
        self.rms_threshold = rms_threshold
        self.silence_duration_ms = silence_duration_ms
        self.min_speech_ms = min_speech_ms
        self.max_utterance_ms = max_utterance_ms

        self._buffer = bytearray()
        self._speech_detected = False
        self._speech_ms = 0.0
        self._silence_ms = 0.0

    @property
    def is_speaking(self) -> bool:
        """True if active speech has started in the current buffer."""
        return self._speech_detected

    def _bytes_to_ms(self, byte_count: int) -> float:
        bytes_per_sec = self.sample_rate * 2  # 16-bit mono
        return (byte_count / bytes_per_sec) * 1000.0

    def add_chunk(self, pcm_bytes: bytes) -> Optional[bytes]:
        """Feed a PCM chunk. Returns completed utterance PCM bytes when trailing silence hits threshold."""
        if not pcm_bytes:
            return None

        rms = compute_pcm16_rms(pcm_bytes)
        chunk_ms = self._bytes_to_ms(len(pcm_bytes))

        if rms >= self.rms_threshold:
            self._speech_detected = True
            self._silence_ms = 0.0
            self._speech_ms += chunk_ms
            self._buffer.extend(pcm_bytes)
        elif self._speech_detected:
            self._buffer.extend(pcm_bytes)
            self._silence_ms += chunk_ms

            if self._silence_ms >= self.silence_duration_ms:
                return self.flush()

        # Guardrail against unbounded buffer if continuous background noise
        if self._speech_detected and self._bytes_to_ms(len(self._buffer)) >= self.max_utterance_ms:
            return self.flush()

        return None

    def flush(self) -> Optional[bytes]:
        """Flush buffered audio if minimum speech duration was met, then reset state."""
        if not self._speech_detected or self._speech_ms < self.min_speech_ms:
            self.reset()
            return None

        audio = bytes(self._buffer)
        self.reset()
        return audio

    def reset(self) -> None:
        """Clear buffer and VAD state."""
        self._buffer.clear()
        self._speech_detected = False
        self._speech_ms = 0.0
        self._silence_ms = 0.0
