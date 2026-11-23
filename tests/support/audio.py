"""Synthetic audio helpers shared by the audio tests (D32)."""

from __future__ import annotations

import math

import numpy as np


def sine_float(
    frequency: float,
    sample_rate: int,
    seconds: float,
    *,
    amplitude: float = 0.5,
    phase: float = 0.0,
) -> np.ndarray:
    """Return a mono float32 sine wave."""
    count = round(sample_rate * seconds)
    t = np.arange(count, dtype=np.float64) / sample_rate
    return (amplitude * np.sin(2.0 * math.pi * frequency * t + phase)).astype(np.float32)


def sine_pcm16(
    frequency: float,
    sample_rate: int,
    seconds: float,
    *,
    amplitude: float = 0.5,
) -> bytes:
    """Return mono PCM16 little-endian bytes for a sine wave."""
    samples = sine_float(frequency, sample_rate, seconds, amplitude=amplitude)
    return (np.clip(samples, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes()


def silence_pcm16(sample_rate: int, seconds: float) -> bytes:
    """Return zeroed PCM16 bytes."""
    return bytes(int(sample_rate * seconds) * 2)


def noise_pcm16(
    sample_rate: int,
    seconds: float,
    *,
    amplitude: float = 0.05,
    seed: int = 20261122,
) -> bytes:
    """Return deterministic white noise as PCM16 bytes."""
    rng = np.random.default_rng(seed)
    count = round(sample_rate * seconds)
    samples = rng.uniform(-amplitude, amplitude, count).astype(np.float32)
    return (samples * 32767.0).astype(np.int16).tobytes()


def frame_bytes(sample_rate: int = 16000, ms: int = 20) -> int:
    """PCM16 byte length of one frame."""
    return int(sample_rate * ms / 1000) * 2


def snr_db(reference: np.ndarray, measured: np.ndarray) -> float:
    """Signal-to-noise ratio of a measured sine against a reference sine."""
    size = min(reference.size, measured.size)
    ref = reference[:size].astype(np.float64)
    out = measured[:size].astype(np.float64)
    signal = float(np.mean(ref**2))
    noise = float(np.mean((out - ref) ** 2))
    if noise <= 0.0:
        return math.inf
    return 10.0 * math.log10(signal / noise)


def sine_snr_db(
    pcm16: bytes,
    *,
    frequency: float,
    sample_rate: int,
    amplitude: float = 0.5,
    edge_samples: int = 80,
) -> float:
    """Fit a sine to ``pcm16`` and return the residual SNR in dB.

    Fitting amplitude and phase makes the metric insensitive to the group
    delay introduced by the polyphase interpolation filter (D10).
    """
    samples = np.frombuffer(pcm16, dtype=np.int16).astype(np.float64) / 32768.0
    if samples.size <= 2 * edge_samples:
        return -math.inf
    samples = samples[edge_samples:-edge_samples]
    t = np.arange(samples.size, dtype=np.float64) / sample_rate
    basis = np.column_stack(
        [
            np.sin(2.0 * math.pi * frequency * t),
            np.cos(2.0 * math.pi * frequency * t),
        ]
    )
    coefficients, *_ = np.linalg.lstsq(basis, samples, rcond=None)
    fitted = basis @ coefficients
    signal_power = float(np.sum(fitted**2))
    noise_power = float(np.sum((samples - fitted) ** 2))
    if noise_power <= 0.0:
        return math.inf
    del amplitude
    return 10.0 * math.log10(signal_power / noise_power)
