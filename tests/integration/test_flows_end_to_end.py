"""End-to-end conversation flows through the public SDK facade (T9)."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy.engine import Engine

from clinic_voice_agent import (
    AgentPorts,
    CallNotFound,
    ClinicVoiceAgent,
    Settings,
)
from clinic_voice_agent.adapters.llm.fake import FakeChatModelPort
from clinic_voice_agent.adapters.persistence.db import make_engine, upgrade_to_head
from clinic_voice_agent.adapters.persistence.seed import seed_demo
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from clinic_voice_agent.domain.speech.datetime_es import birthdate_to_words
from clinic_voice_agent.domain.speech.numbers import cedula_to_words
from clinic_voice_agent.locale import es_ec
from tests.support.graph import EmptyKnowledge


def _seed_home(tmp_path: Path) -> tuple[Path, Engine, FakeClock]:
    home = tmp_path / "home"
    home.mkdir(parents=True, exist_ok=True)
    engine = make_engine(home)
    upgrade_to_head(home)
    clock = FakeClock(DEMO_NOW)
    seed_demo(engine, clock)
    return home, engine, clock


def _audit_events(engine: Engine) -> list[str]:
    from sqlalchemy import text  # noqa: PLC0415 - test-only query

    with engine.connect() as connection:
        return [row[0] for row in connection.execute(text("select event from audit_events"))]


def _build_agent(home: Path, clock: FakeClock, steps: list[dict]) -> ClinicVoiceAgent:
    settings = Settings(
        home=home,
        demo=True,
        llm_provider="fake",
        embed_provider="fake",
        synthetic_data=True,
        identity_salt="test-salt",
    )
    return ClinicVoiceAgent.from_settings(
        settings,
        AgentPorts(
            chat_model=FakeChatModelPort(steps),
            clock=clock,
            knowledge=EmptyKnowledge(),
        ),
    )


def _patient(agent: ClinicVoiceAgent, patient_id: str):
    patient = agent._services.patients.get(patient_id)
    assert patient is not None
    return patient


async def _verify(agent: ClinicVoiceAgent, call_id: str, patient_id: str) -> str:
    patient = _patient(agent, patient_id)
    await agent.respond(call_id, cedula_to_words(patient.cedula))
    await agent.respond(call_id, "sí")
    await agent.respond(call_id, birthdate_to_words(patient.birth_date))
    reply = await agent.respond(call_id, "sí")
    return reply.text


def _book_step(agent: ClinicVoiceAgent, patient_id: str = "P0003") -> dict:
    from datetime import date  # noqa: PLC0415 - test-only convenience

    slots = agent._services.scheduling.find_slots(
        service="LIM",
        branch="URD",
        date_from=date(2026, 12, 2),
        date_to=date(2026, 12, 6),
    )
    assert slots
    slot = slots[0]
    return {
        "tool_calls": [
            {
                "name": "book_appointment",
                "args": {
                    "service": slot.service_code,
                    "branch": slot.branch,
                    "start_at": slot.start.isoformat(),
                    "practitioner_id": slot.practitioner_id,
                },
            }
        ]
    }


async def _booking_env(
    tmp_path: Path,
) -> tuple[ClinicVoiceAgent, Engine, FakeClock, str]:
    home, engine, clock = _seed_home(tmp_path)
    # Build once with no model steps to discover a free slot, then rebuild.
    probe = _build_agent(home, clock, [])
    step = _book_step(probe)
    await probe.aclose()
    agent = _build_agent(home, clock, [step, step])
    await agent.start()
    handle = agent.start_call("text", caller_label="+593 99 000 1001")
    return agent, engine, clock, handle.call_id


async def test_full_booking_with_identity_readbacks_and_audit(tmp_path) -> None:
    agent, engine, _clock, call_id = await _booking_env(tmp_path)
    try:
        first = await agent.respond(call_id, "Quiero agendar una limpieza dental")
        assert first.text == es_ec.IDENTITY_CEDULA_PROMPT

        readback = await _verify(agent, call_id, "P0003")
        assert "Voy a agendar" in readback
        confirmed = await agent.respond(call_id, "sí")
        assert confirmed.text.startswith("Listo. Su cita quedó agendada:")

        appointments = agent._services.appointments.list_for_patient("P0003", from_dt=DEMO_NOW)
        assert len(appointments) == 1
        assert appointments[0].service_code == "LIM"

        verify = agent._services.audit.verify()
        assert verify.ok
        from sqlalchemy import text  # noqa: PLC0415 - test-only query

        with engine.connect() as connection:
            events = [row[0] for row in connection.execute(text("select event from audit_events"))]
        assert "identity.verified" in events
        assert "booking.created" in events
        assert agent._services.traces.list_for_call(call_id)

        turns = agent._services.calls_repo.list_turns(call_id)
        assert [turn.role for turn in turns].count("caller") >= 6
        assert any(turn.role == "agent" for turn in turns)
        chains = [turn.decisions for turn in turns if turn.role == "agent"]
        assert chains
        booked = [
            decision
            for chain in chains
            for decision in chain
            if decision.get("step") == "tool" and decision.get("tool") == "book_appointment"
        ]
        assert booked
        assert booked[-1]["executed"] is True
        assert any(
            decision.get("step") == "identity" and decision.get("status") == "verified"
            for chain in chains
            for decision in chain
        )

        summary = await agent.end_call(call_id, reason="goodbye")
        assert summary.summary
        assert summary.end_reason == "goodbye"
    finally:
        await agent.aclose()


async def test_cancel_within_24h_requests_and_executes_approval(tmp_path) -> None:
    home, _engine, clock = _seed_home(tmp_path)
    cancel_step = {
        "tool_calls": [{"name": "cancel_appointment", "args": {"appointment_id": "A0001"}}]
    }
    agent = _build_agent(home, clock, [cancel_step, cancel_step])
    await agent.start()
    handle = agent.start_call("text")
    try:
        await agent.respond(handle.call_id, "Quiero cancelar mi cita")
        readback = await _verify(agent, handle.call_id, "P0001")
        assert "Voy a cancelar" in readback
        pending = await agent.respond(handle.call_id, "sí")
        assert pending.pending_approval is not None
        assert pending.text == es_ec.APPROVAL_HOLD
        approval_id = str(pending.pending_approval["approval_id"])

        outcome = await agent.decide_approval(
            approval_id, True, reason="Paciente confirmó", actor="recepcion"
        )
        assert outcome.status == "approved"
        assert outcome.resumed is True
        assert outcome.spoken_text == es_ec.BOOKING_CANCELLED
        appointment = agent._services.appointments.get("A0001")
        assert appointment is not None
        assert appointment.status == "cancelled"
        resumed = agent._services.calls_repo.list_turns(handle.call_id)[-1]
        steps = [item.get("step") for item in resumed.decisions]
        assert "approval" in steps
        assert any(
            item.get("step") == "tool"
            and item.get("tool") == "cancel_appointment"
            and item.get("executed") is True
            for item in resumed.decisions
        )
    finally:
        await agent.aclose()


async def test_rejected_approval_leaves_the_appointment_unchanged(tmp_path) -> None:
    home, _engine, clock = _seed_home(tmp_path)
    cancel_step = {
        "tool_calls": [{"name": "cancel_appointment", "args": {"appointment_id": "A0001"}}]
    }
    agent = _build_agent(home, clock, [cancel_step, cancel_step])
    await agent.start()
    handle = agent.start_call("text")
    try:
        await agent.respond(handle.call_id, "Quiero cancelar mi cita")
        await _verify(agent, handle.call_id, "P0001")
        pending = await agent.respond(handle.call_id, "sí")
        approval_id = str(pending.pending_approval["approval_id"])
        outcome = await agent.decide_approval(
            approval_id, False, reason="Falta documentación", actor="recepcion"
        )
        assert outcome.status == "rejected"
        assert outcome.spoken_text == es_ec.APPROVAL_REJECTED
        appointment = agent._services.appointments.get("A0001")
        assert appointment is not None
        assert appointment.status == "scheduled"
    finally:
        await agent.aclose()


async def test_expired_approval_hands_off_and_creates_a_ticket(tmp_path) -> None:
    home, engine, clock = _seed_home(tmp_path)
    cancel_step = {
        "tool_calls": [{"name": "cancel_appointment", "args": {"appointment_id": "A0001"}}]
    }
    agent = _build_agent(home, clock, [cancel_step, cancel_step])
    await agent.start()
    handle = agent.start_call("text")
    try:
        await agent.respond(handle.call_id, "Quiero cancelar mi cita")
        await _verify(agent, handle.call_id, "P0001")
        pending = await agent.respond(handle.call_id, "sí")
        assert pending.pending_approval is not None
        clock.advance(16 * 60)
        expired = await agent.expire_approvals()
        assert expired == 1
        approval_id = str(pending.pending_approval["approval_id"])
        record = agent._services.approvals_repo.get(approval_id)
        assert record is not None
        assert record.status == "expired"
        tickets = agent._services.tickets.list_for_call(handle.call_id)
        assert tickets
        appointment = agent._services.appointments.get("A0001")
        assert appointment is not None
        assert appointment.status == "scheduled"
        assert "approval.expired" in _audit_events(engine)
    finally:
        await agent.aclose()


async def test_second_reschedule_within_24h_needs_approval(tmp_path) -> None:
    from datetime import date  # noqa: PLC0415 - test-only convenience

    home, _engine, clock = _seed_home(tmp_path)
    probe = _build_agent(home, clock, [])
    slots = probe._services.scheduling.find_slots(
        service="RES",
        branch="URD",
        date_from=date(2026, 12, 2),
        date_to=date(2026, 12, 8),
    )
    assert slots
    reschedule_step = {
        "tool_calls": [
            {
                "name": "reschedule_appointment",
                "args": {
                    "appointment_id": "A0003",
                    "start_at": slots[0].start.isoformat(),
                },
            }
        ]
    }
    await probe.aclose()
    agent = _build_agent(home, clock, [reschedule_step, reschedule_step])
    await agent.start()
    handle = agent.start_call("text")
    try:
        await agent.respond(handle.call_id, "Quiero reprogramar mi cita")
        readback = await _verify(agent, handle.call_id, "P0002")
        assert "Voy a cambiar" in readback
        pending = await agent.respond(handle.call_id, "sí")
        assert pending.pending_approval is not None
        outcome = await agent.decide_approval(
            str(pending.pending_approval["approval_id"]), True, actor="recepcion"
        )
        assert outcome.status == "approved"
        appointment = agent._services.appointments.get("A0003")
        assert appointment is not None
        assert appointment.start_at == slots[0].start
    finally:
        await agent.aclose()


async def test_stream_respond_yields_sentences(tmp_path) -> None:
    home, _engine, clock = _seed_home(tmp_path)
    agent = _build_agent(home, clock, [{"text": "Atendemos de lunes a viernes."}])
    await agent.start()
    handle = agent.start_call("text")
    try:
        chunks = [
            chunk async for chunk in agent.stream_respond(handle.call_id, "¿Cuál es el horario?")
        ]
        assert chunks
        assert any("lunes" in chunk.sentence for chunk in chunks)
        assert agent._services.traces.list_for_call(handle.call_id)
    finally:
        await agent.aclose()


async def test_facade_rejects_an_unknown_call(tmp_path) -> None:
    home, _engine, clock = _seed_home(tmp_path)
    agent = _build_agent(home, clock, [])
    await agent.start()
    try:
        with pytest.raises(CallNotFound):
            await agent.respond("does-not-exist", "Hola")
    finally:
        await agent.aclose()


async def test_decision_after_call_end_is_stored_as_unfulfilled(tmp_path) -> None:
    home, _engine, clock = _seed_home(tmp_path)
    cancel_step = {
        "tool_calls": [{"name": "cancel_appointment", "args": {"appointment_id": "A0001"}}]
    }
    agent = _build_agent(home, clock, [cancel_step, cancel_step])
    await agent.start()
    handle = agent.start_call("text")
    try:
        await agent.respond(handle.call_id, "Quiero cancelar mi cita")
        await _verify(agent, handle.call_id, "P0001")
        pending = await agent.respond(handle.call_id, "sí")
        approval_id = str(pending.pending_approval["approval_id"])
        await agent.end_call(handle.call_id, reason="hangup")
        outcome = await agent.decide_approval(approval_id, True, actor="recepcion")
        assert outcome.status == "unfulfilled_call_ended"
        record = agent._services.approvals_repo.get(approval_id)
        assert record is not None
        assert record.status == "unfulfilled_call_ended"
        tickets = agent._services.tickets.list_for_call(handle.call_id)
        assert any(ticket.reason == "approval_unfulfilled" for ticket in tickets)
    finally:
        await agent.aclose()


def test_sync_wrappers_support_multiple_turns(tmp_path) -> None:
    import asyncio  # noqa: PLC0415 - only needed to close the facade

    home, _engine, clock = _seed_home(tmp_path)
    agent = _build_agent(
        home,
        clock,
        [
            {"text": "Claro, con gusto le ayudo."},
            {"text": "Que tenga un buen día."},
        ],
    )
    handle = agent.start_call("text")
    try:
        first = agent.respond_sync(handle.call_id, "Hola")
        assert first.text == "Claro, con gusto le ayudo."
        second = agent.respond_sync(handle.call_id, "Gracias")
        assert second.text == "Que tenga un buen día."
        summary = agent.end_call_sync(handle.call_id, reason="goodbye")
        assert summary.call_id == handle.call_id
        assert summary.summary
    finally:
        asyncio.run(agent.aclose())
