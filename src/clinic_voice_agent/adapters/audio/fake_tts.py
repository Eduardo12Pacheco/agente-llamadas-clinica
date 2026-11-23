"""Deterministic fake TTS used for pacing, barge-in and contract tests (D10).

The output is an amplitude-modulated 220 Hz tone of
``max(0.4 s, 0.06 s * len(text))`` at 16 kHz, which is enough to exercise the
player without any model or network.
"""

from __future__ import annotations

import asyncio
import math

import numpy as np

from clinic_voice_agent.domain.audio.pcm import float32_to_pcm16
from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import PcmAudio, TtsInfo, TtsStatus, VoiceSpec

SAMPLE_RATE = 16000
MIN_DURATION_S = 0.4
SECONDS_PER_CHARACTER = 0.06


class FakeTts:
    """Deterministic TTS implementing the ``TtsPort`` contract."""

    def __init__(self, clock: Clock | None = None, delay_ms: int = 0) -> None:
        self._clock = clock
        self._delay_ms = delay_ms
        self.calls = 0

    async def synthesize(self, text: str, *, voice: VoiceSpec | None = None) -> PcmAudio:
        """Synthesize the deterministic tone for ``text``."""
        del voice
        self.calls += 1
        if self._delay_ms > 0:
            delay_s = self._delay_ms / 1000.0
            if self._clock is not None:
                await self._clock.sleep(delay_s)
            else:
                await asyncio.sleep(delay_s)
        duration_s = max(MIN_DURATION_S, SECONDS_PER_CHARACTER * len(text))
        count = int(duration_s * SAMPLE_RATE)
        t = np.arange(count, dtype=np.float64) / SAMPLE_RATE
        envelope = 0.65 + 0.35 * np.sin(2.0 * math.pi * 3.0 * t)
        samples = (0.28 * envelope * np.sin(2.0 * math.pi * 220.0 * t)).astype(np.float32)
        return PcmAudio(pcm16=float32_to_pcm16(samples), sample_rate=SAMPLE_RATE)

    async def healthcheck(self) -> TtsStatus:
        return TtsStatus(ok=True, detail="fake tts")

    def describe(self) -> TtsInfo:
        return TtsInfo(engine="fake", voice="fake")

    def synthesize_sync(self, text: str, *, voice: VoiceSpec | None = None) -> PcmAudio:
        return asyncio.run(self.synthesize(text, voice=voice))

    def healthcheck_sync(self) -> TtsStatus:
        return asyncio.run(self.healthcheck())


__all__ = ["FakeTts"]
