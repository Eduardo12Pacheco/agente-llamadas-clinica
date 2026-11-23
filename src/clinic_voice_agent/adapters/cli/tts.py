"""``tts install|serve|say|status`` commands (T12, S26/D9)."""

from __future__ import annotations

import asyncio
import json
import subprocess
import wave
from pathlib import Path

import numpy as np

from clinic_voice_agent.adapters.audio.piper_http_tts import PiperHttpTts, TtsError
from clinic_voice_agent.adapters.audio.piper_sidecar import (
    NoInterpreter,
    SidecarManager,
    SidecarNotInstalled,
    SidecarStartError,
)
from clinic_voice_agent.adapters.cli.render import console
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.models import PcmAudio, VoiceSpec


def _manager(settings: Settings) -> SidecarManager:
    return SidecarManager(settings)


def tts_install_command(voice: str | None = None) -> int:
    """Install Piper into the private venv and download the configured voice."""
    settings = Settings()
    manager = _manager(settings)
    try:
        status = manager.install(voice=voice)
    except NoInterpreter as error:
        console().print(str(error), style="red")
        return 3
    except (subprocess.CalledProcessError, OSError) as error:
        console().print(f"Instalación de Piper fallida: {error}", style="red")
        return 1
    console().print(json.dumps(status, ensure_ascii=False))
    return 0


def tts_serve_command(voice: str | None = None) -> int:
    """Run the Piper HTTP sidecar in the foreground."""
    settings = Settings()
    manager = _manager(settings)
    try:
        info = manager.start(voice=voice)
    except SidecarNotInstalled as error:
        console().print(f"{error} Ejecute `clinic-voice tts install` primero.", style="red")
        return 3
    except SidecarStartError as error:
        console().print(str(error), style="red")
        return 1
    console().print(json.dumps(info, ensure_ascii=False))
    try:
        manager.wait()
    except KeyboardInterrupt:
        return 130
    finally:
        manager.stop()
    return 0


def tts_status_command() -> int:
    """Print the sidecar install/running/health state as JSON."""
    settings = Settings()
    console().print(json.dumps(_manager(settings).status(), ensure_ascii=False))
    return 0


def write_wav(path: Path, audio: PcmAudio) -> Path:
    """Write mono 16-bit PCM audio as a WAV file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(audio.sample_rate)
        handle.writeframes(audio.pcm16)
    return path


def tts_say_command(
    text: str,
    *,
    out: Path | None = None,
    voice: str | None = None,
    speaker_id: int | None = None,
) -> int:
    """Synthesize one sentence through the sidecar, write a WAV and optionally play it."""
    settings = Settings()
    adapter = PiperHttpTts(
        base_url=settings.tts_url,
        voice=voice or settings.tts_voice,
        speaker_id=speaker_id if speaker_id is not None else settings.tts_speaker_id,
        length_scale=settings.tts_length_scale,
    )
    spec = VoiceSpec(
        name=voice or settings.tts_voice,
        speaker_id=speaker_id if speaker_id is not None else settings.tts_speaker_id,
        length_scale=settings.tts_length_scale,
    )
    try:
        audio = asyncio.run(adapter.synthesize(text, voice=spec))
    except TtsError as error:
        console().print(
            f"{error}. Inicie el motor con `clinic-voice tts serve` o "
            "`docker compose --profile tts up tts`.",
            style="red",
        )
        return 3
    if out is not None:
        write_wav(out, audio)
        console().print(str(out))
        return 0
    try:
        import sounddevice  # noqa: PLC0415 - optional [mic] extra
    except ImportError:
        console().print(
            "sounddevice no está instalado; use --out FILE para guardar el audio.", style="red"
        )
        return 3
    samples = np.frombuffer(audio.pcm16, dtype=np.int16)
    sounddevice.play(samples, samplerate=audio.sample_rate)
    sounddevice.wait()
    return 0


__all__ = [
    "tts_install_command",
    "tts_say_command",
    "tts_serve_command",
    "tts_status_command",
    "write_wav",
]
