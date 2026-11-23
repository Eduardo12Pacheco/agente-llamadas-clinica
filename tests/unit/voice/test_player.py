"""Paced playback player: pacing, drain and barge-in cancellation (T13, S24/S27)."""

from __future__ import annotations

import asyncio

import numpy as np

from clinic_voice_agent.application.voice.player import Player
from clinic_voice_agent.domain.clock import DEMO_NOW
from clinic_voice_agent.domain.models import PcmAudio
from tests.support.clocks import VirtualClock
from tests.support.voice import ControlledTelephony


def _tone(seconds: float, *, rate: int = 16000) -> PcmAudio:
    count = int(seconds * rate)
    t = np.arange(count, dtype=np.float64) / rate
    samples = (0.2 * np.sin(2 * np.pi * 220 * t) * 32767).astype("<i2")
    return PcmAudio(pcm16=samples.tobytes(), sample_rate=rate)


async def test_player_sends_exactly_twenty_ms_frames_at_the_wire_rate() -> None:
    clock = VirtualClock(DEMO_NOW)
    telephony = ControlledTelephony()
    player = Player(telephony, clock, 16000)
    await player.start()
    try:
        await player.enqueue(_tone(0.1), 0)
        await clock.run_for(0.3)
        assert len(telephony.sent_frames) == 5
        assert all(len(frame) == 640 for frame in telephony.sent_frames)
        assert not player.speaking
        await player.drain()
    finally:
        await player.aclose()


async def test_player_resamples_to_the_wire_rate() -> None:
    clock = VirtualClock(DEMO_NOW)
    telephony = ControlledTelephony()
    player = Player(telephony, clock, 16000)
    await player.start()
    try:
        await player.enqueue(_tone(0.1, rate=22050), 0)
        await clock.run_for(0.3)
        assert telephony.sent_frames
        assert all(len(frame) == 640 for frame in telephony.sent_frames)
    finally:
        await player.aclose()


async def test_cancel_stops_within_one_frame_and_clears_the_channel() -> None:
    clock = VirtualClock(DEMO_NOW)
    telephony = ControlledTelephony()
    player = Player(telephony, clock, 16000)
    await player.start()
    try:
        await player.enqueue(_tone(2.0), 0)
        await clock.run_for(0.1)
        before = len(telephony.sent_frames)
        cut = await player.cancel()
        assert cut.sentences_done == 0
        assert cut.partial_sentence is True
        assert telephony.cleared == 1
        await clock.run_for(0.5)
        assert len(telephony.sent_frames) <= before + 1
        await player.enqueue(_tone(0.05), 1)
        await clock.run_for(0.2)
        assert len(telephony.sent_frames) > before
    finally:
        await player.aclose()


async def test_drain_waits_for_the_last_frame_to_finish() -> None:
    clock = VirtualClock(DEMO_NOW)
    telephony = ControlledTelephony()
    player = Player(telephony, clock, 16000)
    await player.start()
    try:
        await player.enqueue(_tone(0.2), 0)
        drain = asyncio.create_task(player.drain())
        await clock.run_for(0.4)
        await drain
        assert len(telephony.sent_frames) == 10
        assert clock.monotonic() >= 0.2
    finally:
        await player.aclose()


async def test_player_rejects_invalid_configuration() -> None:
    clock = VirtualClock(DEMO_NOW)
    telephony = ControlledTelephony()
    for kwargs in ({"frame_ms": 0}, {"lead_frames": -1}):
        try:
            Player(telephony, clock, 16000, **kwargs)  # type: ignore[arg-type]
        except ValueError:
            continue
        raise AssertionError(f"expected ValueError for {kwargs}")
