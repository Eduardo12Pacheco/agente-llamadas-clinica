"""faster-whisper adapter contract without loading a real model (T12, S25)."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pytest

import clinic_voice_agent.adapters.audio.faster_whisper_stt as module
from clinic_voice_agent.adapters.audio.faster_whisper_stt import (
    HOTWORDS,
    FasterWhisperStt,
    WhisperLoadError,
)
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.models import SttHints


@dataclass
class _Segment:
    text: str
    avg_logprob: float = -0.2
    no_speech_prob: float = 0.1


@dataclass
class _Info:
    duration: float = 1.0
    language: str = "es"


class _StubModel:
    def __init__(self, capture: dict[str, Any], segments: list[_Segment]) -> None:
        self.capture = capture
        self.segments = segments

    def transcribe(self, audio: np.ndarray, **kwargs: Any) -> tuple[Any, _Info]:
        self.capture["audio"] = audio
        self.capture["kwargs"] = kwargs
        return iter(self.segments), _Info()


class _Store:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.calls: list[tuple[str, str]] = []

    def ensure(self, kind: str, name: str, progress: Any = None) -> Path:
        del progress
        self.calls.append((kind, name))
        return self.directory


def _settings(tmp_path: Path, **overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "home": tmp_path,
        "stt_provider": "faster-whisper",
        "stt_model": "tiny",
        "stt_device": "cpu",
        "stt_compute": "int8",
        "stt_cpu_threads": 2,
    }
    values.update(overrides)
    return Settings(**values)


def _adapter(
    tmp_path: Path, segments: list[_Segment], **overrides: Any
) -> tuple[FasterWhisperStt, dict[str, Any], _Store]:
    capture: dict[str, Any] = {}
    store = _Store(tmp_path / "model")
    store.directory.mkdir(exist_ok=True)

    def factory(model_dir: str, device: str, compute: str, cpu_threads: int) -> _StubModel:
        capture["factory"] = (model_dir, device, compute, cpu_threads)
        return _StubModel(capture, segments)

    adapter = FasterWhisperStt(
        _settings(tmp_path, **overrides),
        store,
        model_factory=factory,  # type: ignore[arg-type]
    )
    return adapter, capture, store


def _pcm(seconds: float = 0.5) -> bytes:
    samples = np.zeros(int(16000 * seconds), dtype=np.int16)
    return samples.tobytes()


async def test_transcribe_passes_the_d7_arguments(tmp_path: Path) -> None:
    adapter, capture, store = _adapter(tmp_path, [_Segment("Hola, buenos días.")])

    transcript = await adapter.transcribe(_pcm(), hints=SttHints(hotwords=("endodoncia",)))

    assert transcript.text == "Hola, buenos días."
    assert transcript.duration_ms == 500
    assert transcript.elapsed_ms >= 0
    assert store.calls == [("stt", "tiny")]
    assert capture["factory"] == (str(store.directory), "cpu", "int8", 2)
    audio = capture["audio"]
    assert audio.dtype == np.float32
    assert audio.shape == (8000,)
    kwargs = capture["kwargs"]
    assert kwargs["language"] == "es"
    assert kwargs["task"] == "transcribe"
    assert kwargs["beam_size"] == 1
    assert kwargs["best_of"] == 1
    assert kwargs["temperature"] == 0.0
    assert kwargs["condition_on_previous_text"] is False
    assert kwargs["vad_filter"] is False
    assert kwargs["without_timestamps"] is True
    assert kwargs["no_speech_threshold"] == 0.6
    assert kwargs["log_prob_threshold"] == -1.0
    assert kwargs["compression_ratio_threshold"] == 2.4
    assert "Clínica Dental Ceibo" in kwargs["hotwords"]
    assert "endodoncia" in kwargs["hotwords"]


async def test_hotwords_constant_and_cpu_defaults(tmp_path: Path) -> None:
    assert "Urdesa" in HOTWORDS
    assert "cédula" in HOTWORDS
    adapter, capture, _ = _adapter(tmp_path, [])
    await adapter.warmup()
    assert capture["factory"][1:] == ("cpu", "int8", 2)


async def test_auto_device_prefers_cuda_when_available(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_cuda_device_count", lambda: 1)
    adapter, capture, _ = _adapter(
        tmp_path, [_Segment("hola")], stt_device="auto", stt_compute="auto"
    )
    await adapter.transcribe(_pcm(0.1))
    assert capture["factory"][1:] == ("cuda", "float16", 2)


async def test_explicit_device_and_compute_win(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_cuda_device_count", lambda: 0)
    adapter, capture, _ = _adapter(
        tmp_path, [_Segment("hola")], stt_device="cuda", stt_compute="float32"
    )
    await adapter.transcribe(_pcm(0.1))
    assert capture["factory"][1:] == ("cuda", "float32", 2)


async def test_hallucinations_become_an_empty_transcript(tmp_path: Path) -> None:
    adapter, _, _ = _adapter(
        tmp_path, [_Segment("Gracias por ver el video", avg_logprob=-0.1, no_speech_prob=0.1)]
    )
    assert (await adapter.transcribe(_pcm())).text == ""

    low_confidence, _, _ = _adapter(
        tmp_path, [_Segment("algo", avg_logprob=-1.5, no_speech_prob=0.9)]
    )
    assert (await low_confidence.transcribe(_pcm())).text == ""


async def test_segments_are_joined_and_confidence_aggregated(tmp_path: Path) -> None:
    adapter, _, _ = _adapter(
        tmp_path,
        [
            _Segment("Hola, ", avg_logprob=-0.2, no_speech_prob=0.1),
            _Segment("Ceibo.", avg_logprob=-0.4, no_speech_prob=0.2),
        ],
    )
    transcript = await adapter.transcribe(_pcm())
    assert transcript.text == "Hola, Ceibo."
    assert transcript.avg_logprob == pytest.approx(-0.3)
    assert transcript.no_speech_prob == pytest.approx(0.2)


async def test_describe_reports_loaded_state(tmp_path: Path) -> None:
    adapter, _, _ = _adapter(tmp_path, [_Segment("hola")])
    assert adapter.describe().loaded is False
    await adapter.transcribe(_pcm())
    info = adapter.describe()
    assert info.loaded is True
    assert info.model == "tiny"
    assert info.device == "cpu"
    assert info.compute == "int8"


async def test_semaphore_serializes_transcriptions(tmp_path: Path) -> None:
    adapter, capture, _ = _adapter(tmp_path, [_Segment("hola")])

    async def slow(_: bytes) -> str:
        await adapter.transcribe(_pcm(0.1))
        return "done"

    start = time.monotonic()
    results = await asyncio.gather(slow(b""), slow(b""))
    assert results == ["done", "done"]
    assert time.monotonic() - start < 2.0
    assert "audio" in capture


def test_missing_faster_whisper_dependency_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    adapter = FasterWhisperStt(_settings(tmp_path), _Store(tmp_path))  # type: ignore[arg-type]
    monkeypatch.setattr(
        "builtins.__import__",
        lambda name, *args, **kwargs: (_ for _ in ()).throw(ImportError("no module")),
    )
    with pytest.raises(WhisperLoadError):
        adapter._load_model()


async def test_decode_time_cuda_error_falls_back_to_cpu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(module, "_cuda_device_count", lambda: 1)

    calls = {"n": 0}

    class _FailsOnce:
        def transcribe(self, audio: np.ndarray, **kwargs: Any) -> tuple[Any, _Info]:
            del audio, kwargs
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("Library libcublas.so.12 is not found or cannot be loaded")
            return iter([_Segment("Hola, Ceibo.")]), _Info()

    capture: dict[str, Any] = {}
    devices: list[str] = []

    def factory(model_dir: str, device: str, compute: str, cpu_threads: int) -> _FailsOnce:
        del model_dir, compute, cpu_threads
        devices.append(device)
        return _FailsOnce()

    store = _Store(tmp_path / "model")
    store.directory.mkdir()
    adapter = FasterWhisperStt(
        _settings(tmp_path, stt_device="auto", stt_compute="auto"),
        store,  # type: ignore[arg-type]
        model_factory=factory,
    )

    transcript = await adapter.transcribe(_pcm(0.1))

    assert transcript.text == "Hola, Ceibo."
    assert devices == ["cuda", "cpu"]
    assert adapter.describe().device == "cpu"
    assert adapter.describe().compute == "int8"
    assert capture == {}
