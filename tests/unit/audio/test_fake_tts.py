"""Deterministic fake TTS used by pacing, barge-in and contract tests (D10)."""

from __future__ import annotations

import numpy as np
import pytest

from clinic_voice_agent.adapters.audio.fake_tts import FakeTts
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from clinic_voice_agent.domain.models import VoiceSpec


def test_duration_and_sample_rate_follow_the_contract() -> None:
    tts = FakeTts()
    short = tts.synthesize_sync("hola")
    long = tts.synthesize_sync("esta es una frase bastante más larga que la anterior")
    assert short.sample_rate == 16000
    assert long.sample_rate == 16000
    assert len(short.pcm16) == int(0.4 * 16000) * 2
    assert (
        len(long.pcm16)
        == int(0.06 * len("esta es una frase bastante más larga que la anterior") * 16000) * 2
    )


def test_output_is_a_deterministic_non_silent_tone() -> None:
    tts = FakeTts()
    first = tts.synthesize_sync("hola")
    second = tts.synthesize_sync("hola")
    assert first.pcm16 == second.pcm16
    samples = np.frombuffer(first.pcm16, dtype=np.int16)
    assert np.max(np.abs(samples)) > 1000


def test_voice_override_does_not_change_the_fake_output() -> None:
    tts = FakeTts()
    default = tts.synthesize_sync("hola")
    override = tts.synthesize_sync("hola", voice=VoiceSpec(name="other"))
    assert default.pcm16 == override.pcm16


def test_delay_is_awaited_on_the_clock() -> None:
    clock = FakeClock(DEMO_NOW)
    tts = FakeTts(clock=clock, delay_ms=150)
    tts.synthesize_sync("hola")
    assert clock.monotonic() == pytest.approx(0.15)


def test_healthcheck_and_describe() -> None:
    tts = FakeTts()
    assert tts.healthcheck_sync().ok is True
    info = tts.describe()
    assert info.engine == "fake"
    assert tts.calls == 0


def test_empty_text_still_produces_the_minimum_duration() -> None:
    tts = FakeTts()
    assert len(tts.synthesize_sync("").pcm16) == int(0.4 * 16000) * 2
