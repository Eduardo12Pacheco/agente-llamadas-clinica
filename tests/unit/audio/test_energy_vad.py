"""Energy VAD fallback used when the ONNX model cannot load (D8)."""

from __future__ import annotations

import numpy as np

from clinic_voice_agent.adapters.audio.energy_vad import EnergyVad
from tests.support.audio import noise_pcm16, silence_pcm16, sine_pcm16


def window_pcm(samples: int) -> bytes:
    return bytes(samples * 2)


def test_silence_stays_quiet() -> None:
    vad = EnergyVad()
    probabilities = vad.feed(silence_pcm16(16000, 0.32))
    assert len(probabilities) == 10
    assert all(probability < 0.2 for probability in probabilities)


def test_a_loud_tone_saturates_the_probability() -> None:
    vad = EnergyVad()
    probabilities = vad.feed(sine_pcm16(1000, 16000, 0.32, amplitude=0.8))
    assert len(probabilities) == 10
    assert probabilities[-1] > 0.9


def test_low_level_noise_is_not_speech() -> None:
    vad = EnergyVad()
    probabilities = vad.feed(noise_pcm16(16000, 0.32, amplitude=0.001))
    assert all(probability < 0.2 for probability in probabilities)


def test_probability_is_clipped_to_unit_interval() -> None:
    vad = EnergyVad()
    probabilities = vad.feed(sine_pcm16(440, 16000, 0.064, amplitude=1.0))
    assert all(0.0 <= probability <= 1.0 for probability in probabilities)


def test_partial_windows_are_buffered_across_chunks() -> None:
    chunked = EnergyVad()
    single = EnergyVad()
    pcm = sine_pcm16(440, 16000, 0.1, amplitude=0.5)
    chunked_probabilities = chunked.feed(pcm[:700]) + chunked.feed(pcm[700:])
    single_probabilities = single.feed(pcm)
    assert np.allclose(chunked_probabilities, single_probabilities, atol=1e-6)


def test_reset_clears_partial_windows_and_floor() -> None:
    vad = EnergyVad()
    vad.feed(sine_pcm16(440, 16000, 0.2, amplitude=0.8))
    vad.reset()
    assert vad.buffered_samples == 0
    assert vad.floor_db == -60.0
    assert vad.feed(window_pcm(512)) == [0.0]


def test_floor_rises_slowly_after_a_loud_passage() -> None:
    vad = EnergyVad()
    vad.feed(sine_pcm16(440, 16000, 0.1, amplitude=0.8))
    floor_after_tone = vad.floor_db
    assert floor_after_tone > -60.0
    vad.feed(silence_pcm16(16000, 0.1))
    assert vad.floor_db == -120.0
