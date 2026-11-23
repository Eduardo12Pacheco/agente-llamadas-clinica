"""Silero VAD v6.2.3 ONNX adapter (S22, D8).

The model is committed under ``resources/models`` and its size and SHA-256 are
pinned here; any mismatch raises :class:`ModelIntegrityError` before inference.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import onnxruntime as ort

MODEL_SHA256 = "1a153a22f4509e292a94e67d6f9b85e8deb25b4988682b7e174c65279d8788e3"
MODEL_SIZE = 2_327_524
WINDOW_SAMPLES = 512
CONTEXT_SAMPLES = 64


class ModelIntegrityError(RuntimeError):
    """The VAD model is missing or does not match the pinned SHA-256."""


class SileroVad:
    """Streaming Silero VAD v6.2.3; one probability per 512-sample window."""

    def __init__(self, model_path: str | Path) -> None:
        path = Path(model_path)
        if not path.is_file():
            raise ModelIntegrityError(f"VAD model not found: {path.name}")
        data = path.read_bytes()
        if len(data) != MODEL_SIZE:
            raise ModelIntegrityError(
                f"VAD model size mismatch for {path.name}: expected {MODEL_SIZE}, got {len(data)}"
            )
        digest = hashlib.sha256(data).hexdigest()
        if digest != MODEL_SHA256:
            raise ModelIntegrityError(
                f"VAD model SHA-256 mismatch for {path.name}: expected {MODEL_SHA256}, got {digest}"
            )
        options = ort.SessionOptions()
        options.inter_op_num_threads = 1
        options.intra_op_num_threads = 1
        self._session = ort.InferenceSession(
            str(path), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self.reset()

    def reset(self) -> None:
        """Clear the recurrent state, context and partial window buffer."""
        self._state = np.zeros((2, 1, 128), np.float32)
        self._context = np.zeros((1, CONTEXT_SAMPLES), np.float32)
        self._buffer = np.zeros(0, np.float32)

    def feed(self, pcm16_16k: bytes) -> list[float]:
        """Feed arbitrary PCM16 chunks and return completed-window probabilities."""
        samples = np.frombuffer(pcm16_16k, dtype=np.int16).astype(np.float32) / 32768.0
        if samples.size:
            self._buffer = np.concatenate([self._buffer, samples])
        probabilities: list[float] = []
        while self._buffer.size >= WINDOW_SAMPLES:
            window = self._buffer[:WINDOW_SAMPLES]
            self._buffer = self._buffer[WINDOW_SAMPLES:]
            model_input = np.concatenate([self._context, window[None, :]], axis=1)
            probability, self._state = self._session.run(
                None,
                {
                    "input": model_input,
                    "state": self._state,
                    "sr": np.array(16000, np.int64),
                },
            )
            self._context = model_input[:, -CONTEXT_SAMPLES:]
            probabilities.append(float(probability[0, 0]))
        return probabilities


__all__ = ["MODEL_SHA256", "MODEL_SIZE", "ModelIntegrityError", "SileroVad"]
