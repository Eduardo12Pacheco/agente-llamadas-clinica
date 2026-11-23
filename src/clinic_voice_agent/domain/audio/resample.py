"""Reference polyphase resampler and the streaming 2x upsampler (S21, D10).

The batch implementation is deliberately numpy-only and matches the algorithm
verified on the development machine (SNR 98-108 dB on 1 kHz sines).
"""

from __future__ import annotations

import math

import numpy as np

from clinic_voice_agent.domain.audio.pcm import float32_to_pcm16, pcm16_to_float32


def resample_poly(
    x: np.ndarray,
    up: int,
    down: int,
    *,
    taps_per_phase: int = 24,
    beta: float = 8.6,
) -> np.ndarray:
    """Resample a float signal by ``up / down`` with a Kaiser-windowed sinc."""
    if up <= 0 or down <= 0:
        raise ValueError("up and down must be positive")
    g = math.gcd(up, down)
    up //= g
    down //= g
    x = np.asarray(x, np.float32)
    if up == down or x.size == 0:
        return x.copy()
    maxud = max(up, down)
    half = (taps_per_phase * maxud) // 2
    n = np.arange(-half, half + 1, dtype=np.float64)
    fc = 0.5 / maxud
    h = (2 * fc * np.sinc(2 * fc * n) * np.kaiser(2 * half + 1, beta) * up).astype(np.float32)
    n_out = -(-x.size * up // down)
    c = np.arange(n_out, dtype=np.int64) * down
    j = (-(-(c - half) // up))[:, None] + np.arange((2 * half) // up + 1, dtype=np.int64)[None, :]
    h_idx = c[:, None] - j * up + half
    valid = (j >= 0) & (j < x.size) & (h_idx >= 0) & (h_idx <= 2 * half)
    result = (
        ((x[np.clip(j, 0, x.size - 1)] * h[np.clip(h_idx, 0, 2 * half)]) * valid)
        .sum(axis=1)
        .astype(np.float32)
    )
    return np.asarray(result, dtype=np.float32)


def resample_pcm16(pcm: bytes, src_rate: int, dst_rate: int) -> bytes:
    """Resample PCM16 bytes between sample rates, returning PCM16 bytes."""
    if src_rate <= 0 or dst_rate <= 0:
        raise ValueError("sample rates must be positive")
    if src_rate == dst_rate:
        return pcm
    g = math.gcd(src_rate, dst_rate)
    samples = pcm16_to_float32(pcm)
    return float32_to_pcm16(resample_poly(samples, dst_rate // g, src_rate // g))


def upsample2_stream(frame: np.ndarray, prev: float) -> tuple[np.ndarray, float]:
    """Double a signal by linear interpolation, carrying the previous sample.

    ``out[2k] = (prev_k + x[k]) / 2`` and ``out[2k + 1] = x[k]``; the returned
    value is the last input sample, to be passed as ``prev`` on the next chunk.
    """
    samples = np.asarray(frame, dtype=np.float32)
    if samples.size == 0:
        return samples.copy(), prev
    out = np.empty(samples.size * 2, dtype=np.float32)
    previous = np.empty_like(samples)
    previous[0] = prev
    previous[1:] = samples[:-1]
    out[0::2] = (previous + samples) / 2.0
    out[1::2] = samples
    return out, float(samples[-1])


__all__ = ["resample_pcm16", "resample_poly", "upsample2_stream"]
