"""Scripted simulator scenarios from ``resources/demo/sim-scenarios.yaml`` (T14)."""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from importlib.resources import files
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException, status

from clinic_voice_agent.adapters.api.deps import AuthDep, StateDep, WriteAuthDep
from clinic_voice_agent.adapters.api.schemas import SimPlayOut, SimScenarioOut
from clinic_voice_agent.adapters.api.voice import build_session_components
from clinic_voice_agent.adapters.llm.fake import FakeChatModelPort
from clinic_voice_agent.adapters.telephony.injected_text import InjectedTextTelephony
from clinic_voice_agent.application.agent import AgentPorts
from clinic_voice_agent.bootstrap import build_agent
from clinic_voice_agent.domain.speech.datetime_es import birthdate_to_words
from clinic_voice_agent.domain.speech.numbers import cedula_to_words

router = APIRouter(prefix="/sim", tags=["simulator"])

SCENARIO_RESOURCE = "resources/demo/sim-scenarios.yaml"


@dataclass(frozen=True, slots=True)
class SimScenario:
    """One scripted caller scenario."""

    id: str
    title: str
    description: str
    patient: str | None = None
    lines: tuple[str, ...] = ()
    llm: tuple[dict[str, Any], ...] = field(default_factory=tuple)


def load_sim_scenarios() -> list[SimScenario]:
    """Load and validate the bundled simulator scenarios."""
    raw = yaml.safe_load((files("clinic_voice_agent") / SCENARIO_RESOURCE).read_text("utf-8"))
    entries = raw.get("scenarios") if isinstance(raw, dict) else None
    if not isinstance(entries, list):
        raise ValueError("sim-scenarios.yaml must contain a scenarios list")
    scenarios: list[SimScenario] = []
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("id"):
            raise ValueError("every simulator scenario needs an id")
        lines = entry.get("lines") or []
        llm = entry.get("llm") or []
        scenarios.append(
            SimScenario(
                id=str(entry["id"]),
                title=str(entry.get("title", entry["id"])),
                description=str(entry.get("description", "")),
                patient=str(entry["patient"]) if entry.get("patient") else None,
                lines=tuple(str(line) for line in lines),
                llm=tuple(dict(step) for step in llm if isinstance(step, dict)),
            )
        )
    return scenarios


def _find(scenario_id: str) -> SimScenario:
    for scenario in load_sim_scenarios():
        if scenario.id == scenario_id:
            return scenario
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="scenario not found")


def _placeholders(state: StateDep, patient_id: str | None) -> dict[str, str]:
    if not patient_id:
        return {}
    patient = state.services.patients.get(patient_id)
    if patient is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"unknown scenario patient {patient_id}",
        )
    return {
        "patient_id": patient.id,
        "first_name": patient.full_name.split()[0],
        "cedula_digits": patient.cedula,
        "cedula_words": cedula_to_words(patient.cedula),
        "dob_digits": patient.birth_date.isoformat(),
        "dob_words": birthdate_to_words(patient.birth_date),
    }


@router.get("/scenarios", response_model=list[SimScenarioOut])
async def list_scenarios(context: AuthDep) -> list[SimScenarioOut]:
    """List the scripted demo scenarios."""
    del context
    return [
        SimScenarioOut(
            id=scenario.id,
            title=scenario.title,
            description=scenario.description,
            patient=scenario.patient,
            turns=len(scenario.lines),
        )
        for scenario in load_sim_scenarios()
    ]


@router.post("/scenarios/{scenario_id}/play", response_model=SimPlayOut)
async def play_scenario(scenario_id: str, context: WriteAuthDep, state: StateDep) -> SimPlayOut:
    """Start a scenario as a background call and return its call id."""
    scenario = _find(scenario_id)
    placeholders = _placeholders(state, scenario.patient)
    lines = [line.format(**placeholders) if placeholders else line for line in scenario.lines]
    call_id = str(uuid.uuid4())
    task = asyncio.create_task(
        _run_scenario(state, scenario, lines, call_id, actor=context.user.username)
    )
    state.background.add(task)
    task.add_done_callback(state.background.discard)
    state.events.emit("call.started", call_id, {"channel": "scripted", "scenario": scenario.id})
    return SimPlayOut(call_id=call_id)


async def _run_scenario(
    state: StateDep,
    scenario: SimScenario,
    lines: list[str],
    call_id: str,
    *,
    actor: str,
) -> None:
    telephony = InjectedTextTelephony(
        lines,
        state.clock,
        caller_label=f"scenario:{scenario.id}",
        call_id=call_id,
    )
    components, _degraded = await build_session_components(state)
    agent = state.agent
    owned = False
    if state.settings.llm_provider == "fake" and scenario.llm:
        agent = build_agent(
            state.settings,
            AgentPorts(
                chat_model=FakeChatModelPort(
                    list(scenario.llm), delay_s=state.settings.fake_llm_delay_s
                ),
                clock=state.clock,
                services=state.services,
                event_bus=state.events,
            ),
        )
        owned = True
        state.scenario_agents[call_id] = agent
    try:
        await agent.run_call(
            telephony,
            stt=components.stt,
            tts=components.tts,
            vad=components.vad,
        )
    except Exception as error:
        state.services.audit.append(
            event="call.ended",
            actor=actor,
            call_id=call_id,
            payload={"reason": "error", "detail": str(error)},
        )
    finally:
        if owned:
            state.scenario_agents.pop(call_id, None)
            await agent.aclose()


__all__ = ["SimScenario", "load_sim_scenarios", "router"]
