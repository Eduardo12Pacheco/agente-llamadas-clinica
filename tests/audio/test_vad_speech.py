"""Real Piper speech is detected by the bundled Silero VAD (T12, S22)."""

from __future__ import annotations

import wave
from importlib.resources import files
from pathlib import Path

import numpy as np
import pytest

from clinic_voice_agent.adapters.audio.silero_vad import SileroVad

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "audio" / "hola_ceibo.wav"


def _read_pcm16(path: Path) -> tuple[bytes, int]:
    with wave.open(str(path), "rb") as handle:
        assert handle.getnchannels() == 1
        assert handle.getsampwidth() == 2
        return handle.readframes(handle.getnframes()), handle.getframerate()


@pytest.mark.audio
def test_real_speech_yields_more_than_three_positive_windows() -> None:
    assert FIXTURE.is_file(), f"missing committed Piper fixture: {FIXTURE}"
    speech, rate = _read_pcm16(FIXTURE)
    assert rate == 16000

    vad = SileroVad(Path(str(files("clinic_voice_agent") / "resources/models/silero_vad.onnx")))
    # 100 ms of leading silence must not look like speech.
    probabilities = vad.feed(np.zeros(1600, dtype=np.int16).tobytes())
    probabilities += vad.feed(speech)

    assert len(probabilities) >= 6
    assert all(probability < 0.2 for probability in probabilities[:3])
    assert sum(probability > 0.5 for probability in probabilities) >= 3
