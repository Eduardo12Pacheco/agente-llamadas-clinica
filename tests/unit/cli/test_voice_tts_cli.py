"""CLI voice, stt and tts commands (T12, S2/S25/S26)."""

from __future__ import annotations

import json
import wave
from pathlib import Path
from typing import Any

from typer.testing import CliRunner

from clinic_voice_agent.adapters.cli import voice as voice_cli
from clinic_voice_agent.adapters.cli.main import app
from clinic_voice_agent.domain.models import PcmAudio, Transcript

RUNNER = CliRunner()


def _wav(path: Path, rate: int = 16000, seconds: float = 0.2) -> Path:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"\x00\x01" * int(rate * seconds))
    return path


def test_voice_list_shows_every_model_and_voice(tmp_path: Path) -> None:
    result = RUNNER.invoke(app, ["voice", "list"], env={"CLINIC_HOME": str(tmp_path / "home")})
    assert result.exit_code == 0, result.output
    for name in ("tiny", "base", "small", "medium", "large-v3-turbo"):
        assert name in result.output
    assert "es_ES-davefx-medium" in result.output
    assert "es_ES-sharvard-medium" in result.output


def test_voice_download_verifies_and_reports_the_path(tmp_path: Path, monkeypatch: Any) -> None:
    class _Store:
        def ensure(self, kind: str, name: str, progress: Any = None) -> Path:
            assert (kind, name) == ("stt", "tiny")
            if progress is not None:
                progress(1, 1)
            return tmp_path / "models" / "tiny"

    bundled = type("_Bundled", (), {"bundled": staticmethod(lambda home: _Store())})
    monkeypatch.setattr(voice_cli, "ModelStore", bundled)
    result = RUNNER.invoke(
        app, ["voice", "download", "stt", "tiny"], env={"CLINIC_HOME": str(tmp_path / "home")}
    )
    assert result.exit_code == 0, result.output
    assert "verificado" in result.output


def test_voice_download_rejects_an_unknown_kind(tmp_path: Path) -> None:
    result = RUNNER.invoke(
        app, ["voice", "download", "image", "x"], env={"CLINIC_HOME": str(tmp_path / "home")}
    )
    assert result.exit_code == 2


def test_stt_transcribe_reads_any_rate_wav(tmp_path: Path, monkeypatch: Any) -> None:
    fixture = _wav(tmp_path / "caller.wav", rate=8000)

    async def fake_transcribe(self: Any, pcm: bytes, *, hints: Any = None) -> Transcript:
        assert len(pcm) > 0
        return Transcript(text="Hola, Ceibo.", duration_ms=200, elapsed_ms=42)

    monkeypatch.setattr(
        "clinic_voice_agent.adapters.audio.faster_whisper_stt.FasterWhisperStt.transcribe",
        fake_transcribe,
    )
    result = RUNNER.invoke(
        app,
        ["stt", "transcribe", str(fixture), "--model", "tiny"],
        env={"CLINIC_HOME": str(tmp_path / "home")},
    )
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["text"] == "Hola, Ceibo."
    assert payload["stt_ms"] == 42
    assert payload["source_rate"] == 8000


def test_tts_say_writes_a_mono_16_bit_wav(tmp_path: Path, monkeypatch: Any) -> None:
    async def fake_synthesize(self: Any, text: str, *, voice: Any = None) -> PcmAudio:
        assert text == "Hola"
        return PcmAudio(pcm16=b"\x00\x01" * 500, sample_rate=22050)

    monkeypatch.setattr(
        "clinic_voice_agent.adapters.audio.piper_http_tts.PiperHttpTts.synthesize",
        fake_synthesize,
    )
    out = tmp_path / "reply.wav"
    result = RUNNER.invoke(
        app,
        ["tts", "say", "Hola", "--out", str(out)],
        env={"CLINIC_HOME": str(tmp_path / "home")},
    )
    assert result.exit_code == 0, result.output
    with wave.open(str(out), "rb") as handle:
        assert handle.getframerate() == 22050
        assert handle.getnchannels() == 1
        assert handle.getsampwidth() == 2
        assert handle.getnframes() == 500


def test_tts_status_prints_json(tmp_path: Path, monkeypatch: Any) -> None:
    monkeypatch.setattr(
        "clinic_voice_agent.adapters.cli.tts.SidecarManager.status",
        lambda self: {"installed": False, "running": False, "voice": "demo"},
    )
    result = RUNNER.invoke(app, ["tts", "status"], env={"CLINIC_HOME": str(tmp_path / "home")})
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["installed"] is False
