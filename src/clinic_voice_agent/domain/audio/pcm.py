"""PCM16 helpers for the audio pipeline (S21, D10).

The internal audio format is mono PCM16 little-endian at 16 000 Hz. These
helpers are pure numpy/stdlib so they can be used by domain code and tests.
"""

from __future__ import annotations

import math

import numpy as np

_INT16_SCALE = 32768.0
_INT16_MAX = 32767.0
_INT16_MIN = -32768.0
_SILENCE_DBFS = -120.0


def pcm16_to_float32(pcm: bytes | np.ndarray) -> np.ndarray:
    """Convert PCM16 little-endian samples to normalized float32 in [-1, 1]."""
    samples = pcm if isinstance(pcm, np.ndarray) else np.frombuffer(pcm, dtype=np.int16)
    return (samples.astype(np.float32) / _INT16_SCALE).astype(np.float32)


def float32_to_pcm16(samples: np.ndarray) -> bytes:
    """Convert normalized float32 samples to clipped PCM16 little-endian bytes.

    NaN becomes silence and infinities saturate, so the helper never raises for
    numeric input produced by a decoder or a resampler.
    """
    values = np.asarray(samples, dtype=np.float32)
    if values.size == 0:
        return b""
    values = np.nan_to_num(values, nan=0.0, posinf=1.0, neginf=-1.0)
    values = np.clip(values, -1.0, 1.0)
    scaled = np.rint(values.astype(np.float64) * _INT16_SCALE)
    return np.clip(scaled, _INT16_MIN, _INT16_MAX).astype(np.int16).tobytes()


def rms_dbfs(pcm: bytes | np.ndarray) -> float:
    """Return the RMS level of PCM16 audio in dBFS (silence floors at -120 dB)."""
    samples = pcm if isinstance(pcm, np.ndarray) else np.frombuffer(pcm, dtype=np.int16)
    if samples.size == 0:
        return _SILENCE_DBFS
    normalized = samples.astype(np.float64) / _INT16_SCALE
    rms = math.sqrt(float(np.mean(normalized**2)))
    if rms <= 0.0:
        return _SILENCE_DBFS
    return max(_SILENCE_DBFS, 20.0 * math.log10(rms))


def frame_size_bytes(sample_rate: int, ms: int = 20) -> int:
    """Return the byte length of one PCM16 frame of ``ms`` milliseconds."""
    if sample_rate <= 0:
        raise ValueError("sample_rate must be positive")
    if ms <= 0:
        raise ValueError("ms must be positive")
    return int(sample_rate * ms / 1000) * 2


def split_frames(pcm: bytes, size: int, pad: bool = True) -> list[bytes]:
    """Split PCM16 bytes into frames of exactly ``size`` bytes.

    The final partial frame is zero-padded when ``pad`` is true; otherwise it is
    dropped (and ``b"".join(split_frames(...))`` is a prefix of the input).
    """
    if size <= 0 or size % 2 != 0:
        raise ValueError("frame size must be a positive even number of bytes")
    frames = [pcm[start : start + size] for start in range(0, len(pcm), size)]
    if not frames:
        return []
    last = frames[-1]
    if len(last) < size:
        if pad:
            frames[-1] = last + bytes(size - len(last))
        else:
            frames.pop()
    return frames


__all__ = [
    "float32_to_pcm16",
    "frame_size_bytes",
    "pcm16_to_float32",
    "rms_dbfs",
    "split_frames",
]
