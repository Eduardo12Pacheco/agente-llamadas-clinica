"""Scripted STT used by tests, CI and evals (S25 fake adapter)."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence

from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import SttHints, SttInfo, Transcript

DEFAULT_SAMPLE_RATE = 16000


class SttScriptExhausted(RuntimeError):
    """Raised when a strict scripted STT runs out of transcripts."""


class ScriptedStt:
    """Return pre-recorded transcripts in order, without any model."""

    def __init__(
        self,
        transcripts: Sequence[str | Transcript],
        *,
        elapsed_ms: int = 0,
        clock: Clock | None = None,
        strict: bool = True,
    ) -> None:
        self._script = list(transcripts)
        self._elapsed_ms = elapsed_ms
        self._clock = clock
        self._strict = strict
        self._cursor = 0
        self.calls = 0
        self.hints_seen: list[SttHints | None] = []

    async def transcribe(self, pcm16_16k: bytes, *, hints: SttHints | None = None) -> Transcript:
        """Return the next scripted transcript."""
        self.calls += 1
        self.hints_seen.append(hints)
        if self._clock is not None and self._elapsed_ms > 0:
            await self._clock.sleep(self._elapsed_ms / 1000.0)
        if self._cursor >= len(self._script):
            if self._strict:
                raise SttScriptExhausted("scripted STT has no transcripts left")
            return Transcript(text="", elapsed_ms=self._elapsed_ms)
        step = self._script[self._cursor]
        self._cursor += 1
        if isinstance(step, Transcript):
            return step
        duration_ms = int(len(pcm16_16k) / 2 / DEFAULT_SAMPLE_RATE * 1000)
        return Transcript(
            text=step,
            duration_ms=duration_ms,
            elapsed_ms=self._elapsed_ms,
        )

    def describe(self) -> SttInfo:
        return SttInfo(provider="scripted", model="scripted", device="cpu", loaded=True)

    async def warmup(self) -> None:
        return None

    def transcribe_sync(self, pcm16_16k: bytes, *, hints: SttHints | None = None) -> Transcript:
        """Synchronous convenience wrapper for scripts and unit tests."""
        return asyncio.run(self.transcribe(pcm16_16k, hints=hints))

    def warmup_sync(self) -> None:
        asyncio.run(self.warmup())


__all__ = ["ScriptedStt", "SttScriptExhausted"]
