"""Node-level behaviour: ingest, guardrail replies, tool execution and respond (T8)."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.nodes import (
    execute_tools_node,
    guardrail_reply_node,
    ingest_node,
    respond_node,
)
from clinic_voice_agent.application.graph.state import identity_to_dict, initial_state
from clinic_voice_agent.domain.clock import DEMO_NOW
from clinic_voice_agent.domain.identity import IdentityPolicy, IdentityState
from clinic_voice_agent.domain.models import Classification
from clinic_voice_agent.domain.policy.output_filter import SAFE_FALLBACK
from clinic_voice_agent.locale import es_ec
from tests.support.graph import FakeToolExecutor, make_graph_env


def _runtime(env):
    return Runtime(context=env.runtime)


def _verified_identity() -> dict:
    return identity_to_dict(
        IdentityPolicy.mark_verified(
            IdentityPolicy.touch(IdentityState(), DEMO_NOW),
            patient_id="P0003",
            now=DEMO_NOW,
        )
    )


async def test_ingest_normalises_and_expires_verification(tmp_path) -> None:
    env = make_graph_env(tmp_path, [])
    stale = identity_to_dict(
        IdentityPolicy.mark_verified(
            IdentityState(),
            patient_id="P0001",
            now=DEMO_NOW - timedelta(minutes=45),
        )
    )
    state = {
        **initial_state(call_id="C1", channel="text", turn_text="  Hola   mundo  "),
        "identity": stale,
        "agent_iterations": 3,
        "tool_calls_turn": 4,
        "reply_override": "viejo",
        "interrupted": {"spoken_prefix": "Le estaba diciendo"},
    }
    update = await ingest_node(state, _runtime(env))
    assert update["turn_text"] == "Hola mundo"
    assert update["agent_iterations"] == 0
    assert update["tool_calls_turn"] == 0
    assert update["reply_override"] is None
    assert update["identity"]["status"] == "anonymous"
    assert any("interrump" in notice for notice in update["notices"])


async def test_guardrail_reply_uses_locale_sentences(tmp_path) -> None:
    env = make_graph_env(tmp_path, [])
    injection = await guardrail_reply_node(
        {
            **initial_state(call_id="C", channel="text", turn_text="x"),
            "guardrail": {"kind": "injection"},
        },
        _runtime(env),
    )
    assert injection["reply_override"] == es_ec.GUARDRAIL_INJECTION
    medical = await guardrail_reply_node(
        {
            **initial_state(call_id="C", channel="text", turn_text="x"),
            "guardrail": {"kind": "medical_advice"},
        },
        _runtime(env),
    )
    assert "diagnóstico" in (medical["reply_override"] or "")
    off_topic = await guardrail_reply_node(
        {
            **initial_state(call_id="C", channel="text", turn_text="x"),
            "guardrail": {"kind": "off_topic"},
        },
        _runtime(env),
    )
    assert off_topic["reply_override"] == es_ec.GUARDRAIL_OFF_TOPIC


async def test_execute_tools_strips_p3_and_sets_confirmation(tmp_path) -> None:
    env = make_graph_env(tmp_path, [])
    payload = {
        "appointment_id": "A0001",
        "service": "Limpieza dental (profilaxis)",
        "branch": "URD",
        "start_at": "2026-12-02T08:00:00-05:00",
        "practitioner_id": "D01",
        "status": "scheduled",
        "notes": "alergia a la penicilina",
    }
    tags = {
        "appointment_id": Classification.P2,
        "service": Classification.P2,
        "branch": Classification.P2,
        "start_at": Classification.P2,
        "practitioner_id": Classification.P2,
        "status": Classification.P2,
        "notes": Classification.P3,
    }
    executor = FakeToolExecutor(payload, tags)
    runtime = replace(env.runtime, tool_executor=executor)
    state = {
        **initial_state(call_id="C", channel="text", turn_text="sí"),
        "identity": _verified_identity(),
        "approved_calls": [
            {
                "id": "call_1",
                "name": "book_appointment",
                "args": {
                    "service": "LIM",
                    "branch": "URD",
                    "start_at": "2026-12-02T08:00:00-05:00",
                },
            }
        ],
    }
    update = await execute_tools_node(state, Runtime(context=runtime))
    assert executor.calls
    assert "agendada" in (update["reply_override"] or "")
    tool_messages = [m for m in update["messages"] if isinstance(m, ToolMessage)]
    assert len(tool_messages) == 1
    assert "alergia" not in str(tool_messages[0].content)
    assert update["tool_calls_total"] == 1
    assert update["approved_calls"] == []


async def test_respond_blocks_a_foreign_cedula_and_appends_the_reply(tmp_path) -> None:
    env = make_graph_env(tmp_path, [])
    state = {
        **initial_state(call_id="C", channel="text", turn_text="hola"),
        "reply": "El teléfono de otro paciente es 1710034065.",
    }
    update = await respond_node(state, _runtime(env))
    assert update["reply"] == SAFE_FALLBACK
    assert update["spoken_reply"] == SAFE_FALLBACK
    assert env.sink.blocked
    assert isinstance(update["messages"][0], AIMessage)


async def test_respond_formats_deterministic_replies_and_detects_goodbye(tmp_path) -> None:
    env = make_graph_env(tmp_path, [])
    state = {
        **initial_state(call_id="C", channel="text", turn_text="No, eso es todo. Gracias"),
        "reply_override": "Listo. Su cita quedó agendada.",
    }
    update = await respond_node(state, _runtime(env))
    assert update["reply"] == "Listo. Su cita quedó agendada."
    assert update["ended"] is True
    assert env.sink.sent[-1]["final"] is True
