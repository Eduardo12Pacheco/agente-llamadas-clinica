"""G.711 μ-law codec (S21, D10).

Reference implementation verified on 2026-11-22: ``encode(0) == 0xFF``,
``decode(0xFF) == 0`` and SNR ≈ 38 dB on a 440 Hz tone.
"""

from __future__ import annotations

import numpy as np

_MULAW_BIAS = 0x84
_MULAW_CLIP = 32635


def mulaw_encode(pcm: np.ndarray) -> bytes:
    """Encode int16 PCM samples to 8-bit μ-law bytes."""
    x = np.asarray(pcm).astype(np.int32)
    sign = x < 0
    magnitude = np.minimum(np.abs(x), _MULAW_CLIP) + _MULAW_BIAS
    exponent = np.clip(np.floor(np.log2(magnitude)).astype(np.int32) - 7, 0, 7)
    mantissa = (magnitude >> (exponent + 3)) & 0x0F
    return (
        (~((sign.astype(np.int32) << 7) | (exponent << 4) | mantissa) & 0xFF)
        .astype(np.uint8)
        .tobytes()
    )


def mulaw_decode(data: bytes) -> np.ndarray:
    """Decode 8-bit μ-law bytes to int16 PCM samples."""
    if not data:
        return np.zeros(0, dtype=np.int16)
    u = (~np.frombuffer(data, dtype=np.uint8) & 0xFF).astype(np.int32)
    sign = u & 0x80
    exponent = (u >> 4) & 7
    mantissa = u & 0x0F
    sample = (((mantissa << 3) + _MULAW_BIAS) << exponent) - _MULAW_BIAS
    return np.where(sign != 0, -sample, sample).astype(np.int16)


__all__ = ["mulaw_decode", "mulaw_encode"]
