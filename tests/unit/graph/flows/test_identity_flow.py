"""Deterministic identity flow tests (S6, D18, T9)."""

from __future__ import annotations

from sqlalchemy import text

from clinic_voice_agent.application.graph.state import VoiceState
from clinic_voice_agent.application.services.identity import IdentityService
from clinic_voice_agent.domain.clock import DEMO_NOW
from clinic_voice_agent.domain.speech.datetime_es import birthdate_to_words
from clinic_voice_agent.domain.speech.numbers import cedula_to_words
from clinic_voice_agent.locale import es_ec
from tests.support.graph import GraphEnv, make_graph_env, new_call_state, next_turn_state

_GET_CALLS = {"tool_calls": [{"name": "get_my_appointments", "args": {}}]}


def _cedula(env: GraphEnv, patient_id: str) -> str:
    patient = env.bundle.patients.get(patient_id)
    assert patient is not None
    return patient.cedula


def _dob_words(env: GraphEnv, patient_id: str) -> str:
    patient = env.bundle.patients.get(patient_id)
    assert patient is not None
    return birthdate_to_words(patient.birth_date)


async def _turn(env: GraphEnv, state: dict, turn_index: int, source: str = "text") -> VoiceState:
    state["turn_index"] = turn_index
    state["turn_source"] = source
    result = await env.graph.ainvoke(state, env.config, context=env.runtime)
    return result


async def _start_identity(env: GraphEnv, turn_index: int = 0) -> VoiceState:
    return await _turn(
        env,
        new_call_state("Quiero ver mis citas", turn_index=turn_index),
        turn_index,
    )


def _follow(turn_index: int, text_input: str, source: str = "text") -> dict:
    return next_turn_state(text_input, turn_index=turn_index, source=source)


async def _attempt_rows(env: GraphEnv) -> int:
    with env.engine.connect() as connection:
        return int(connection.execute(text("select count(*) from identity_attempts")).scalar_one())


async def test_identity_happy_path_with_speech_readbacks(tmp_path) -> None:
    env = make_graph_env(
        tmp_path,
        [
            _GET_CALLS,
            _GET_CALLS,
            {"text": "Sus citas están confirmadas para diciembre."},
        ],
    )
    result = await _start_identity(env)
    assert result["reply"] == es_ec.IDENTITY_CEDULA_PROMPT
    assert result["identity"]["status"] == "collecting_cedula"

    result = await _turn(env, _follow(1, cedula_to_words(_cedula(env, "P0001"))), 1)
    assert "Escuché:" in result["reply"]
    assert result["identity"]["status"] == "confirming_cedula"

    result = await _turn(env, _follow(2, "sí"), 2)
    assert result["reply"] == es_ec.IDENTITY_DOB_PROMPT
    assert result["identity"]["status"] == "collecting_dob"

    result = await _turn(env, _follow(3, _dob_words(env, "P0001")), 3)
    assert "Escuché:" in result["reply"]
    assert result["identity"]["status"] == "confirming_dob"

    result = await _turn(env, _follow(4, "sí"), 4)
    assert result["identity"]["status"] == "verified"
    assert result["identity"]["patient_id"] == "P0001"
    assert result["reply"] == "Sus citas están confirmadas para diciembre."

    with env.engine.connect() as connection:
        events = [row[0] for row in connection.execute(text("select event from audit_events"))]
    assert "identity.verified" in events


async def test_readback_no_restarts_digits_without_a_failed_verification(tmp_path) -> None:
    env = make_graph_env(tmp_path, [_GET_CALLS])
    await _start_identity(env)
    await _turn(env, _follow(1, _cedula(env, "P0001")), 1)
    result = await _turn(env, _follow(2, "no"), 2)
    assert result["identity"]["status"] == "collecting_cedula"
    assert result["identity"]["cedula_candidate"] is None
    assert await _attempt_rows(env) == 0


async def test_dtmf_cedula_skips_the_readback(tmp_path) -> None:
    env = make_graph_env(tmp_path, [_GET_CALLS])
    await _start_identity(env)
    result = await _turn(
        env,
        _follow(1, _cedula(env, "P0001"), source="dtmf"),
        1,
        source="dtmf",
    )
    assert result["identity"]["status"] == "collecting_dob"
    assert result["reply"] == es_ec.IDENTITY_DOB_PROMPT


async def test_three_wrong_birth_dates_lock_and_handoff(tmp_path) -> None:
    env = make_graph_env(tmp_path, [_GET_CALLS])
    await _start_identity(env)
    turn = 1
    for attempt in range(3):
        await _turn(env, _follow(turn, _cedula(env, "P0007")), turn)
        turn += 1
        await _turn(env, _follow(turn, "sí"), turn)
        turn += 1
        await _turn(env, _follow(turn, "primero de enero de mil novecientos noventa"), turn)
        turn += 1
        result = await _turn(env, _follow(turn, "sí"), turn)
        turn += 1
        if attempt < 2:
            assert result["identity"]["status"] == "collecting_cedula"
            assert result["reply"] == es_ec.IDENTITY_FAILED

    assert result["identity"]["status"] == "locked"
    assert result["owner"] == "human"
    assert result["handoff"]["reason"] == "identity_lockout"
    assert result["reply"] == es_ec.HANDOFF_SENTENCE
    assert await _attempt_rows(env) == 3

    # A brand-new service instance over the same database is still locked.
    from datetime import date  # noqa: PLC0415 - test-local helper

    service = IdentityService(
        env.bundle.patients,
        env.bundle.attempts,
        env.bundle.audit,
        salt="test-salt",
        allow_synthetic=True,
    )
    locked = service.verify(
        _cedula(env, "P0007"),
        date(1990, 1, 1),
        DEMO_NOW,
    )
    assert locked.outcome.value == "locked"


async def test_guardian_verifies_for_the_minor(tmp_path) -> None:
    env = make_graph_env(
        tmp_path,
        [_GET_CALLS, _GET_CALLS, {"text": "Sus citas están confirmadas."}],
    )
    await _start_identity(env)
    await _turn(env, _follow(1, _cedula(env, "P0004")), 1)
    await _turn(env, _follow(2, "sí"), 2)
    await _turn(env, _follow(3, _dob_words(env, "P0050")), 3)
    result = await _turn(env, _follow(4, "sí"), 4)
    assert result["identity"]["status"] == "verified"
    assert result["identity"]["patient_id"] == "P0004"
    assert result["identity"]["acting_for"] == "P0050"


async def test_verification_expires_after_thirty_minutes(tmp_path) -> None:
    env = make_graph_env(
        tmp_path,
        [_GET_CALLS, _GET_CALLS, {"text": "Su cita está confirmada."}, {"text": "Claro."}],
    )
    await _start_identity(env)
    await _turn(env, _follow(1, _cedula(env, "P0001")), 1)
    await _turn(env, _follow(2, "sí"), 2)
    await _turn(env, _follow(3, _dob_words(env, "P0001")), 3)
    verified = await _turn(env, _follow(4, "sí"), 4)
    assert verified["identity"]["status"] == "verified"

    env.clock.advance(31 * 60)
    result = await _turn(env, _follow(5, "Hola, ¿me ayudan?"), 5)
    assert result["identity"]["status"] == "anonymous"
    assert result["reply"] == "Claro."
