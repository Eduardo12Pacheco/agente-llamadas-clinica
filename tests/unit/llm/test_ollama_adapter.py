"""Ollama chat model adapter (D5, S39)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from clinic_voice_agent.adapters.llm.ollama import OllamaChatModelPort

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
BASE_URL = "http://127.0.0.1:11434"
TAGS_URL = f"{BASE_URL}/api/tags"
CHAT_URL = f"{BASE_URL}/api/chat"


def _byte_stream(path: Path) -> httpx.Response:
    return httpx.Response(
        200,
        content=path.read_bytes(),
        headers={"content-type": "application/x-ndjson"},
    )


def test_describe_has_no_secret() -> None:
    port = OllamaChatModelPort(model="qwen2.5:7b-instruct", base_url=BASE_URL)
    info = port.describe()
    assert info.provider == "ollama"
    assert info.model == "qwen2.5:7b-instruct"
    assert info.base_url == BASE_URL


@respx.mock
async def test_healthcheck_ok_when_model_is_listed() -> None:
    respx.get(TAGS_URL).mock(
        return_value=httpx.Response(
            200, json={"models": [{"name": "qwen2.5:7b-instruct"}, {"name": "bge-m3:latest"}]}
        )
    )
    status = await OllamaChatModelPort(model="qwen2.5:7b-instruct", base_url=BASE_URL).healthcheck()
    assert status.ok is True
    assert "available" in status.detail
    assert status.latency_ms >= 0


@respx.mock
async def test_healthcheck_missing_model_gives_pull_command() -> None:
    respx.get(TAGS_URL).mock(return_value=httpx.Response(200, json={"models": []}))
    status = await OllamaChatModelPort(model="qwen2.5:7b-instruct", base_url=BASE_URL).healthcheck()
    assert status.ok is False
    assert "ollama pull qwen2.5:7b-instruct" in status.detail


@respx.mock
async def test_healthcheck_connection_error_does_not_raise() -> None:
    respx.get(TAGS_URL).mock(side_effect=httpx.ConnectError("refused"))
    status = await OllamaChatModelPort(model="qwen2.5:7b-instruct", base_url=BASE_URL).healthcheck()
    assert status.ok is False
    assert "unreachable" in status.detail.lower()


@respx.mock
async def test_request_body_carries_model_options_and_tools() -> None:
    route = respx.post(CHAT_URL).mock(
        return_value=_byte_stream(FIXTURES / "ollama_chat_stream.ndjson")
    )
    port = OllamaChatModelPort(
        model="qwen2.5:7b-instruct",
        base_url=BASE_URL,
        temperature=0.2,
        num_ctx=4096,
        timeout_s=20,
    )
    await port.build([]).ainvoke("¿Cuánto cuesta la limpieza?")
    body = json.loads(route.calls[0].request.content)
    assert body["model"] == "qwen2.5:7b-instruct"
    assert body["stream"] is True
    assert body["options"] == {"num_ctx": 4096, "temperature": 0.2}
    assert body["keep_alive"] == "30m"
    assert body["messages"] == [{"role": "user", "content": "¿Cuánto cuesta la limpieza?"}]


@respx.mock
async def test_invoke_and_stream_agree() -> None:
    respx.post(CHAT_URL).mock(
        side_effect=[
            _byte_stream(FIXTURES / "ollama_chat_stream.ndjson"),
            _byte_stream(FIXTURES / "ollama_chat_stream.ndjson"),
        ]
    )
    runnable = OllamaChatModelPort(model="qwen2.5:7b-instruct", base_url=BASE_URL).build([])
    invoked = await runnable.ainvoke("hola")
    chunks = [chunk async for chunk in runnable.astream("hola")]
    aggregate = chunks[0]
    for chunk in chunks[1:]:
        aggregate += chunk
    assert invoked.content == aggregate.content == "La limpieza dental cuesta cuarenta dólares."
    assert invoked.usage_metadata == aggregate.usage_metadata
    assert invoked.usage_metadata == {
        "input_tokens": 14,
        "output_tokens": 9,
        "total_tokens": 23,
    }


@respx.mock
async def test_tool_call_fixture_is_parsed() -> None:
    respx.post(CHAT_URL).mock(return_value=_byte_stream(FIXTURES / "ollama_tool_call.ndjson"))
    result = (
        await OllamaChatModelPort(model="qwen2.5:7b-instruct", base_url=BASE_URL)
        .build([])
        .ainvoke("precio")
    )
    assert result.tool_calls[0]["name"] == "get_price"
    assert result.tool_calls[0]["args"] == {"service": "LIM"}


def test_client_timeout_is_configurable() -> None:
    port = OllamaChatModelPort(model="m", base_url=BASE_URL, timeout_s=5)
    assert port.timeout_s == pytest.approx(5)
