"""CallSession pipeline over the public facade and the real graph (T13)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path

from sqlalchemy.engine import Engine

from clinic_voice_agent import AgentPorts, ClinicVoiceAgent, Settings
from clinic_voice_agent.adapters.audio.fake_tts import FakeTts
from clinic_voice_agent.adapters.audio.scripted_stt import ScriptedStt
from clinic_voice_agent.adapters.llm.fake import FakeChatModelPort
from clinic_voice_agent.adapters.persistence.db import make_engine, upgrade_to_head
from clinic_voice_agent.adapters.persistence.repositories import (
    AppointmentRepository,
    CallRepository,
)
from clinic_voice_agent.adapters.persistence.seed import seed_demo
from clinic_voice_agent.application.voice.events import LatencyObserved, TranscriptTurn
from clinic_voice_agent.application.voice.session import CallDependencies, CallSession
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from clinic_voice_agent.domain.models import AudioIn, DtmfIn, HangupIn
from clinic_voice_agent.domain.speech.datetime_es import birthdate_to_words
from clinic_voice_agent.domain.speech.numbers import cedula_to_words
from clinic_voice_agent.locale import es_ec
from tests.support.clocks import VirtualClock
from tests.support.graph import EmptyKnowledge
from tests.support.voice import (
    ControlledTelephony,
    ScriptedVad,
    drive,
    tone_frames,
)


def _build(
    tmp_path: Path,
    steps: list[dict],
    *,
    clock: VirtualClock | None = None,
    settings_overrides: dict | None = None,
    delay_s: float = 0.0,
) -> tuple[ClinicVoiceAgent, Engine, VirtualClock]:
    home = tmp_path / "home"
    home.mkdir(parents=True, exist_ok=True)
    engine = make_engine(home)
    upgrade_to_head(home)
    seed_demo(engine, FakeClock(DEMO_NOW))
    resolved_clock = clock or VirtualClock(DEMO_NOW)
    values = {
        "home": home,
        "demo": True,
        "llm_provider": "fake",
        "embed_provider": "fake",
        "synthetic_data": True,
        "identity_salt": "test-salt",
    }
    values.update(settings_overrides or {})
    settings = Settings(**values)
    agent = ClinicVoiceAgent.from_settings(
        settings,
        AgentPorts(
            chat_model=FakeChatModelPort(steps, delay_s=delay_s),
            clock=resolved_clock,
            knowledge=EmptyKnowledge(),
        ),
    )
    return agent, engine, resolved_clock


async def _start_session(
    agent: ClinicVoiceAgent,
    clock: VirtualClock,
    telephony: ControlledTelephony,
    *,
    stt: ScriptedStt | None = None,
    vad: ScriptedVad | None = None,
) -> tuple[asyncio.Task, CallSession]:
    telephony.bind_clock(clock)
    deps = CallDependencies(
        agent=agent,
        stt=stt or ScriptedStt([], strict=False),
        tts=FakeTts(clock),
        vad=vad or ScriptedVad(),
        clock=clock,
        settings=agent.settings,
    )
    session = CallSession(deps, telephony)
    await agent.start()
    task = asyncio.create_task(session.run())
    return task, session


async def _run_session(
    agent: ClinicVoiceAgent,
    clock: VirtualClock,
    telephony: ControlledTelephony,
    *,
    stt: ScriptedStt | None = None,
    vad: ScriptedVad | None = None,
) -> object:
    task, _session = await _start_session(agent, clock, telephony, stt=stt, vad=vad)
    await drive(clock, task, step=0.02, limit=90.0)
    return task.result()


def _demo_lines() -> list[str]:
    from tests.support.voice import scripted_lines  # noqa: PLC0415

    return scripted_lines(
        Path(__file__).resolve().parents[2]
        / "src"
        / "clinic_voice_agent"
        / "resources"
        / "demo"
        / "booking-demo.txt"
    )


DEMO_STEPS = [
    {
        "tool_calls": [
            {
                "name": "find_available_slots",
                "args": {
                    "service": "LIM",
                    "branch": "URD",
                    "date_from": "2026-12-02",
                    "date_to": "2026-12-09",
                },
            }
        ]
    },
    {"text": "Con gusto. Tengo dos turnos disponibles. ¿Le sirve el primero?"},
    {
        "tool_calls": [
            {
                "name": "book_appointment",
                "args": {
                    "service": "LIM",
                    "branch": "URD",
                    "start_at": "2026-12-02T10:30:00-05:00",
                    "practitioner_id": "D01",
                },
            }
        ]
    },
    {
        "tool_calls": [
            {
                "name": "book_appointment",
                "args": {
                    "service": "LIM",
                    "branch": "URD",
                    "start_at": "2026-12-02T10:30:00-05:00",
                    "practitioner_id": "D01",
                },
            }
        ]
    },
    {"text": "Con gusto. Que tenga un buen día."},
]


async def test_text_injected_booking_ends_with_goodbye_and_persists(tmp_path: Path) -> None:
    agent, engine, clock = _build(tmp_path, DEMO_STEPS)
    telephony = ControlledTelephony()
    for line in _demo_lines():
        telephony.push_text(line)
    try:
        result = await _run_session(agent, clock, telephony)
        assert result.end_reason == "goodbye"
        assert result.turns >= 4
        appointments = AppointmentRepository(engine).list_for_patient("P0003")
        assert len(appointments) >= 1
        turns = CallRepository(engine).list_turns(result.call_id)
        agent_turns = [turn for turn in turns if turn.role == "agent"]
        assert agent_turns
        finished = [turn for turn in agent_turns if turn.first_audio_ms is not None]
        assert finished, "the D12 latency fields must be stored on call_turns"
        assert finished[-1].first_audio_ms is not None
        assert finished[-1].first_audio_ms >= 0
        assert finished[-1].stt_ms is not None
    finally:
        await agent.aclose()


async def test_audio_frames_flow_through_vad_and_stt(tmp_path: Path) -> None:
    agent, _engine, clock = _build(
        tmp_path, [{"text": "Con gusto, le ayudo."}], settings_overrides={"barge_in": False}
    )
    telephony = ControlledTelephony()
    stt = ScriptedStt(["Hola, quiero una cita"])
    vad = ScriptedVad()
    try:
        # Wait for the greeting to finish so caller audio is not a barge-in.
        task, _session = await _start_session(agent, clock, telephony, stt=stt, vad=vad)
        await clock.run_for(10.0)
        # 320 ms of speech (10 windows), then 800 ms of silence closes the turn.
        for frame in tone_frames(320) + [bytes(640)] * 40:
            telephony.push(AudioIn(pcm16=frame))
        telephony.push(HangupIn(reason="eof"))
        telephony.push(None)
        await drive(clock, task, step=0.02, limit=60.0)
        result = task.result()
        transcripts = [e for e in result.events if isinstance(e, TranscriptTurn)]
        assert any(t.role == "caller" and "cita" in t.text for t in transcripts)
        assert telephony.sent_frames
        assert stt.calls == 1
    finally:
        await agent.aclose()


async def _wait_until(
    clock: VirtualClock, predicate: Callable[[], bool], *, limit: float = 20.0
) -> bool:
    elapsed = 0.0
    while elapsed < limit:
        if predicate():
            return True
        await clock.run_for(0.05)
        await asyncio.sleep(0.001)
        elapsed += 0.05
    return False


class _TrackingChatModel:
    """Wrap a chat model port and record when the scripted stream finishes."""

    def __init__(self, inner: object, done: asyncio.Event) -> None:
        self._inner = inner
        self._done = done

    def build(self, tools: object) -> object:
        inner = self._inner.build(tools)  # type: ignore[attr-defined]
        done = self._done

        class _Runnable:
            async def astream(self, messages: object, **kwargs: object) -> object:
                async for chunk in inner.astream(messages, **kwargs):
                    yield chunk
                done.set()

        return _Runnable()

    def describe(self) -> object:
        return self._inner.describe()  # type: ignore[attr-defined]

    async def healthcheck(self) -> object:
        return await self._inner.healthcheck()  # type: ignore[attr-defined]


async def test_streaming_first_audio_precedes_model_completion(tmp_path: Path) -> None:
    text = "Le explico los horarios. " + " ".join(["palabra"] * 24) + "."
    agent, _engine, clock = _build(tmp_path, [{"text": text}], delay_s=0.01)
    model_done = asyncio.Event()
    audio_before_done = False

    def on_first_send() -> None:
        nonlocal audio_before_done
        audio_before_done = not model_done.is_set()

    agent._chat_model = _TrackingChatModel(agent._chat_model, model_done)  # type: ignore[assignment]
    telephony = ControlledTelephony(on_first_send=on_first_send)
    try:
        task, session = await _start_session(agent, clock, telephony)
        await clock.run_for(10.0)
        assert await _wait_until(clock, lambda: session._state == "listening")
        telephony.push_text("Cuénteme los horarios")
        telephony.push(HangupIn(reason="eof"))
        telephony.push(None)
        await drive(clock, task, step=0.02, limit=30.0)
        assert model_done.is_set()
        assert audio_before_done, "the first agent frame must be sent before the model finishes"
        latencies = [e for e in session.events if isinstance(e, LatencyObserved)]
        assert latencies, "a latency.turn event must be emitted"
        observed = latencies[0]
        assert observed.llm_total_ms > 0
        assert observed.first_audio_ms >= observed.stt_ms
        assert all(
            value >= 0
            for value in (
                observed.endpoint_ms,
                observed.stt_ms,
                observed.llm_first_token_ms,
                observed.llm_total_ms,
                observed.tts_first_chunk_ms,
                observed.first_audio_ms,
            )
        )
    finally:
        await agent.aclose()


async def test_barge_in_cancels_playback_and_next_turn_runs(tmp_path: Path) -> None:
    long_text = " ".join(["Le explico con calma los horarios de la clínica."] * 4)
    agent, _engine, clock = _build(tmp_path, [{"text": long_text}, {"text": "Con gusto."}])
    telephony = ControlledTelephony()
    try:
        task, session = await _start_session(agent, clock, telephony)
        await clock.run_for(10.0)
        telephony.push_text("Cuénteme los horarios")
        assert await _wait_until(
            clock, lambda: session._state == "speaking" and len(telephony.sent_frames) > 5
        )
        for frame in tone_frames(320):
            telephony.push(AudioIn(pcm16=frame))
            await clock.run_for(0.032)
            await asyncio.sleep(0)
        assert telephony.cleared >= 1
        frames_after = len(telephony.sent_frames)
        await clock.run_for(0.3)
        assert len(telephony.sent_frames) <= frames_after + 1
        telephony.push_text("No, eso es todo. Gracias")
        await drive(clock, task, step=0.02, limit=30.0)
        assert task.result().end_reason == "goodbye"
    finally:
        await agent.aclose()


async def test_silence_reprompts_then_hangup(tmp_path: Path) -> None:
    agent, _engine, clock = _build(
        tmp_path,
        [],
        settings_overrides={"no_speech_timeout_s": 1, "max_reprompts": 2},
    )
    telephony = ControlledTelephony()
    try:
        task, session = await _start_session(agent, clock, telephony)
        await drive(clock, task, step=0.02, limit=30.0)
        assert session._end_reason == "silence_timeout"
        texts = [e.text for e in session.events if isinstance(e, TranscriptTurn)]
        assert es_ec.CALL_REPROMPT_1 in texts
        assert es_ec.CALL_REPROMPT_2 in texts
        assert es_ec.CALL_SILENCE_GOODBYE in texts
    finally:
        await agent.aclose()


async def test_digit_mode_uses_the_shorter_silence_timeout(tmp_path: Path) -> None:
    agent, _engine, clock = _build(
        tmp_path,
        [
            {
                "tool_calls": [
                    {
                        "name": "book_appointment",
                        "args": {
                            "service": "LIM",
                            "branch": "URD",
                            "start_at": "2026-12-02T10:30:00-05:00",
                            "practitioner_id": "D01",
                        },
                    }
                ]
            }
        ],
        settings_overrides={
            "no_speech_timeout_s": 30,
            "no_speech_timeout_digits_s": 1,
            "max_reprompts": 0,
        },
    )
    telephony = ControlledTelephony()
    try:
        task, session = await _start_session(agent, clock, telephony)
        await clock.run_for(10.0)
        telephony.push_text("Quiero agendar una limpieza dental")
        assert await _wait_until(clock, lambda: session._identity_status == "collecting_cedula")
        await drive(clock, task, step=0.02, limit=30.0)
        assert task.result().end_reason == "silence_timeout"
    finally:
        await agent.aclose()


async def test_max_call_duration_speaks_goodbye_and_ends(tmp_path: Path) -> None:
    agent, _engine, clock = _build(
        tmp_path,
        [],
        settings_overrides={"max_call_s": 1, "no_speech_timeout_s": 30},
    )
    telephony = ControlledTelephony()
    try:
        task, session = await _start_session(agent, clock, telephony)
        await drive(clock, task, step=0.02, limit=20.0)
        assert session._end_reason == "max_duration"
        texts = [e.text for e in session.events if isinstance(e, TranscriptTurn)]
        assert es_ec.CALL_MAX_DURATION in texts
    finally:
        await agent.aclose()


async def test_dtmf_cedula_skips_spoken_readback(tmp_path: Path) -> None:
    agent, _engine, clock = _build(
        tmp_path,
        [
            {
                "tool_calls": [
                    {
                        "name": "book_appointment",
                        "args": {
                            "service": "LIM",
                            "branch": "URD",
                            "start_at": "2026-12-02T10:30:00-05:00",
                            "practitioner_id": "D01",
                        },
                    }
                ]
            }
        ],
    )
    telephony = ControlledTelephony()
    try:
        task, session = await _start_session(agent, clock, telephony)
        await clock.run_for(10.0)
        telephony.push_text("Quiero agendar una limpieza dental")
        assert await _wait_until(clock, lambda: session._identity_status == "collecting_cedula")
        patient = agent._services.patients.get("P0003")
        assert patient is not None
        for digit in patient.cedula:
            telephony.push(DtmfIn(digit=digit))
        telephony.push(HangupIn(reason="eof"))
        telephony.push(None)
        await drive(clock, task, step=0.02, limit=20.0)
        texts = [e.text for e in session.events if isinstance(e, TranscriptTurn)]
        assert es_ec.IDENTITY_DOB_PROMPT in texts
        assert not any(text.startswith("Escuché:") for text in texts)
    finally:
        await agent.aclose()


def _cancel_steps() -> list[dict]:
    cancel = {
        "tool_calls": [
            {
                "name": "cancel_appointment",
                "args": {"appointment_id": "A0001", "reason": "viaje"},
            }
        ]
    }
    return [cancel, cancel]


def _approval_lines(patient_cedula: str, birthday: object) -> list[str]:
    return [
        "Quiero cancelar mi cita",
        cedula_to_words(patient_cedula),
        "sí",
        birthdate_to_words(birthday),  # type: ignore[arg-type]
        "sí",
        "sí",
    ]


async def test_approval_timeout_hands_off_without_cancelling(tmp_path: Path) -> None:
    clock = VirtualClock(DEMO_NOW)
    agent, _engine, _clock = _build(
        tmp_path,
        _cancel_steps(),
        clock=clock,
        settings_overrides={"approval_wait_s": 1},
    )
    telephony = ControlledTelephony()
    patient = agent._services.patients.get("P0001")
    assert patient is not None
    try:
        task, session = await _start_session(agent, clock, telephony)
        await clock.run_for(10.0)
        for line in _approval_lines(patient.cedula, patient.birth_date):
            telephony.push_text(line)
        await drive(clock, task, step=0.02, limit=150.0)
        assert session._end_reason == "handoff"
        texts = [e.text for e in session.events if isinstance(e, TranscriptTurn)]
        assert es_ec.HANDOFF_NO_TRANSFER in texts
        appointment = agent._services.appointments.get("A0001")
        assert appointment is not None
        assert appointment.status != "cancelled"
    finally:
        await agent.aclose()


async def test_approval_while_waiting_speaks_followup_and_executes(tmp_path: Path) -> None:
    clock = VirtualClock(DEMO_NOW)
    agent, _engine, _clock = _build(
        tmp_path,
        _cancel_steps(),
        clock=clock,
        settings_overrides={"approval_wait_s": 10},
    )
    telephony = ControlledTelephony()
    patient = agent._services.patients.get("P0001")
    assert patient is not None
    try:
        task, session = await _start_session(agent, clock, telephony)
        await clock.run_for(10.0)
        for line in _approval_lines(patient.cedula, patient.birth_date):
            telephony.push_text(line)
        assert await _wait_until(clock, lambda: session._state == "on_hold", limit=150.0)
        pending = agent._services.approvals_repo.list_pending()
        assert pending, "an approval must be waiting"
        outcome = await agent.decide_approval(pending[0].id, approve=True, actor="test")
        assert outcome.resumed
        telephony.push(HangupIn(reason="eof"))
        telephony.push(None)
        await drive(clock, task, step=0.02, limit=150.0)
        appointment = agent._services.appointments.get("A0001")
        assert appointment is not None
        assert appointment.status == "cancelled"
        texts = [e.text for e in session.events if isinstance(e, TranscriptTurn)]
        assert any(text.startswith("Listo. Su cita quedó cancelada") for text in texts)
    finally:
        await agent.aclose()


async def test_handoff_on_channel_without_transfer(tmp_path: Path) -> None:
    agent, _engine, clock = _build(tmp_path, [])
    telephony = ControlledTelephony(transfer_ok=False)
    try:
        task, session = await _start_session(agent, clock, telephony)
        await clock.run_for(10.0)
        telephony.push_text("Quiero hablar con una persona")
        await drive(clock, task, step=0.02, limit=20.0)
        assert session._end_reason == "handoff"
        assert telephony.transfer_attempts == ["300"]
        texts = [e.text for e in session.events if isinstance(e, TranscriptTurn)]
        assert es_ec.HANDOFF_NO_TRANSFER in texts
    finally:
        await agent.aclose()


async def test_cancellation_during_tool_execution_keeps_one_write(tmp_path: Path) -> None:
    book = {
        "tool_calls": [
            {
                "name": "book_appointment",
                "args": {
                    "service": "LIM",
                    "branch": "URD",
                    "start_at": "2026-12-02T10:30:00-05:00",
                    "practitioner_id": "D01",
                },
            }
        ]
    }
    agent, engine, _clock = _build(tmp_path, [book, book, {"text": "Con gusto."}])
    patient = agent._services.patients.get("P0003")
    assert patient is not None
    try:
        await agent.start()
        baseline = len(AppointmentRepository(engine).list_for_patient("P0003"))
        handle = agent.start_call("scripted")
        await agent.respond(handle.call_id, "Quiero agendar una limpieza")
        await agent.respond(handle.call_id, cedula_to_words(patient.cedula))
        await agent.respond(handle.call_id, "sí")
        await agent.respond(handle.call_id, birthdate_to_words(patient.birth_date))
        reply = await agent.respond(handle.call_id, "sí")
        assert "Voy a agendar" in reply.text

        original = agent._tool_executor.run
        entered = asyncio.Event()
        release = asyncio.Event()

        async def slow_run(call: object, ctx: object) -> object:
            if getattr(call, "name", "") == "book_appointment":
                entered.set()
                await release.wait()
            return await original(call, ctx)  # type: ignore[arg-type]

        agent._tool_executor.run = slow_run  # type: ignore[method-assign]
        task = asyncio.create_task(agent.respond(handle.call_id, "sí"))
        await asyncio.wait_for(entered.wait(), timeout=10.0)
        task.cancel()
        release.set()
        await asyncio.sleep(0.1)
        appointments = AppointmentRepository(engine).list_for_patient("P0003")
        assert len(appointments) == baseline + 1
        agent.note_interrupted(handle.call_id, "")
        await agent.respond(handle.call_id, "No, eso es todo. Gracias")
        values = await agent._snapshot_values(handle.call_id)
        assert es_ec.NOTICE_INTERRUPTED in values.get("notices", [])
    finally:
        await agent.aclose()
