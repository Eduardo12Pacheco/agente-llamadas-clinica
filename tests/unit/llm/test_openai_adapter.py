"""OpenAI chat model adapter: lazy extra, key handling, respx only (S39)."""

from __future__ import annotations

import builtins
import json
from pathlib import Path

import httpx
import pytest
import respx

from clinic_voice_agent.adapters.llm.openai import MissingExtra, OpenAIChatModelPort

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
FAKE_KEY = "sk-" + "test" + "x" * 24


class _Store:
    def __init__(self, value: str | None) -> None:
        self.value = value

    def get(self, name: str) -> str | None:
        return self.value if name == "openai_api_key" else None

    def set(self, name: str, value: str) -> None:  # pragma: no cover - protocol compliance
        self.value = value

    def configured(self, name: str) -> bool:
        return name == "openai_api_key" and self.value is not None


def test_missing_key_raises_actionable_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    port = OpenAIChatModelPort(model="gpt-demo")
    with pytest.raises(MissingExtra, match="OPENAI_API_KEY"):
        port.build([])


def test_describe_never_contains_the_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    port = OpenAIChatModelPort(model="gpt-demo")
    assert port.describe().provider == "openai"
    assert port.describe().model == "gpt-demo"
    assert FAKE_KEY not in repr(port.describe())


async def test_healthcheck_reports_key_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    status = await OpenAIChatModelPort(model="gpt-demo").healthcheck()
    assert status.ok is True
    assert "configured" in status.detail


async def test_healthcheck_reports_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    status = await OpenAIChatModelPort(model="gpt-demo").healthcheck()
    assert status.ok is False
    assert "not configured" in status.detail


@respx.mock
async def test_invoke_with_respx_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    route = respx.post(OPENAI_URL).mock(
        return_value=httpx.Response(
            200, json=json.loads((FIXTURES / "openai_chat.json").read_text(encoding="utf-8"))
        )
    )
    port = OpenAIChatModelPort(model="gpt-demo", timeout_s=20)
    result = await port.build([]).ainvoke("¿Cuánto cuesta una limpieza?")
    assert result.content == "La limpieza dental cuesta cuarenta dólares."
    assert result.usage_metadata is not None
    assert result.usage_metadata["input_tokens"] == 12
    assert result.usage_metadata["output_tokens"] == 8
    assert result.usage_metadata["total_tokens"] == 20
    request = route.calls[0].request
    assert request.headers["authorization"] == f"Bearer {FAKE_KEY}"
    body = json.loads(request.content)
    assert body["model"] == "gpt-demo"
    assert body["stream"] is False


@respx.mock
async def test_secret_store_key_is_used(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    respx.post(OPENAI_URL).mock(
        return_value=httpx.Response(
            200, json=json.loads((FIXTURES / "openai_chat.json").read_text(encoding="utf-8"))
        )
    )
    port = OpenAIChatModelPort(model="gpt-demo", secret_store=_Store(FAKE_KEY))
    result = await port.build([]).ainvoke("hola")
    assert result.content.startswith("La limpieza")


def test_missing_openai_extra_raises_actionable_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    real_import = builtins.__import__

    def fake_import(name: str, *args: object, **kwargs: object) -> object:
        if name == "langchain_openai":
            raise ImportError("no module")
        return real_import(name, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(MissingExtra, match=r"\[openai\]"):
        OpenAIChatModelPort(model="gpt-demo").build([])
