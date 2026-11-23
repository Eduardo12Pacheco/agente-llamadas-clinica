"""Energy VAD fallback with an adaptive noise floor (D8).

Used when the Silero ONNX model cannot load and by tests that need no model.
Each completed 512-sample window yields a speech probability in [0, 1].
"""

from __future__ import annotations

import math
from collections import deque

import numpy as np

WINDOW_SAMPLES = 512
WINDOW_MS = 32
FLOOR_HISTORY_WINDOWS = math.ceil(2000 / WINDOW_MS)
FLOOR_ATTACK_DB_PER_WINDOW = 0.1
INITIAL_FLOOR_DB = -60.0
SILENCE_DB = -120.0


class EnergyVad:
    """RMS-based VAD implementing the ``VadPort`` contract."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._buffer = np.zeros(0, dtype=np.float32)
        self._recent_db: deque[float] = deque(maxlen=FLOOR_HISTORY_WINDOWS)
        self._floor_db = INITIAL_FLOOR_DB

    @property
    def floor_db(self) -> float:
        return self._floor_db

    @property
    def buffered_samples(self) -> int:
        return int(self._buffer.size)

    def feed(self, pcm16_16k: bytes) -> list[float]:
        """Return one probability per completed 512-sample window."""
        samples = np.frombuffer(pcm16_16k, dtype=np.int16).astype(np.float32) / 32768.0
        if samples.size:
            self._buffer = np.concatenate([self._buffer, samples])
        probabilities: list[float] = []
        while self._buffer.size >= WINDOW_SAMPLES:
            window = self._buffer[:WINDOW_SAMPLES]
            self._buffer = self._buffer[WINDOW_SAMPLES:]
            probabilities.append(self._probability(window))
        return probabilities

    def _probability(self, window: np.ndarray) -> float:
        rms = math.sqrt(float(np.mean(window.astype(np.float64) ** 2)))
        level_db = SILENCE_DB if rms <= 0.0 else max(SILENCE_DB, 20.0 * math.log10(rms))
        self._recent_db.append(level_db)
        target = min(self._recent_db)
        if target < self._floor_db:
            self._floor_db = target
        else:
            self._floor_db = min(target, self._floor_db + FLOOR_ATTACK_DB_PER_WINDOW)
        probability = (level_db - self._floor_db - 6.0) / 12.0
        return float(np.clip(probability, 0.0, 1.0))


__all__ = ["EnergyVad"]
