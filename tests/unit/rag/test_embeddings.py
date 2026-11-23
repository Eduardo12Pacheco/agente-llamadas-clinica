"""Embedding adapters (D24, S39)."""

from __future__ import annotations

import json
import math

import httpx
import pytest
import respx

from clinic_voice_agent.adapters.embeddings.fake import FakeEmbedder
from clinic_voice_agent.adapters.embeddings.ollama import OllamaEmbedder
from clinic_voice_agent.adapters.embeddings.openai import OpenAIEmbedder
from clinic_voice_agent.adapters.llm.openai import MissingExtra

BASE_URL = "http://127.0.0.1:11434"
EMBED_URL = f"{BASE_URL}/api/embed"


async def test_fake_embedder_is_deterministic_and_normalised() -> None:
    embedder = FakeEmbedder(dim=64)
    first = await embedder.embed(["limpieza dental", "endodoncia"])
    second = await embedder.embed(["limpieza dental", "endodoncia"])
    assert first == second
    assert len(first) == 2
    assert len(first[0]) == 64
    norm = math.sqrt(sum(value * value for value in first[0]))
    assert norm == pytest.approx(1.0)
    assert first[0] != first[1]


async def test_fake_embedder_ignores_accents_and_case() -> None:
    embedder = FakeEmbedder(dim=64)
    upper = await embedder.embed(["LIMPIEZA DENTAL"])
    folded = await embedder.embed(["limpieza dental"])
    accented = await embedder.embed(["endodoncia"])
    plain = await embedder.embed(["endodoncia"])
    assert upper == folded
    assert accented == plain


async def test_fake_embedder_empty_text_is_a_zero_vector() -> None:
    embedder = FakeEmbedder(dim=8)
    [vector] = await embedder.embed([""])
    assert vector == [0.0] * 8


async def test_fake_embedder_dim_must_be_positive() -> None:
    with pytest.raises(ValueError, match="dimension"):
        FakeEmbedder(dim=0)


@respx.mock
async def test_ollama_embedder_request_shape_and_response() -> None:
    route = respx.post(EMBED_URL).mock(
        return_value=httpx.Response(
            200,
            json={"embeddings": [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]},
        )
    )
    embedder = OllamaEmbedder(base_url=BASE_URL, model="bge-m3", dim=3)
    vectors = await embedder.embed(["uno", "dos"])
    assert vectors == [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]
    body = json.loads(route.calls[0].request.content)
    assert body == {"model": "bge-m3", "input": ["uno", "dos"]}


@respx.mock
async def test_ollama_embedder_rejects_wrong_dimension() -> None:
    respx.post(EMBED_URL).mock(return_value=httpx.Response(200, json={"embeddings": [[0.1, 0.2]]}))
    embedder = OllamaEmbedder(base_url=BASE_URL, model="bge-m3", dim=3)
    with pytest.raises(ValueError, match="dimension"):
        await embedder.embed(["uno"])


@respx.mock
async def test_ollama_embedder_does_not_raise_httpx_into_callers() -> None:
    respx.post(EMBED_URL).mock(side_effect=httpx.ConnectError("refused"))
    embedder = OllamaEmbedder(base_url=BASE_URL, model="bge-m3", dim=3)
    with pytest.raises(RuntimeError, match="embedding"):
        await embedder.embed(["uno"])


async def test_openai_embedder_requires_a_key(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(MissingExtra, match="OPENAI_API_KEY"):
        await OpenAIEmbedder(model="text-embedding-3-small", dim=8).embed(["hola"])


async def test_openai_embedder_empty_input_builds_nothing() -> None:
    assert await OpenAIEmbedder(model="text-embedding-3-small", dim=8).embed([]) == []
