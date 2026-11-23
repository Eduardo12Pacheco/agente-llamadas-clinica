"""Contract tests shared by every ChatModelPort adapter (S39).

The scripted fake is the deterministic CI model; the Ollama adapter is exercised
against committed NDJSON fixtures through ``respx`` (no network).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest
import respx

from clinic_voice_agent.adapters.llm.fake import FakeChatModelPort
from clinic_voice_agent.adapters.llm.ollama import OllamaChatModelPort
from clinic_voice_agent.application.ports import ChatModelPort

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
BASE_URL = "http://127.0.0.1:11434"


@dataclass
class _Case:
    port: ChatModelPort
    router: respx.MockRouter | None = None


def _fake_case(steps: list[dict]) -> _Case:
    return _Case(port=FakeChatModelPort(steps=steps))


def _ollama_case(fixture: str) -> _Case:
    router = respx.mock(assert_all_called=False)
    router.post(f"{BASE_URL}/api/chat").mock(
        return_value=httpx.Response(
            200,
            content=(FIXTURES / fixture).read_bytes(),
            headers={"content-type": "application/x-ndjson"},
        )
    )
    port = OllamaChatModelPort(model="qwen2.5:7b-instruct", base_url=BASE_URL)
    return _Case(port=port, router=router)


def _case(name: str) -> _Case:
    if name == "fake":
        return _fake_case([{"text": "La limpieza dental cuesta cuarenta dólares."}])
    return _ollama_case("ollama_chat_stream.ndjson")


def _tool_case(name: str) -> _Case:
    if name == "fake":
        return _fake_case([{"tool_calls": [{"name": "get_price", "args": {"service": "LIM"}}]}])
    return _ollama_case("ollama_tool_call.ndjson")


@pytest.mark.parametrize("name", ["fake", "ollama"])
async def test_text_reply_contract(name: str) -> None:
    case = _case(name)
    if case.router is not None:
        with case.router:
            result = await case.port.build([]).ainvoke("¿Cuánto cuesta la limpieza?")
    else:
        result = await case.port.build([]).ainvoke("¿Cuánto cuesta la limpieza?")
    assert result.content == "La limpieza dental cuesta cuarenta dólares."
    assert result.tool_calls == []
    assert result.usage_metadata is not None
    assert result.usage_metadata["input_tokens"] > 0
    assert result.usage_metadata["output_tokens"] > 0
    assert result.usage_metadata["total_tokens"] == (
        result.usage_metadata["input_tokens"] + result.usage_metadata["output_tokens"]
    )
    assert case.port.describe().provider in {"fake", "ollama"}


@pytest.mark.parametrize("name", ["fake", "ollama"])
async def test_tool_call_contract(name: str) -> None:
    case = _tool_case(name)
    if case.router is not None:
        with case.router:
            result = await case.port.build([]).ainvoke("precio de la limpieza")
    else:
        result = await case.port.build([]).ainvoke("precio de la limpieza")
    assert result.tool_calls[0]["name"] == "get_price"
    assert result.tool_calls[0]["args"] == {"service": "LIM"}
    assert result.tool_calls[0]["id"]
    assert result.usage_metadata is not None


@pytest.mark.parametrize("name", ["fake", "ollama"])
async def test_healthcheck_contract_never_raises(name: str) -> None:
    if name == "fake":
        status = await FakeChatModelPort(steps=[]).healthcheck()
    else:
        with respx.mock:
            respx.get(f"{BASE_URL}/api/tags").mock(
                return_value=httpx.Response(200, json={"models": [{"name": "qwen2.5:7b-instruct"}]})
            )
            status = await OllamaChatModelPort(
                model="qwen2.5:7b-instruct", base_url=BASE_URL
            ).healthcheck()
    assert status.ok is True
    assert isinstance(status.detail, str)
