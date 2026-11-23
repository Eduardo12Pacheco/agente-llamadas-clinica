"""Polyphase resampler and streaming 2x upsampler (S21, D10)."""

from __future__ import annotations

import numpy as np
import pytest

from clinic_voice_agent.domain.audio.pcm import pcm16_to_float32
from clinic_voice_agent.domain.audio.resample import (
    resample_pcm16,
    resample_poly,
    upsample2_stream,
)
from tests.support.audio import sine_pcm16, sine_snr_db


@pytest.mark.parametrize(
    ("src", "dst"),
    [(8000, 16000), (16000, 8000), (22050, 16000), (16000, 24000)],
)
def test_resample_preserves_a_1khz_sine_with_snr_above_60_db(src: int, dst: int) -> None:
    pcm = sine_pcm16(1000, src, 1.0, amplitude=0.5)
    out = resample_pcm16(pcm, src, dst)
    snr = sine_snr_db(out, frequency=1000, sample_rate=dst)
    assert snr >= 60.0, f"SNR {snr:.1f} dB for {src}->{dst}"


def test_downsample_rejects_content_above_the_new_nyquist() -> None:
    pcm = sine_pcm16(5000, 16000, 0.5, amplitude=0.5)
    out = resample_pcm16(pcm, 16000, 8000)
    samples = pcm16_to_float32(out)
    rms = float(np.sqrt(np.mean(samples**2)))
    assert rms < 0.01


def test_resample_empty_input_returns_empty() -> None:
    assert resample_pcm16(b"", 8000, 16000) == b""
    assert resample_poly(np.array([], dtype=np.float32), 2, 1).size == 0


def test_resample_identity_returns_a_copy() -> None:
    samples = np.array([0.0, 0.5, -0.5], dtype=np.float32)
    out = resample_poly(samples, 4, 4)
    assert np.array_equal(out, samples)
    assert out is not samples


def test_upsample2_stream_produces_exactly_twice_the_samples() -> None:
    samples = np.array([0.25, 0.5, -0.25, 1.0], dtype=np.float32)
    out, previous = upsample2_stream(samples, 0.0)
    assert out.size == samples.size * 2
    assert out.dtype == np.float32
    assert out[1::2].tolist() == samples.tolist()
    assert out[0::2].tolist() == pytest.approx([0.125, 0.375, 0.125, 0.375])
    assert previous == pytest.approx(1.0)


def test_upsample2_stream_carries_the_last_sample_between_chunks() -> None:
    first, previous = upsample2_stream(np.array([0.2, 0.4], dtype=np.float32), 0.0)
    second, previous = upsample2_stream(np.array([0.6], dtype=np.float32), previous)
    assert first.tolist() == pytest.approx([0.1, 0.2, 0.3, 0.4])
    assert second.tolist() == pytest.approx([0.5, 0.6])
    assert previous == pytest.approx(0.6)


def test_upsample2_stream_matches_the_batch_linear_interpolation() -> None:
    rng = np.random.default_rng(20261122)
    samples = rng.uniform(-0.8, 0.8, 101).astype(np.float32)
    expected = np.empty(samples.size * 2, dtype=np.float32)
    expected[0::2] = np.concatenate(([0.0], samples[:-1])) / 2 + samples / 2
    expected[1::2] = samples
    chunked: list[np.ndarray] = []
    previous = 0.0
    for start in range(0, samples.size, 17):
        chunk, previous = upsample2_stream(samples[start : start + 17], previous)
        chunked.append(chunk)
    assert np.array_equal(np.concatenate(chunked), expected)


def test_upsample2_stream_empty_chunk_keeps_previous() -> None:
    out, previous = upsample2_stream(np.array([], dtype=np.float32), 0.75)
    assert out.size == 0
    assert previous == 0.75


def test_resample_rejects_invalid_rates_and_ratios() -> None:
    with pytest.raises(ValueError, match="positive"):
        resample_poly(np.zeros(4, dtype=np.float32), 0, 1)
    with pytest.raises(ValueError, match="sample rates"):
        resample_pcm16(b"", 0, 16000)
    pcm = b"\x00\x01" * 10
    assert resample_pcm16(pcm, 16000, 16000) is pcm
