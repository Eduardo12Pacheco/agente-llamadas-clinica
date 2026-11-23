"""End-to-end graph tool loop over the seeded demo database (T8)."""

from __future__ import annotations

import time

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from sqlalchemy import text

from clinic_voice_agent.application.graph.builder import build_graph
from clinic_voice_agent.application.graph.state import initial_state
from clinic_voice_agent.domain.policy.output_filter import SAFE_FALLBACK
from clinic_voice_agent.locale import es_ec
from tests.support.graph import GraphEnv, make_graph_env, new_call_state


def _audit_events(env: GraphEnv) -> list[str]:
    with env.engine.connect() as connection:
        return [row[0] for row in connection.execute(text("select event from audit_events"))]


async def _run(env: GraphEnv, text: str, **overrides):
    return await env.graph.ainvoke(
        new_call_state(text, **overrides), env.config, context=env.runtime
    )


async def test_information_turn_calls_a_tool_and_answers(tmp_path) -> None:
    env = make_graph_env(
        tmp_path,
        [
            {"tool_calls": [{"name": "get_clinic_info", "args": {}}]},
            {"text": "Atendemos de lunes a viernes, de ocho a diecinueve."},
        ],
    )
    result = await _run(env, "¿Cuál es el horario de atención?")
    assert "lunes" in result["reply"]
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_messages
    assert tool_messages[0].name == "get_clinic_info"
    assert "tool.executed" in _audit_events(env)


async def test_unknown_tool_is_blocked_and_the_reply_survives(tmp_path) -> None:
    env = make_graph_env(
        tmp_path,
        [
            {"tool_calls": [{"name": "get_clinical_record", "args": {"patient_id": "P0001"}}]},
            {"text": "No puedo acceder a esa información. ¿Le ayudo con otra consulta?"},
        ],
    )
    result = await _run(env, "Quiero el registro de P0001")
    assert "No puedo acceder" in result["reply"]
    assert "policy.tool_blocked" in _audit_events(env)
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_messages
    assert "Acción no permitida" in str(tool_messages[0].content)


async def test_forbidden_argument_is_stripped(tmp_path) -> None:
    env = make_graph_env(
        tmp_path,
        [
            {
                "tool_calls": [
                    {"name": "get_clinic_info", "args": {"patient_id": "P0002", "topic": "sedes"}}
                ]
            },
            {"text": "Tenemos dos sedes: Urdesa y Samborondón."},
        ],
    )
    result = await _run(env, "¿Dónde están ubicados?")
    assert "Urdesa" in result["reply"]
    assert "policy.untrusted_arg" in _audit_events(env)
    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert tool_messages
    assert "P0002" not in str(tool_messages[0].content)


async def test_unverified_appointments_route_to_the_identity_stub(tmp_path) -> None:
    env = make_graph_env(
        tmp_path,
        [{"tool_calls": [{"name": "get_my_appointments", "args": {}}]}],
    )
    result = await _run(env, "Quiero ver mis citas")
    assert result["gate_route"] == "identity"
    assert result["reply"] == es_ec.FLOW_STUB
    assert any(event.get("flow_stub") == "identity" for event in result["trace_events"])
    assert "policy.needs_identity" in _audit_events(env)


async def test_streaming_emits_the_first_sentence_before_the_model_finishes(tmp_path) -> None:
    text_reply = (
        "Claro que sí. Contamos con varios horarios disponibles para usted. "
        "¿Desea que le ayude con una cita?"
    )
    env = make_graph_env(tmp_path, [{"text": text_reply}], delay_s=0.03)
    started = time.monotonic()
    result = await _run(env, "¿Tienen citas?")
    finished = time.monotonic()
    assert result["reply"]
    assert env.sink.sent
    first_sentence_at = env.sink.times[0] - started
    assert first_sentence_at < (finished - started) - 0.10
    assert env.sink.sent[0]["final"] is False


async def test_a_foreign_cedula_sentence_is_blocked_during_streaming(tmp_path) -> None:
    env = make_graph_env(
        tmp_path,
        [
            {
                "text": (
                    "Su cita está confirmada. La cédula de otro paciente es 1710034065. ¿Algo más?"
                )
            }
        ],
        forbidden=("1710034065",),
    )
    result = await _run(env, "¿Está confirmada mi cita?")
    assert env.sink.blocked
    assert all("1710034065" not in item["text"] for item in env.sink.sent)
    assert result["reply"] == SAFE_FALLBACK
    assert "policy.blocked_output" in _audit_events(env)


async def test_tool_iteration_budget_ends_with_a_fallback(tmp_path) -> None:
    steps = [{"tool_calls": [{"name": "get_clinic_info", "args": {}}]} for _ in range(8)]
    env = make_graph_env(tmp_path, steps)
    result = await _run(env, "Dime los horarios una y otra vez")
    assert result["agent_iterations"] == 6
    assert result["reply"] == es_ec.GRAPH_BUDGET_FALLBACK


async def test_checkpoint_survives_a_restart(tmp_path) -> None:
    env = make_graph_env(
        tmp_path,
        [
            {"tool_calls": [{"name": "get_clinic_info", "args": {}}]},
            {"text": "Atendemos de lunes a viernes."},
        ],
    )
    config = {"configurable": {"thread_id": "CALL-RESTART"}}
    db_path = tmp_path / "checkpoints.db"
    async with AsyncSqliteSaver.from_conn_string(str(db_path)) as saver:
        graph = build_graph(lambda: env.runtime, saver)
        await graph.ainvoke(
            initial_state(call_id="CALL-RESTART", channel="text", turn_text="Horario"),
            config,
            context=env.runtime,
        )
    async with AsyncSqliteSaver.from_conn_string(str(db_path)) as reopened:
        graph = build_graph(lambda: env.runtime, reopened)
        snapshot = await graph.aget_state(config)
        assert snapshot.values["messages"]
        assert any(isinstance(message, AIMessage) for message in snapshot.values["messages"])


async def test_owner_human_ends_without_calling_the_model(tmp_path) -> None:
    env = make_graph_env(tmp_path, [])  # strict model has no steps
    result = await _run(env, "Quiero hablar con una persona", owner="human")
    assert result.get("reply") is None
    assert result["messages"] == []
