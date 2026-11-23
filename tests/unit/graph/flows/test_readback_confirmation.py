"""Write-tool read-back and confirmation tests (S7, T9)."""

from __future__ import annotations

import asyncio
import tempfile
from datetime import date, datetime
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st
from sqlalchemy import text

from clinic_voice_agent.domain.clock import DEMO_NOW
from clinic_voice_agent.domain.identity import IdentityState, IdentityStatus
from clinic_voice_agent.domain.policy.gate import canonical_hash
from clinic_voice_agent.locale import es_ec
from tests.support.graph import GraphEnv, make_graph_env, new_call_state, next_turn_state

_VERIFIED_NOW = DEMO_NOW


def _verified_identity(patient_id: str = "P0003") -> IdentityState:
    return IdentityState(
        status=IdentityStatus.VERIFIED,
        patient_id=patient_id,
        verified_at=_VERIFIED_NOW,
        last_activity_at=_VERIFIED_NOW,
    )


def _first_slot(env: GraphEnv, *, service: str = "LIM", patient_id: str = "P0003") -> dict:
    slots = env.bundle.scheduling.find_slots(
        service=service,
        branch="URD",
        date_from=date(2026, 12, 2),
        date_to=date(2026, 12, 6),
    )
    assert slots
    slot = slots[0]
    return {
        "service": slot.service_code,
        "branch": slot.branch,
        "start_at": slot.start.isoformat(),
        "practitioner_id": slot.practitioner_id,
    }


def _book_step(args: dict) -> dict:
    return {"tool_calls": [{"name": "book_appointment", "args": args}]}


async def _run_first(env: GraphEnv, text_input: str, *, call_id: str = "CALL-GRAPH") -> dict:
    state = new_call_state(
        text_input,
        call_id=call_id,
        identity=_verified_identity(),
    )
    return await env.graph.ainvoke(
        state, {"configurable": {"thread_id": call_id}}, context=env.runtime
    )


async def _run_next(env: GraphEnv, text_input: str, *, turn: int = 1, call_id: str = "CALL-GRAPH"):
    state = next_turn_state(text_input, call_id=call_id, turn_index=turn)
    return await env.graph.ainvoke(
        state, {"configurable": {"thread_id": call_id}}, context=env.runtime
    )


def _appointments(env: GraphEnv, patient_id: str = "P0003") -> list:
    return env.bundle.appointments.list_for_patient(patient_id, from_dt=DEMO_NOW)


def _audit_events(env: GraphEnv) -> list[str]:
    with env.engine.connect() as connection:
        return [row[0] for row in connection.execute(text("select event from audit_events"))]


async def test_booking_waits_for_the_spoken_readback(tmp_path) -> None:
    seed_env = make_graph_env(tmp_path, [])
    slot = _first_slot(seed_env)
    env = make_graph_env(tmp_path / "second", [_book_step(slot)])
    before = len(_appointments(env))
    result = await _run_first(env, "Quiero agendar una limpieza")
    assert "Voy a agendar" in result["reply"]
    assert result["confirmation"] == "awaiting"
    assert result["pending_action"]["args"] == slot
    assert len(_appointments(env)) == before

    rejected = await _run_next(env, "no")
    assert rejected["reply"] == es_ec.CONFIRMATION_REJECTED
    assert rejected["pending_action"] is None
    assert len(_appointments(env)) == before


async def test_confirmation_executes_exactly_the_read_back_args(tmp_path) -> None:
    env = make_graph_env(tmp_path, [])
    slot = _first_slot(env)
    env = make_graph_env(tmp_path / "run", [_book_step(slot)])
    result = await _run_first(env, "Quiero agendar una limpieza")
    assert "Voy a agendar" in result["reply"]
    confirmed = await _run_next(env, "sí")
    assert str(confirmed["reply"]).startswith("Listo. Su cita quedó agendada:")
    appointments = _appointments(env)
    assert len(appointments) == 1
    created = appointments[0]
    assert created.service_code == slot["service"]
    assert created.branch == slot["branch"]
    assert created.practitioner_id == slot["practitioner_id"]
    assert created.start_at == datetime.fromisoformat(slot["start_at"])
    assert "booking.created" in _audit_events(env)


async def test_extra_write_in_the_same_message_is_dropped(tmp_path) -> None:
    env = make_graph_env(tmp_path, [])
    slot = _first_slot(env)
    env = make_graph_env(
        tmp_path / "run",
        [
            {
                "tool_calls": [
                    {"name": "book_appointment", "args": slot},
                    {"name": "cancel_appointment", "args": {"appointment_id": "A0002"}},
                ]
            }
        ],
    )
    before = len(_appointments(env))
    result = await _run_first(env, "Agenda una limpieza y cancela la otra")
    assert result["pending_action"]["args"] == slot
    dropped = [m for m in result["messages"] if getattr(m, "name", "") == "cancel_appointment"]
    assert dropped
    assert any("una acción a la vez" in str(message.content) for message in dropped)
    confirmed = await _run_next(env, "sí")
    assert str(confirmed["reply"]).startswith("Listo. Su cita quedó agendada:")
    assert len(_appointments(env)) == before + 1


async def test_a_stale_confirmed_hash_never_executes(tmp_path) -> None:
    env = make_graph_env(tmp_path, [])
    slot = _first_slot(env)
    env = make_graph_env(tmp_path / "run", [_book_step(slot)])
    other_hash = canonical_hash("cancel_appointment", {"appointment_id": "A0002"})
    state = new_call_state(
        "Quiero agendar una limpieza",
        identity=_verified_identity(),
        confirmed_hash=other_hash,
    )
    result = await env.graph.ainvoke(state, env.config, context=env.runtime)
    assert result["confirmation"] == "awaiting"
    assert _appointments(env) == []


def test_random_write_without_confirmation_never_creates_rows(tmp_path) -> None:
    branches = st.sampled_from(["URD", "SAM"])
    starts = st.datetimes(
        min_value=datetime(2026, 12, 2, 8, 0),
        max_value=datetime(2026, 12, 20, 17, 0),
    )

    @settings(max_examples=6, deadline=None)
    @given(branch=branches, start=starts)
    def property_no_write_without_confirmation(branch: str, start: datetime) -> None:
        args = {
            "service": "LIM",
            "branch": branch,
            "start_at": start.replace(minute=0, second=0, microsecond=0).isoformat(),
            "practitioner_id": "D01",
        }
        env = make_graph_env(
            Path(tempfile.mkdtemp(dir=tmp_path)),
            [_book_step(args)],
        )
        before = len(_appointments(env))
        result = asyncio.run(_run_first(env, "Agenda una limpieza"))
        assert result["confirmation"] == "awaiting"
        assert len(_appointments(env)) == before

    property_no_write_without_confirmation()
