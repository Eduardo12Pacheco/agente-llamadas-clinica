"""Silero VAD ONNX adapter with a pinned, integrity-checked model (S22, D8)."""

from __future__ import annotations

import hashlib
from importlib.resources import files
from pathlib import Path

import numpy as np
import pytest

from clinic_voice_agent.adapters.audio.silero_vad import (
    MODEL_SHA256,
    MODEL_SIZE,
    ModelIntegrityError,
    SileroVad,
)
from tests.support.audio import noise_pcm16, silence_pcm16


def model_path() -> Path:
    return Path(str(files("clinic_voice_agent") / "resources/models/silero_vad.onnx"))


def test_bundled_model_matches_the_pinned_size_and_sha256() -> None:
    path = model_path()
    assert path.stat().st_size == MODEL_SIZE
    assert hashlib.sha256(path.read_bytes()).hexdigest() == MODEL_SHA256


def test_silence_returns_three_probabilities_below_0_2() -> None:
    vad = SileroVad(model_path())
    probabilities = vad.feed(np.zeros(1600, dtype=np.int16).tobytes())
    assert len(probabilities) == 3
    assert all(probability < 0.2 for probability in probabilities)


def test_low_level_noise_is_not_classified_as_speech() -> None:
    vad = SileroVad(model_path())
    probabilities = vad.feed(noise_pcm16(16000, 0.5, amplitude=0.001))
    assert probabilities
    assert all(probability < 0.2 for probability in probabilities)


def test_one_probability_per_completed_512_sample_window() -> None:
    vad = SileroVad(model_path())
    pcm = silence_pcm16(16000, 0.32)
    probabilities: list[float] = []
    for start in range(0, len(pcm), 640):
        probabilities.extend(vad.feed(pcm[start : start + 640]))
    assert len(probabilities) == 10


def test_feed_is_deterministic_after_reset() -> None:
    vad = SileroVad(model_path())
    pcm = silence_pcm16(16000, 0.32)
    first = vad.feed(pcm)
    vad.reset()
    second = vad.feed(pcm)
    assert first == second


def test_tampered_model_is_rejected(tmp_path: Path) -> None:
    tampered = tmp_path / "silero_vad.onnx"
    data = bytearray(model_path().read_bytes())
    data[len(data) // 2] ^= 0xFF
    tampered.write_bytes(data)
    with pytest.raises(ModelIntegrityError, match="SHA-256"):
        SileroVad(tampered)


def test_model_with_a_wrong_size_is_rejected(tmp_path: Path) -> None:
    truncated = tmp_path / "silero_vad.onnx"
    truncated.write_bytes(model_path().read_bytes()[:-1])
    with pytest.raises(ModelIntegrityError, match="size"):
        SileroVad(truncated)


def test_missing_model_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ModelIntegrityError, match="not found"):
        SileroVad(tmp_path / "missing.onnx")
