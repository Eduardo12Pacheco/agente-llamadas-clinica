"""Deterministic scripted chat model (D5, S39)."""

from __future__ import annotations

import asyncio
import json
import time

import pytest
from langchain_core.messages import HumanMessage, ToolMessage
from langchain_core.tools import tool

from clinic_voice_agent.adapters.llm.fake import (
    FakeChatModelPort,
    ScriptedChatModel,
    ScriptExhausted,
    load_script,
)


def test_bind_tools_returns_a_usable_runnable() -> None:
    model = ScriptedChatModel(steps=[{"tool_calls": [{"name": "get_price", "args": {"x": 1}}]}])
    bound = model.bind_tools([])
    result = bound.invoke("hola")
    assert result.tool_calls[0]["name"] == "get_price"


def test_text_reply_and_usage_metadata() -> None:
    model = ScriptedChatModel(steps=[{"text": "La limpieza cuesta cuarenta dólares."}])
    result = model.invoke("¿cuánto cuesta?")
    assert result.content == "La limpieza cuesta cuarenta dólares."
    assert result.tool_calls == []
    assert result.usage_metadata is not None
    assert result.usage_metadata["output_tokens"] == 5
    assert result.usage_metadata["total_tokens"] >= result.usage_metadata["output_tokens"]


async def test_streaming_aggregation_equals_invoke() -> None:
    text = "Con gusto. La limpieza dental cuesta cuarenta dólares."
    model = ScriptedChatModel(steps=[{"text": text}])
    chunks = [chunk async for chunk in model.astream([HumanMessage(content="hola")])]
    assert len(chunks) > 1
    aggregate = chunks[0]
    for chunk in chunks[1:]:
        aggregate += chunk
    assert aggregate.content == text


async def test_streaming_tool_calls() -> None:
    model = ScriptedChatModel(
        steps=[
            {
                "text": "Déjeme consultar.",
                "tool_calls": [{"name": "find_available_slots", "args": {"service": "LIM"}}],
            }
        ]
    )
    chunks = [chunk async for chunk in model.astream("hola")]
    aggregate = chunks[0]
    for chunk in chunks[1:]:
        aggregate += chunk
    assert aggregate.content == "Déjeme consultar."
    assert aggregate.tool_calls[0]["name"] == "find_available_slots"
    assert aggregate.tool_calls[0]["args"] == {"service": "LIM"}


def test_strict_exhaustion_raises() -> None:
    model = ScriptedChatModel(steps=[])
    with pytest.raises(ScriptExhausted):
        model.invoke("hola")


def test_non_strict_exhaustion_returns_empty_message() -> None:
    model = ScriptedChatModel(steps=[], strict=False)
    result = model.invoke("hola")
    assert result.content == ""
    assert result.tool_calls == []


def test_script_steps_are_consumed_in_order() -> None:
    model = ScriptedChatModel(steps=[{"text": "uno"}, {"text": "dos"}])
    assert model.invoke("x").content == "uno"
    assert model.invoke("x").content == "dos"


def test_slot_templating_from_latest_tool_message() -> None:
    tool_message = ToolMessage(
        content=json.dumps(
            {
                "slots": [
                    {"slot_id": "SLOT-A"},
                    {"slot_id": "SLOT-B"},
                ]
            }
        ),
        tool_call_id="call-1",
        name="find_available_slots",
    )
    model = ScriptedChatModel(
        steps=[
            {
                "tool_calls": [
                    {"name": "book_appointment", "args": {"slot_id": "$slot[0]"}},
                    {"name": "book_appointment", "args": {"slot_id": "$slot[1]"}},
                ]
            }
        ]
    )
    result = model.invoke([HumanMessage(content="dale"), tool_message])
    assert result.tool_calls[0]["args"] == {"slot_id": "SLOT-A"}
    assert result.tool_calls[1]["args"] == {"slot_id": "SLOT-B"}


def test_appointment_templating_from_latest_tool_message() -> None:
    tool_message = ToolMessage(
        content=json.dumps({"appointments": [{"id": "A0001"}, {"id": "A0002"}]}),
        tool_call_id="call-2",
        name="get_my_appointments",
    )
    model = ScriptedChatModel(
        steps=[
            {"tool_calls": [{"name": "cancel_appointment", "args": {"appointment_id": "$appt[0]"}}]}
        ]
    )
    result = model.invoke([tool_message])
    assert result.tool_calls[0]["args"] == {"appointment_id": "A0001"}


def test_missing_template_source_leaves_placeholder() -> None:
    model = ScriptedChatModel(
        steps=[{"tool_calls": [{"name": "book_appointment", "args": {"slot_id": "$slot[0]"}}]}]
    )
    assert model.invoke("hola").tool_calls[0]["args"] == {"slot_id": "$slot[0]"}


def test_load_script_accepts_list_steps(tmp_path) -> None:
    path = tmp_path / "script.yaml"
    path.write_text(
        "- text: hola\n- tool_calls:\n    - name: get_price\n      args: {service: LIM}\n"
    )
    assert load_script(path) == [
        {"text": "hola"},
        {"tool_calls": [{"name": "get_price", "args": {"service": "LIM"}}]},
    ]


@pytest.mark.parametrize("key", ["steps", "llm", "turns"])
def test_load_script_accepts_mapping_with_steps(tmp_path, key: str) -> None:
    path = tmp_path / "script.yaml"
    path.write_text(f"{key}:\n  - text: hola\n")
    assert load_script(path) == [{"text": "hola"}]


def test_load_script_flattens_turn_lists(tmp_path) -> None:
    path = tmp_path / "script.yaml"
    path.write_text("turns:\n  - - text: uno\n  - - tool_calls: []\n")
    assert load_script(path) == [{"text": "uno"}, {"tool_calls": []}]


def test_load_script_rejects_invalid_content(tmp_path) -> None:
    path = tmp_path / "script.yaml"
    path.write_text("text: not a list\n")
    with pytest.raises(ValueError, match="steps list"):
        load_script(path)


def test_delay_parameter_is_applied() -> None:
    async def run() -> None:
        model = ScriptedChatModel(steps=[{"text": "uno dos"}], delay_s=0.05)
        async for _ in model.astream("hola"):
            pass

    started = time.monotonic()
    asyncio.run(run())
    assert time.monotonic() - started >= 0.09


async def test_fake_port_implements_the_chat_model_port() -> None:
    @tool
    def get_price(service: str) -> str:
        """Return a price."""
        return "40"

    port = FakeChatModelPort(
        steps=[{"tool_calls": [{"name": "get_price", "args": {"service": "LIM"}}]}]
    )
    runnable = port.build([get_price])
    result = await runnable.ainvoke("hola")
    assert result.tool_calls[0]["name"] == "get_price"
    assert port.describe().provider == "fake"
    status = await port.healthcheck()
    assert status.ok is True
