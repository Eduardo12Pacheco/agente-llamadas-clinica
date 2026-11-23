"""Real faster-whisper transcription of the committed Piper clip (T12, S25)."""

from __future__ import annotations

import sys
import wave
from pathlib import Path

import pytest

from clinic_voice_agent.adapters.audio.faster_whisper_stt import FasterWhisperStt
from clinic_voice_agent.adapters.audio.model_store import ModelStore
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.speech.asr_normalize import normalize_text

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "audio" / "hola_ceibo.wav"

pytestmark = [
    pytest.mark.audio,
    pytest.mark.network,
    pytest.mark.skipif(sys.platform != "linux", reason="audio suite runs on Linux CI"),
]


def _read_pcm16(path: Path) -> bytes:
    with wave.open(str(path), "rb") as handle:
        assert handle.getframerate() == 16000
        assert handle.getnchannels() == 1
        return handle.readframes(handle.getnframes())


async def test_tiny_model_transcribes_the_committed_piper_clip(tmp_path: Path) -> None:
    assert FIXTURE.is_file(), f"missing committed Piper fixture: {FIXTURE}"
    settings = Settings(
        home=tmp_path,
        stt_provider="faster-whisper",
        stt_model="tiny",
        stt_device="cpu",
        stt_compute="int8",
    )
    store = ModelStore.bundled(tmp_path)
    model_dir = store.ensure("stt", "tiny")
    adapter = FasterWhisperStt(settings, store)
    pcm = _read_pcm16(FIXTURE)

    transcript = await adapter.transcribe(pcm)

    assert transcript.elapsed_ms > 0
    assert "hola" in normalize_text(transcript.text).lower()
    assert model_dir.is_dir()
