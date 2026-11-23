"""Piper TTS over HTTP (T12, S26/D9).

Piper is GPL-3.0-or-later, so it is never imported here: the engine runs as a
separate process or container and this adapter only speaks the documented
``POST /synthesize`` / ``GET /info`` HTTP contract.
"""

from __future__ import annotations

import io
import time
import wave
from collections.abc import Callable

import httpx

from clinic_voice_agent.domain.models import PcmAudio, TtsInfo, TtsStatus, VoiceSpec

DEFAULT_TIMEOUT_S = 20.0
PCM16_BYTES = 2


class TtsError(RuntimeError):
    """The Piper sidecar failed or returned an invalid WAV payload."""


class PiperHttpTts:
    """HTTP client for the isolated Piper engine."""

    def __init__(  # noqa: PLR0913 - options mirror the settings contract
        self,
        *,
        base_url: str,
        voice: str,
        speaker_id: int | None = None,
        length_scale: float = 1.0,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        client_factory: Callable[[], httpx.AsyncClient] | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._voice = voice
        self._speaker_id = speaker_id
        self._length_scale = length_scale
        self._timeout_s = timeout_s
        self._client_factory = client_factory or (
            lambda: httpx.AsyncClient(timeout=self._timeout_s)
        )

    # --- port implementation ----------------------------------------------
    async def synthesize(self, text: str, *, voice: VoiceSpec | None = None) -> PcmAudio:
        """Synthesize one sentence and return its mono 16-bit PCM."""
        spec = voice or VoiceSpec(
            name=self._voice,
            speaker_id=self._speaker_id,
            length_scale=self._length_scale,
        )
        payload: dict[str, object] = {
            "text": text,
            "length_scale": spec.length_scale,
        }
        if spec.speaker_id is not None:
            payload["speaker_id"] = spec.speaker_id
        response = await self._post_synthesize(payload)
        return self._parse_wav(response.content, spec.name)

    async def healthcheck(self) -> TtsStatus:
        """Check ``GET /info`` without raising."""
        started = time.perf_counter()
        try:
            async with self._client_factory() as client:
                response = await client.get(f"{self._base_url}/info")
        except Exception as error:
            return TtsStatus(ok=False, detail=f"Piper sidecar unreachable: {error}")
        latency_ms = (time.perf_counter() - started) * 1000.0
        if response.status_code != httpx.codes.OK:
            return TtsStatus(
                ok=False,
                detail=f"Piper returned HTTP {response.status_code}",
                latency_ms=latency_ms,
            )
        return TtsStatus(
            ok=True,
            detail=f"Piper HTTP reachable at {self._base_url}",
            latency_ms=latency_ms,
        )

    def describe(self) -> TtsInfo:
        return TtsInfo(engine="piper-http", voice=self._voice, base_url=self._base_url)

    # --- internals ---------------------------------------------------------
    async def _post_synthesize(self, payload: dict[str, object]) -> httpx.Response:
        last_error: Exception | None = None
        for attempt in range(2):
            try:
                async with self._client_factory() as client:
                    response = await client.post(f"{self._base_url}/synthesize", json=payload)
            except (httpx.ConnectError, httpx.ReadError, httpx.RemoteProtocolError) as error:
                last_error = error
                if attempt == 0:
                    continue
                break
            if response.status_code != httpx.codes.OK:
                raise TtsError(f"Piper returned HTTP {response.status_code}")
            return response
        raise TtsError(f"Piper sidecar unreachable: {last_error}")

    @staticmethod
    def _parse_wav(data: bytes, voice: str) -> PcmAudio:
        try:
            with wave.open(io.BytesIO(data), "rb") as handle:
                channels = handle.getnchannels()
                width = handle.getsampwidth()
                rate = handle.getframerate()
                frames = handle.readframes(handle.getnframes())
        except (wave.Error, EOFError) as error:
            raise TtsError(f"Piper returned an invalid WAV for voice {voice}: {error}") from error
        if channels != 1:
            raise TtsError(f"Piper returned {channels} channels; expected mono")
        if width != PCM16_BYTES:
            raise TtsError(f"Piper returned {width * 8}-bit audio; expected 16-bit")
        return PcmAudio(pcm16=frames, sample_rate=rate)


__all__ = ["DEFAULT_TIMEOUT_S", "PiperHttpTts", "TtsError"]
