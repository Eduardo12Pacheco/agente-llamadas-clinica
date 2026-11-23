"""``clinic-voice chat``: terminal conversation against the SDK (T10, S2/S3)."""

from __future__ import annotations

import asyncio
import os
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Any

from rich.prompt import Prompt

from clinic_voice_agent.adapters.cli.render import console, print_events
from clinic_voice_agent.adapters.persistence.db import make_engine, upgrade_to_head
from clinic_voice_agent.adapters.persistence.repositories import PatientRepository
from clinic_voice_agent.adapters.persistence.seed import seed_demo
from clinic_voice_agent.application.agent import AgentReply, ClinicVoiceAgent
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from clinic_voice_agent.domain.speech.datetime_es import birthdate_to_words
from clinic_voice_agent.domain.speech.numbers import cedula_to_words

DEFAULT_DEMO_PATIENT = "P0003"
DEFAULT_DEMO_SCRIPT = "booking-demo.txt"
DEFAULT_DEMO_LLM_SCRIPT = "booking-demo.llm.yaml"


@dataclass(frozen=True, slots=True)
class CallerScript:
    """One parsed caller script plus the patient used for placeholders."""

    lines: tuple[str, ...]
    patient_id: str


def resource_path(*parts: str) -> Path:
    """Resolve a bundled resource path in a source checkout or wheel."""
    return Path(str(files("clinic_voice_agent").joinpath("resources", *parts)))


def parse_script(path: Path) -> CallerScript:
    """Parse caller lines, comments and the ``# patient:`` header."""
    patient_id = DEFAULT_DEMO_PATIENT
    lines: list[str] = []
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            key, _, value = line.lstrip("#").partition(":")
            if key.strip().lower() == "patient" and value.strip():
                patient_id = value.strip()
            continue
        lines.append(line)
    if not lines:
        raise ValueError(f"script {path} has no caller lines")
    return CallerScript(lines=tuple(lines), patient_id=patient_id)


def placeholder_values(settings: Settings, patient_id: str) -> dict[str, str]:
    """Load the demo patient and build the script placeholders."""
    engine = make_engine(settings.data_dir)
    upgrade_to_head(settings.data_dir)
    seed_demo(engine, FakeClock(DEMO_NOW))
    patient = PatientRepository(engine).get(patient_id)
    if patient is None:
        raise ValueError(f"unknown demo patient {patient_id}")
    first_name = patient.full_name.split()[0]
    return {
        "patient_id": patient.id,
        "first_name": first_name,
        "cedula_digits": patient.cedula,
        "cedula_words": cedula_to_words(patient.cedula),
        "dob_digits": patient.birth_date.isoformat(),
        "dob_words": birthdate_to_words(patient.birth_date),
    }


def render_line(template: str, values: dict[str, str]) -> str:
    """Expand the documented placeholders; leave unknown braces untouched."""
    try:
        return template.format_map(values)
    except KeyError as error:
        raise ValueError(f"unknown script placeholder {{{error.args[0]}}}") from error


def resolve_settings(
    *,
    demo: bool,
    home: Path | None,
    llm: str | None,
    llm_script: Path | None,
) -> tuple[Settings, bool]:
    """Build the chat settings and report whether the temp home must be cleaned."""
    cleanup = False
    if demo:
        if home is None:
            configured = os.environ.get("CLINIC_HOME")
            if configured:
                home = Path(configured)
            else:
                home = Path(tempfile.mkdtemp(prefix="clinic-voice-demo-"))
                cleanup = True
        script = llm_script or resource_path("demo", DEFAULT_DEMO_LLM_SCRIPT)
        settings = Settings(
            home=home,
            demo=True,
            llm_provider="fake",
            llm_script=script,
            embed_provider="fake",
            synthetic_data=True,
        )
        engine = make_engine(settings.data_dir)
        upgrade_to_head(settings.data_dir)
        seed_demo(engine, FakeClock(DEMO_NOW))
        return settings, cleanup
    overrides: dict[str, Any] = {"home": home} if home is not None else {}
    if llm is not None:
        overrides["llm_provider"] = llm
    if llm_script is not None:
        overrides["llm_script"] = llm_script
    return Settings(**overrides), cleanup


async def _run_script(
    agent: ClinicVoiceAgent,
    call_id: str,
    lines: Iterator[str],
    values: dict[str, str],
) -> None:
    output = console()
    pending_approval: dict[str, Any] | None = None
    for raw in lines:
        line = render_line(raw, values)
        if line == "/quit":
            return
        if line.startswith("/approve"):
            if pending_approval is None:
                output.print("[operator] No hay aprobaciones pendientes.", style="dim")
                continue
            outcome = await agent.decide_approval(
                str(pending_approval["approval_id"]), approve=True, actor="chat"
            )
            output.print(f"[operator] aprobada: {outcome.status}", style="dim")
            _print_agent(output, outcome.spoken_text)
            pending_approval = None
            continue
        if line.startswith("/reject"):
            if pending_approval is None:
                output.print("[operator] No hay aprobaciones pendientes.", style="dim")
                continue
            reason = line.partition(" ")[2].strip() or "sin motivo"
            outcome = await agent.decide_approval(
                str(pending_approval["approval_id"]),
                approve=False,
                reason=reason,
                actor="chat",
            )
            output.print(f"[operator] rechazada: {reason}", style="dim")
            _print_agent(output, outcome.spoken_text)
            pending_approval = None
            continue
        if line.startswith("/dtmf"):
            digits = line.partition(" ")[2].strip()
            if not digits:
                output.print("Uso: /dtmf <dígitos>", style="dim")
                continue
            output.print(f"Paciente: {digits}", style="bold")
            reply = await agent.respond(call_id, digits, source="dtmf")
        else:
            output.print(f"Paciente: {line}", style="bold")
            reply = await agent.respond(call_id, line, source="speech")
        _print_reply(output, reply)
        pending_approval = dict(reply.pending_approval) if reply.pending_approval else None
        if reply.ended:
            return


def _print_reply(output: Any, reply: AgentReply) -> None:
    print_events(reply.events, output)
    if reply.pending_approval is not None:
        output.print("[aprobación] pendiente: escribe /approve o /reject <motivo>", style="yellow")
    _print_agent(output, reply.spoken_text or reply.text)


def _print_agent(output: Any, text: str) -> None:
    if text:
        output.print(f"Agente: {text}", style="green")


def run_chat(  # noqa: PLR0913 - CLI options map one-to-one
    *,
    demo: bool,
    script: Path | None,
    llm_script: Path | None,
    llm: str | None,
    call_id: str | None,
    channel: str,
    home: Path | None = None,
) -> int:
    """Execute the chat command; return the process exit code."""
    output = console()
    settings, cleanup = resolve_settings(demo=demo, home=home, llm=llm, llm_script=llm_script)
    try:
        if demo and script is None:
            script = resource_path("demo", DEFAULT_DEMO_SCRIPT)
        parsed = parse_script(script) if script is not None else None
        values = (
            placeholder_values(settings, parsed.patient_id)
            if parsed is not None
            else placeholder_values(settings, DEFAULT_DEMO_PATIENT)
        )

        async def conversation() -> None:
            agent = ClinicVoiceAgent.from_settings(settings)
            await agent.start()
            try:
                if call_id:
                    handle = agent.start_call_with_id(
                        call_id, channel=channel, caller_label="terminal"
                    )
                else:
                    handle = agent.start_call(channel=channel, caller_label="terminal")
                output.print(f"Agente: {handle.greeting}", style="green")
                if parsed is not None:
                    await _run_script(agent, handle.call_id, iter(parsed.lines), values)
                else:
                    await _interactive(agent, handle.call_id)
                await agent.end_call(handle.call_id, reason="hangup")
            finally:
                await agent.aclose()

        asyncio.run(conversation())
        return 0
    finally:
        if cleanup:
            import shutil  # noqa: PLC0415 - only for the temp demo home

            shutil.rmtree(settings.home, ignore_errors=True)


async def _interactive(agent: ClinicVoiceAgent, call_id: str) -> None:
    output = console()
    while True:
        try:
            line = await asyncio.to_thread(Prompt.ask, "Paciente")
        except (EOFError, KeyboardInterrupt):
            return
        if line.strip() in {"", "/quit"}:
            return
        reply = await agent.respond(call_id, line)
        _print_reply(output, reply)
        if reply.ended:
            return


__all__ = [
    "CallerScript",
    "parse_script",
    "placeholder_values",
    "resolve_settings",
    "run_chat",
]
