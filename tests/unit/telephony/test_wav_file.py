"""WavFileTelephony round trip and conversions (T13, S30)."""

from __future__ import annotations

import wave

import numpy as np
import pytest

from clinic_voice_agent.adapters.telephony.wav_file import (
    FRAME_BYTES,
    WavFileTelephony,
    read_wav_mono_16k,
    write_wav_16k,
)
from clinic_voice_agent.domain.clock import DEMO_NOW
from clinic_voice_agent.domain.models import AudioIn, HangupIn
from tests.support.clocks import VirtualClock


def _write_wav(path, *, rate: int, channels: int, seconds: float = 0.1) -> None:
    count = int(seconds * rate)
    t = np.arange(count, dtype=np.float64) / rate
    mono = (0.2 * np.sin(2 * np.pi * 440 * t) * 32767).astype("<i2")
    data = np.repeat(mono[:, None], channels, axis=1).reshape(-1)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(data.tobytes())


def test_read_wav_mixes_to_mono_and_resamples(tmp_path) -> None:
    path = tmp_path / "caller.wav"
    _write_wav(path, rate=8000, channels=2)
    pcm = read_wav_mono_16k(path)
    assert len(pcm) == int(0.1 * 16000) * 2


async def test_wav_telephony_replays_and_captures(tmp_path) -> None:
    caller = tmp_path / "caller.wav"
    out = tmp_path / "reply.wav"
    _write_wav(caller, rate=16000, channels=1)
    telephony = WavFileTelephony(caller, out, clock=VirtualClock(DEMO_NOW))
    info = await telephony.start()
    assert info.channel.value == "wav"
    events = []
    async for event in telephony.inbound():
        events.append(event)
        if isinstance(event, AudioIn) and len([e for e in events if isinstance(e, AudioIn)]) >= 2:
            telephony.notify_idle()
    frames = [e for e in events if isinstance(e, AudioIn)]
    assert frames
    assert all(len(frame.pcm16) == FRAME_BYTES for frame in frames)
    assert isinstance(events[-1], HangupIn)
    for frame in frames[:3]:
        await telephony.send_audio(frame.pcm16)
    await telephony.aclose()
    with wave.open(str(out), "rb") as handle:
        assert handle.getframerate() == 16000
        assert handle.getnchannels() == 1
        assert handle.getnframes() == 3 * FRAME_BYTES // 2
    assert await telephony.transfer("300") is False
    with pytest.raises(ValueError, match="frame"):
        await telephony.send_audio(b"\x00" * 10)


def test_write_wav_round_trip(tmp_path) -> None:
    out = tmp_path / "x.wav"
    write_wav_16k(out, [bytes(FRAME_BYTES)])
    with wave.open(str(out), "rb") as handle:
        assert handle.getframerate() == 16000
        assert handle.getnframes() == FRAME_BYTES // 2
