"""OpenAI chat model adapter: lazy extra, key handling, mocked transport only (S39).

openai>=3 sends requests through ``httpx2`` (not ``httpx``), so respx cannot
intercept them; the async ``httpx2`` transport is replaced by a
``MockTransport`` that records every request and serves the fixture.
"""

from __future__ import annotations

import builtins
import json
from pathlib import Path

import httpx2
import pytest

from clinic_voice_agent.adapters.llm.openai import MissingExtra, OpenAIChatModelPort

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
FAKE_KEY = "sk-" + "test" + "x" * 24


class _FakeOpenAI:
    """Serves the chat fixture for ``OPENAI_URL`` and rejects any other request."""

    def __init__(self) -> None:
        self.requests: list[httpx2.Request] = []
        self._payload = json.loads((FIXTURES / "openai_chat.json").read_text(encoding="utf-8"))

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        assert request.method == "POST"
        assert str(request.url) == OPENAI_URL
        return httpx2.Response(200, json=self._payload)


@pytest.fixture
def fake_openai(monkeypatch: pytest.MonkeyPatch) -> _FakeOpenAI:
    fake = _FakeOpenAI()
    mock = httpx2.MockTransport(fake.handle)

    async def handle_async_request(
        self: httpx2.AsyncHTTPTransport, request: httpx2.Request
    ) -> httpx2.Response:
        return await mock.handle_async_request(request)

    monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", handle_async_request)
    return fake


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


async def test_invoke_with_mocked_transport(
    monkeypatch: pytest.MonkeyPatch, fake_openai: _FakeOpenAI
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", FAKE_KEY)
    port = OpenAIChatModelPort(model="gpt-demo", timeout_s=20)
    result = await port.build([]).ainvoke("¿Cuánto cuesta una limpieza?")
    assert result.content == "La limpieza dental cuesta cuarenta dólares."
    assert result.usage_metadata is not None
    assert result.usage_metadata["input_tokens"] == 12
    assert result.usage_metadata["output_tokens"] == 8
    assert result.usage_metadata["total_tokens"] == 20
    assert len(fake_openai.requests) == 1
    request = fake_openai.requests[0]
    assert request.headers["authorization"] == f"Bearer {FAKE_KEY}"
    body = json.loads(request.content)
    assert body["model"] == "gpt-demo"
    assert body["stream"] is False


async def test_secret_store_key_is_used(
    monkeypatch: pytest.MonkeyPatch, fake_openai: _FakeOpenAI
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    port = OpenAIChatModelPort(model="gpt-demo", secret_store=_Store(FAKE_KEY))
    result = await port.build([]).ainvoke("hola")
    assert result.content.startswith("La limpieza")
    assert len(fake_openai.requests) == 1
    assert fake_openai.requests[0].headers["authorization"] == f"Bearer {FAKE_KEY}"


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
