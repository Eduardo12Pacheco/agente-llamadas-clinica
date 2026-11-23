"""``voice list|download`` and ``stt transcribe`` commands (T12)."""

from __future__ import annotations

import asyncio
import json
import wave
from pathlib import Path
from typing import Any

import numpy as np

from clinic_voice_agent.adapters.audio.faster_whisper_stt import FasterWhisperStt
from clinic_voice_agent.adapters.audio.model_store import (
    ModelDownloadError,
    ModelIntegrityError,
    ModelKind,
    ModelStore,
    human_size,
)
from clinic_voice_agent.adapters.cli.render import console
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.audio.resample import resample_pcm16

PCM16_BYTES = 2
SPEECH_SAMPLE_RATE = 16000
MODEL_KINDS = frozenset({"stt", "voice"})


def _table(title: str, columns: list[str]) -> Any:
    from rich.table import Table  # noqa: PLC0415 - keeps CLI import light

    table = Table(title=title)
    for index, column in enumerate(columns):
        table.add_column(column, style="bold" if index == 0 else None)
    return table


def voice_list_command() -> int:
    """Print every pinned model and voice with its verification state."""
    settings = Settings()
    store = ModelStore.bundled(settings.home)
    output = console()
    table = _table("Modelos y voces", ["Tipo", "Nombre", "Tamaño", "Licencia", "Verificado"])
    for name, model in store.stt_models.items():
        table.add_row(
            "STT",
            name,
            human_size(model.total_size),
            model.license,
            "sí" if store.verify("stt", name) else "no",
        )
    for name, voice in store.voices.items():
        table.add_row(
            "Voz",
            name,
            human_size(voice.total_size),
            voice.license,
            "sí" if store.verify("voice", name) else "no",
        )
    output.print(table)
    return 0


def voice_download_command(kind: str, name: str) -> int:
    """Download one pinned STT model or voice with a progress bar and SHA check."""
    if kind not in MODEL_KINDS:
        console().print("Tipo inválido: use `stt` o `voice`.", style="red")
        return 2
    model_kind: ModelKind = "stt" if kind == "stt" else "voice"
    settings = Settings()
    store = ModelStore.bundled(settings.home)
    try:
        with _progress_bar() as progress:
            task = progress.add_task(f"Descargando {name}", total=None)

            def update(done: int, total: int) -> None:
                progress.update(task, completed=done, total=total)

            path = store.ensure(model_kind, name, progress=update)
    except KeyError:
        console().print(f"No existe {kind} {name!r}. Consulte `clinic-voice voice list`.")
        return 2
    except (ModelIntegrityError, ModelDownloadError) as error:
        console().print(f"Descarga fallida: {error}", style="red")
        return 3
    console().print(f"{name} verificado en {path}")
    return 0


class _progress_bar:
    """Tiny context manager around Rich's Progress (or a no-op fallback)."""

    def __enter__(self) -> Any:
        from rich.progress import Progress, SpinnerColumn, TimeElapsedColumn  # noqa: PLC0415

        self._progress = Progress(
            SpinnerColumn(), *Progress.get_default_columns(), TimeElapsedColumn()
        )
        self._progress.start()
        return self._progress

    def __exit__(self, *exc: object) -> None:
        self._progress.stop()


def read_wav_pcm16_16k(path: Path) -> tuple[bytes, int]:
    """Read any mono/stereo WAV and return its PCM16 16 kHz mono payload."""
    with wave.open(str(path), "rb") as handle:
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        rate = handle.getframerate()
        frames = handle.readframes(handle.getnframes())
    if width != PCM16_BYTES:
        raise ValueError(f"{path.name}: only 16-bit PCM WAV files are supported")
    samples = np.frombuffer(frames, dtype=np.int16)
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1).astype(np.int16)
    pcm = samples.tobytes()
    if rate != SPEECH_SAMPLE_RATE:
        pcm = resample_pcm16(pcm, rate, SPEECH_SAMPLE_RATE)
    return pcm, rate


def stt_transcribe_command(file: Path, model: str | None) -> int:
    """Transcribe a WAV file with faster-whisper and print text plus timings."""
    settings = Settings()
    if model is not None:
        settings = settings.model_copy(update={"stt_model": model})
    try:
        pcm, source_rate = read_wav_pcm16_16k(file)
    except (OSError, ValueError, wave.Error) as error:
        console().print(f"No se pudo leer {file}: {error}", style="red")
        return 3
    store = ModelStore.bundled(settings.home)
    adapter = FasterWhisperStt(settings, store)
    try:
        transcript = asyncio.run(adapter.transcribe(pcm))
    except Exception as error:
        console().print(f"Transcripción fallida: {error}", style="red")
        return 1
    duration_ms = transcript.duration_ms or 1
    rtf = transcript.elapsed_ms / duration_ms
    payload = {
        "text": transcript.text,
        "stt_ms": transcript.elapsed_ms,
        "duration_ms": transcript.duration_ms,
        "rtf": round(rtf, 3),
        "model": settings.stt_model,
        "source_rate": source_rate,
    }
    console().print(json.dumps(payload, ensure_ascii=False))
    return 0


__all__ = [
    "read_wav_pcm16_16k",
    "stt_transcribe_command",
    "voice_download_command",
    "voice_list_command",
]
