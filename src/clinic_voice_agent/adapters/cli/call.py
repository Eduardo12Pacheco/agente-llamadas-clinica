"""``clinic-voice call``: WAV replay and local microphone voice sessions (T13)."""

from __future__ import annotations

import asyncio
import os
import tempfile
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any, cast

from rich.table import Table

from clinic_voice_agent.adapters.audio.devices import list_audio_devices
from clinic_voice_agent.adapters.audio.scripted_stt import ScriptedStt
from clinic_voice_agent.adapters.cli.chat import (
    DEFAULT_DEMO_LLM_SCRIPT,
    DEFAULT_DEMO_PATIENT,
    parse_script,
    placeholder_values,
)
from clinic_voice_agent.adapters.cli.render import console
from clinic_voice_agent.adapters.telephony.local_mic import (
    LocalMicTelephony,
    MicUnavailable,
)
from clinic_voice_agent.adapters.telephony.wav_file import WavFileTelephony
from clinic_voice_agent.application.agent import CallEvent, ClinicVoiceAgent
from clinic_voice_agent.application.voice.session import CallResult
from clinic_voice_agent.bootstrap import build_tts, build_vad, build_voice_components
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clock import DEMO_NOW, Clock, OffsetClock, SystemClock

DEMO_SCRIPT = "booking-demo.txt"
EXIT_ENVIRONMENT = 3
EXIT_USAGE = 2


@dataclass(frozen=True, slots=True)
class CallOptions:
    """Every ``call`` flag, resolved by the Typer command."""

    mic: bool = False
    wav: Path | None = None
    out: Path | None = None
    list_devices: bool = False
    no_barge_in: bool = False
    stt: str | None = None
    tts: str | None = None
    llm: str | None = None
    llm_script: Path | None = None
    input_device: str | None = None
    output_device: str | None = None
    max_seconds: int | None = None
    demo: bool = False
    stt_model: str | None = None


def resource_path(*parts: str) -> Path:
    return Path(str(files("clinic_voice_agent").joinpath("resources", *parts)))


def _demo_settings(options: CallOptions) -> tuple[Settings, bool]:
    cleanup = False
    configured = os.environ.get("CLINIC_HOME")
    if configured:
        home = Path(configured)
    else:
        home = Path(tempfile.mkdtemp(prefix="clinic-voice-call-demo-"))
        cleanup = True
    script = options.llm_script or resource_path("demo", DEFAULT_DEMO_LLM_SCRIPT)
    settings = Settings(
        home=home,
        demo=True,
        llm_provider="fake",
        llm_script=script,
        embed_provider="fake",
        stt_provider="fake",
        tts_engine="fake",
        synthetic_data=True,
        barge_in=not options.no_barge_in,
    )
    return settings, cleanup


def _settings(options: CallOptions) -> Settings:
    if options.demo:
        settings, _cleanup = _demo_settings(options)
        return settings
    overrides: dict[str, Any] = {"barge_in": not options.no_barge_in}
    if options.llm is not None:
        overrides["llm_provider"] = options.llm
    if options.llm_script is not None:
        overrides["llm_script"] = options.llm_script
    if options.stt is not None:
        overrides["stt_provider"] = (
            "faster-whisper" if options.stt == "faster-whisper" else options.stt
        )
    if options.stt_model is not None:
        overrides["stt_model"] = options.stt_model
    if options.tts is not None:
        overrides["tts_engine"] = "piper-http" if options.tts == "piper" else options.tts
    if options.max_seconds is not None:
        overrides["max_call_s"] = options.max_seconds
    return Settings(**overrides)


def _demo_stt(settings: Settings) -> ScriptedStt:
    script = parse_script(resource_path("demo", DEMO_SCRIPT))
    values = placeholder_values(settings, script.patient_id or DEFAULT_DEMO_PATIENT)
    lines = [line.format_map(values) for line in script.lines]
    return ScriptedStt(lines, strict=False)


def _render_event(event: CallEvent, output: Any) -> None:
    data = event.data
    if event.type == "transcript.turn":
        text = str(data.get("text", "") or "")
        if not text:
            return
        role = str(data.get("role", ""))
        label = "Paciente" if role == "caller" else "Agente"
        output.print(f"{label}: {text}")
    elif event.type == "tool.call":
        args = ", ".join(
            f"{key}={value}" for key, value in sorted((data.get("args") or {}).items())
        )
        output.print(
            f"[tool] {data.get('name', '')}({args}) -> {data.get('decision', 'allow')}",
            style="dim",
        )
    elif event.type == "policy.decision":
        output.print(
            f"[policy] {data.get('kind', '')} ({data.get('reason_code', '')})", style="dim"
        )
    elif event.type == "latency.turn":
        output.print(
            "[latency] "
            f"endpoint={data.get('endpoint_ms', 0)} stt={data.get('stt_ms', 0)} "
            f"llm_first={data.get('llm_first_token_ms', 0)} "
            f"llm_total={data.get('llm_total_ms', 0)} "
            f"tts={data.get('tts_first_chunk_ms', 0)} "
            f"first_audio={data.get('first_audio_ms', 0)}",
            style="dim",
        )


def _latency_table(result: CallResult) -> Table:
    table = Table(title="Latencia por etapa (ms)")
    table.add_column("Etapa", style="bold")
    table.add_column("p50", justify="right")
    table.add_column("p95", justify="right")
    table.add_column("media", justify="right")
    for stage, values in result.latency.items():
        table.add_row(
            stage,
            f"{values.get('p50', 0):.0f}",
            f"{values.get('p95', 0):.0f}",
            f"{values.get('mean', 0):.0f}",
        )
    return table


async def _run_session(
    settings: Settings,
    options: CallOptions,
    telephony: Any,
    clock: Clock,
) -> CallResult:
    agent = ClinicVoiceAgent.from_settings(settings)
    output = console()
    try:
        if options.demo:
            components = build_voice_components(
                settings,
                stt=_demo_stt(settings),
                tts=build_tts(settings),
                vad=build_vad(settings),
            )
        else:
            components = build_voice_components(settings)
        result = cast(
            CallResult,
            await agent.run_call(
                telephony,
                stt=components.stt,
                tts=components.tts,
                vad=components.vad,
                on_event=lambda event: _render_event(event, output),
            ),
        )
        output.print(_latency_table(result))
        output.print(
            f"Fin de la llamada: {result.end_reason} · turnos: {result.turns} · "
            f"duración: {result.duration_ms} ms"
        )
        return result
    finally:
        await agent.aclose()


def run_call_command(options: CallOptions) -> int:  # noqa: PLR0911 - one per CLI exit code
    """Execute one voice call and return the process exit code."""
    output = console()
    if options.list_devices:
        try:
            devices = list_audio_devices()
        except MicUnavailable as error:
            output.print(str(error), style="red")
            return EXIT_ENVIRONMENT
        table = Table(title="Dispositivos de audio")
        table.add_column("#", justify="right")
        table.add_column("Nombre")
        table.add_column("Entradas", justify="right")
        table.add_column("Salidas", justify="right")
        table.add_column("Predeterminado")
        for device in devices:
            table.add_row(
                str(device.index),
                device.name,
                str(device.input_channels),
                str(device.output_channels),
                "sí" if device.default else "",
            )
        output.print(table)
        return 0
    if options.mic and options.wav is not None:
        output.print("clinic-voice call: elija --mic o --wav, no ambos.", style="red")
        return EXIT_USAGE
    if not options.mic and options.wav is None:
        output.print("clinic-voice call: indique --wav FILE, --mic o --list-devices.", style="red")
        return EXIT_USAGE

    settings = _settings(options)
    clock: Clock = OffsetClock(DEMO_NOW) if settings.demo else SystemClock()
    if options.wav is not None:
        telephony: Any = WavFileTelephony(
            options.wav,
            options.out,
            clock=clock,
            caller_label=f"wav:{options.wav.name}",
        )
    else:
        try:
            telephony = LocalMicTelephony(
                options.input_device,
                options.output_device,
                clock=clock,
            )
        except MicUnavailable as error:  # pragma: no cover - constructed lazily
            output.print(str(error), style="red")
            return EXIT_ENVIRONMENT

    try:
        asyncio.run(_run_session(settings, options, telephony, clock))
    except KeyboardInterrupt:
        output.print("Llamada interrumpida.", style="yellow")
        return 130
    except MicUnavailable as error:
        output.print(str(error), style="red")
        return EXIT_ENVIRONMENT
    except (FileNotFoundError, ValueError) as error:
        output.print(f"clinic-voice call: {error}", style="red")
        return 1
    return 0


__all__ = ["CallOptions", "run_call_command"]
