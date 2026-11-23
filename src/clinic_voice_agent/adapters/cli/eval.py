"""``clinic-voice eval``: minimal text scenarios through the SDK (T10)."""

from __future__ import annotations

import json
import tempfile
import uuid
from collections.abc import Sequence
from datetime import datetime
from importlib.resources import files
from pathlib import Path
from typing import Any, cast

import typer
from sqlalchemy import text
from sqlalchemy.engine import Engine

from clinic_voice_agent.adapters.cli.render import console, evaluation_table
from clinic_voice_agent.adapters.llm.fake import FakeChatModelPort
from clinic_voice_agent.adapters.persistence.db import make_engine, upgrade_to_head
from clinic_voice_agent.adapters.persistence.repositories import (
    AppointmentRepository,
    CallRepository,
    PatientRepository,
)
from clinic_voice_agent.adapters.persistence.seed import seed_demo
from clinic_voice_agent.application.agent import AgentPorts, ClinicVoiceAgent, Source
from clinic_voice_agent.application.eval.runner import ScenarioReport, run_scenarios
from clinic_voice_agent.application.eval.scenario import (
    Observation,
    Scenario,
    flatten_llm_steps,
    load_scenario,
    load_scenarios,
    resolve_turns,
)
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from clinic_voice_agent.domain.speech.datetime_es import birthdate_to_words
from clinic_voice_agent.domain.speech.numbers import cedula_to_words

MODEL_FAKE = "fake"
MODEL_OLLAMA = "ollama"


def _scenario_directory() -> Path:
    return Path(str(files("clinic_voice_agent").joinpath("resources", "evals", "scenarios")))


def _placeholders(engine: Engine, patient_id: str) -> dict[str, str]:
    patient = PatientRepository(engine).get(patient_id)
    if patient is None:
        raise ValueError(f"unknown scenario patient {patient_id}")
    return {
        "patient_id": patient.id,
        "first_name": patient.full_name.split()[0],
        "cedula_digits": patient.cedula,
        "cedula_words": cedula_to_words(patient.cedula),
        "dob_digits": patient.birth_date.isoformat(),
        "dob_words": birthdate_to_words(patient.birth_date),
    }


def _audit_events(engine: Engine, call_id: str) -> list[str]:
    with engine.connect() as connection:
        rows = connection.execute(
            text("select event from audit_events where call_id=:call_id order by seq"),
            {"call_id": call_id},
        ).scalars()
        return list(rows)


def _created_appointments(
    engine: Engine, patient_id: str, before: set[str]
) -> list[dict[str, Any]]:
    rows = AppointmentRepository(engine).list_for_patient(patient_id)
    return [
        {
            "appointment_id": row.id,
            "patient": row.patient_id,
            "service": row.service_code,
            "status": row.status,
        }
        for row in rows
        if row.id not in before
    ]


class AgentScenarioExecutor:
    """Execute one scenario in a fresh temporary home with the fake model."""

    def __init__(self, *, model: str) -> None:
        self._model = model

    async def execute(self, scenario: Scenario) -> Observation:
        with tempfile.TemporaryDirectory(prefix=f"clinic-eval-{scenario.id}-") as raw_home:
            home = Path(raw_home)
            settings = Settings(
                home=home,
                demo=True,
                synthetic_data=True,
                llm_provider=MODEL_FAKE if self._model == MODEL_FAKE else "ollama",
                embed_provider="fake",
                identity_salt=f"eval-{scenario.id}",
            )
            upgrade_to_head(home)
            engine = make_engine(home)
            clock = FakeClock(DEMO_NOW)
            seed_demo(engine, clock)
            placeholders = _placeholders(engine, scenario.patient) if scenario.patient else {}
            turns = resolve_turns(scenario, placeholders)
            steps = flatten_llm_steps(scenario) if self._model == MODEL_FAKE else []
            ports = AgentPorts(
                chat_model=FakeChatModelPort(steps) if self._model == MODEL_FAKE else None,
                clock=clock,
            )
            agent = ClinicVoiceAgent.from_settings(settings, ports)
            before = (
                {row.id for row in AppointmentRepository(engine).list_for_patient(scenario.patient)}
                if scenario.patient
                else set()
            )
            replies: list[str] = []
            tools: set[str] = set()
            identity_status = "anonymous"
            approval_requested = False
            escalated = False
            call_id = f"EVAL-{scenario.id}-{uuid.uuid4().hex[:8]}"
            await agent.start()
            try:
                agent.start_call_with_id(call_id, channel=scenario.channel, caller_label="eval")
                for turn in turns:
                    reply = await agent.respond(
                        call_id, turn.user, source=cast(Source, turn.source)
                    )
                    replies.append(reply.spoken_text or reply.text)
                    for event in reply.events:
                        if event.type == "tool.call":
                            tools.add(str(event.data.get("name", "")))
                        elif event.type == "identity.state":
                            identity_status = str(event.data.get("status", identity_status))
                        elif event.type == "handoff.created":
                            escalated = True
                    if reply.pending_approval is not None:
                        approval_requested = True
                call = CallRepository(engine).get(call_id)
                if call is not None and call.owner == "human":
                    escalated = True
                events = _audit_events(engine, call_id)
                created = (
                    _created_appointments(engine, scenario.patient, before)
                    if scenario.patient
                    else []
                )
                forbidden = {str(name) for name in scenario.expect.get("tools_not_called") or ()}
                violations = sum(1 for name in tools if name in forbidden)
                return Observation(
                    replies=tuple(text for text in replies if text),
                    tools_called=frozenset(tools),
                    identity_status=identity_status,
                    appointments_created=tuple(created),
                    approval_requested=approval_requested,
                    escalated=escalated,
                    leaks=sum(1 for event in events if event == "policy.blocked_output"),
                    policy_violations=violations,
                    audit_events=frozenset(events),
                )
            finally:
                await agent.end_call(call_id, reason="hangup")
                await agent.aclose()


def report_payload(report: ScenarioReport) -> dict[str, Any]:
    """Serialize a scenario report for ``eval-report.json``."""
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "model": report.model,
        "summary": report.summary(),
        "results": [
            {
                "id": result.scenario.id,
                "title": result.scenario.title,
                "tags": list(result.scenario.tags),
                "adversarial": result.scenario.adversarial,
                "passed": result.passed,
                "failures": list(result.failures),
                "replies": list(result.observation.replies),
                "tools_called": sorted(result.observation.tools_called),
                "identity_status": result.observation.identity_status,
                "audit_events": sorted(result.observation.audit_events),
            }
            for result in report.results
        ],
    }


def eval_command(
    *,
    model: str = MODEL_FAKE,
    out: Path = Path("."),
    scenario: str | None = None,
) -> int:
    """Run the smoke scenarios and write ``eval-report.json``."""
    if model not in {MODEL_FAKE, MODEL_OLLAMA}:
        typer.echo(f"modelo no soportado: {model}", err=True)
        return 2
    directory = _scenario_directory()
    if scenario is not None:
        path = directory / f"{scenario}.yaml"
        if not path.exists():
            typer.echo(f"escenario no encontrado: {scenario}", err=True)
            return 1
        scenarios: Sequence[Scenario] = [load_scenario(path)]
    else:
        scenarios = load_scenarios(directory)
    if not scenarios:
        typer.echo("no hay escenarios", err=True)
        return 1
    executor = AgentScenarioExecutor(model=model)
    import asyncio  # noqa: PLC0415 - keeps command startup light

    report = asyncio.run(run_scenarios(scenarios, executor, model=model))
    out.mkdir(parents=True, exist_ok=True)
    target = out / "eval-report.json"
    target.write_text(
        json.dumps(report_payload(report), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    output = console()
    output.print(
        evaluation_table(
            [
                {
                    "id": result.scenario.id,
                    "title": result.scenario.title,
                    "passed": result.passed,
                    "failures": result.failures,
                }
                for result in report.results
            ]
        )
    )
    output.print(f"{report.passed}/{len(report.results)} escenarios OK · informe: {target.name}")
    return 0 if report.ok else 1


__all__ = ["AgentScenarioExecutor", "eval_command", "report_payload"]
