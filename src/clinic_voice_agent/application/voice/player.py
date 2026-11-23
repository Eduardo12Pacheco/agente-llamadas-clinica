"""Paced playback queue with barge-in cancellation (S24, S27, D11, T13).

The player owns the only task that hands agent audio to the telephony channel.
It resamples each synthesized sentence in batch to the wire rate, slices exact
20 ms frames and sends frame ``n`` at ``t0 + n * frame - lead`` so the channel
never receives more than the configured 100 ms of audio ahead of real time.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from clinic_voice_agent.application.ports import TelephonyPort
from clinic_voice_agent.domain.audio.pacing import PacedSchedule
from clinic_voice_agent.domain.audio.pcm import frame_size_bytes, split_frames
from clinic_voice_agent.domain.audio.resample import resample_pcm16
from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import PcmAudio

_STOP = object()


@dataclass(frozen=True, slots=True)
class PlaybackCut:
    """What had been spoken when playback was cancelled."""

    sentences_done: int
    partial_sentence: bool


@dataclass(frozen=True, slots=True)
class _Envelope:
    audio: PcmAudio
    sentence_idx: int


class Player:
    """Serialize sentence playback, pace frames and cancel on barge-in."""

    def __init__(  # noqa: PLR0913 - player tuning options
        self,
        telephony: TelephonyPort,
        clock: Clock,
        wire_rate: int,
        *,
        frame_ms: int = 20,
        lead_frames: int = 5,
        on_first_frame: Callable[[], None] | None = None,
        on_agent_frame: Callable[[bytes], None] | None = None,
        on_sentence_done: Callable[[int], None] | None = None,
    ) -> None:
        if frame_ms <= 0:
            raise ValueError("frame_ms must be positive")
        if lead_frames < 0:
            raise ValueError("lead_frames must not be negative")
        self._telephony = telephony
        self._clock = clock
        self._wire_rate = wire_rate
        self._frame_ms = frame_ms
        self._frame_s = frame_ms / 1000.0
        self._frame_bytes = frame_size_bytes(wire_rate, frame_ms)
        self._schedule = PacedSchedule(frame_ms=frame_ms, lead_frames=lead_frames)
        self._queue: asyncio.Queue[_Envelope | object] = asyncio.Queue()
        self._task: asyncio.Task[None] | None = None
        self._cancelled = False
        self._speaking = False
        self._sentences_done = 0
        self._current_partial = False
        self._frames_sent = 0
        self._last_end = 0.0
        self._on_first_frame = on_first_frame
        self._on_agent_frame = on_agent_frame
        self._on_sentence_done = on_sentence_done
        self._first_frame_reported = False

    @property
    def speaking(self) -> bool:
        """True while a sentence is being sent or the queue is not empty."""
        return self._speaking

    @property
    def frames_sent(self) -> int:
        """Total agent frames handed to the channel since construction."""
        return self._frames_sent

    @property
    def sentences_done(self) -> int:
        return self._sentences_done

    @property
    def wire_rate(self) -> int:
        return self._wire_rate

    async def start(self) -> None:
        """Start the playback task (idempotent)."""
        if self._task is None or self._task.done():
            self._cancelled = False
            self._task = asyncio.create_task(self._run(), name="voice-player")

    async def enqueue(self, audio: PcmAudio, sentence_idx: int = 0) -> None:
        """Queue one synthesized sentence for paced playback."""
        if not audio.pcm16:
            return
        if self._task is None or self._task.done():
            await self.start()
        self._cancelled = False
        self._speaking = True
        await self._queue.put(_Envelope(audio=audio, sentence_idx=sentence_idx))

    async def drain(self) -> None:
        """Return once the last queued frame's real-time end has passed."""
        while True:
            now = self._clock.monotonic()
            if self._last_end <= now and not self._speaking:
                return
            await self._clock.sleep(max(self._frame_s, self._last_end - now))

    async def cancel(self) -> PlaybackCut:
        """Stop within one frame, empty the queue and clear the far side."""
        cut = PlaybackCut(
            sentences_done=self._sentences_done,
            partial_sentence=self._current_partial,
        )
        self._cancelled = True
        if self._task is not None and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:  # pragma: no cover - race guard
                break
        self._speaking = False
        self._current_partial = False
        await self._telephony.clear_playback()
        return cut

    async def aclose(self) -> None:
        """Stop the playback task without touching the far side."""
        self._cancelled = True
        if self._task is not None and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        self._task = None
        self._speaking = False

    async def _run(self) -> None:
        try:
            while True:
                item = await self._queue.get()
                if item is _STOP:
                    return
                if self._cancelled:
                    continue
                assert isinstance(item, _Envelope)  # noqa: S101 - internal invariant
                await self._play(item)
        except asyncio.CancelledError:
            raise

    async def _play(self, item: _Envelope) -> None:
        samples = resample_pcm16(item.audio.pcm16, item.audio.sample_rate, self._wire_rate)
        frames = split_frames(samples, self._frame_bytes, pad=True)
        t0 = self._clock.monotonic()
        self._schedule.start(t0)
        self._current_partial = True
        for index, frame in enumerate(frames):
            if self._cancelled:
                break
            deadline = self._schedule.advance()
            now = self._clock.monotonic()
            if deadline > now:
                await self._clock.sleep(deadline - now)
            if self._cancelled:
                break
            await self._telephony.send_audio(frame)
            self._frames_sent += 1
            if self._on_agent_frame is not None:
                self._on_agent_frame(frame)
            if not self._first_frame_reported:
                self._first_frame_reported = True
                if self._on_first_frame is not None:
                    self._on_first_frame()
            self._last_end = max(self._last_end, t0 + (index + 1) * self._frame_s)
        if not self._cancelled:
            self._sentences_done += 1
            self._current_partial = False
            if self._on_sentence_done is not None:
                self._on_sentence_done(item.sentence_idx)
            if self._queue.empty():
                self._speaking = False


def stop_marker() -> Any:
    """Sentinel used by tests that drive the internal queue directly."""
    return _STOP


__all__ = ["PlaybackCut", "Player"]
