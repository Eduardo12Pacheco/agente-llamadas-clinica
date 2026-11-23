"""Ollama chat model adapter (D5, S39).

The adapter only builds LangChain runnables; the model itself is never imported
for its side effects, so tests can mock every HTTP call with ``respx``.
"""

from __future__ import annotations

import time
from collections.abc import Sequence

import httpx
from langchain_core.language_models import LanguageModelInput
from langchain_core.messages import AIMessage
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from langchain_ollama import ChatOllama

from clinic_voice_agent.domain.models import ModelInfo, ModelStatus

HEALTHCHECK_TIMEOUT_S = 3.0


def _model_names(payload: object) -> list[str]:
    if not isinstance(payload, dict):
        return []
    models = payload.get("models", [])
    if not isinstance(models, list):
        return []
    names: list[str] = []
    for item in models:
        if isinstance(item, dict) and isinstance(item.get("name"), str):
            names.append(item["name"])
    return names


class OllamaChatModelPort:
    """Builds ``ChatOllama`` runnables and reports local model availability."""

    def __init__(  # noqa: PLR0913 - explicit model configuration
        self,
        *,
        model: str,
        base_url: str = "http://127.0.0.1:11434",
        temperature: float = 0.2,
        num_ctx: int = 8192,
        timeout_s: float = 60.0,
        keep_alive: str = "30m",
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.temperature = temperature
        self.num_ctx = num_ctx
        self.timeout_s = timeout_s
        self.keep_alive = keep_alive

    def build(self, tools: Sequence[BaseTool]) -> Runnable[LanguageModelInput, AIMessage]:
        model = ChatOllama(
            model=self.model,
            base_url=self.base_url,
            temperature=self.temperature,
            num_ctx=self.num_ctx,
            keep_alive=self.keep_alive,
            client_kwargs={"timeout": self.timeout_s},
        )
        return model.bind_tools(list(tools))

    def describe(self) -> ModelInfo:
        return ModelInfo(provider="ollama", model=self.model, base_url=self.base_url)

    async def healthcheck(self) -> ModelStatus:
        started = time.monotonic()
        try:
            async with httpx.AsyncClient(timeout=HEALTHCHECK_TIMEOUT_S) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                response.raise_for_status()
                names = _model_names(response.json())
        except (httpx.HTTPError, ValueError) as exc:
            detail = (
                f"Ollama is unreachable at {self.base_url}: {exc}. "
                "Start it with: docker start ollama-agentes"
            )
            return ModelStatus(ok=False, detail=detail, latency_ms=self._elapsed_ms(started))
        latency = self._elapsed_ms(started)
        if self.model in names or f"{self.model}:latest" in names:
            return ModelStatus(
                ok=True, detail=f"{self.model} is available in Ollama", latency_ms=latency
            )
        detail = (
            f"model '{self.model}' is not available; run: "
            f"ollama pull {self.model} (or docker exec ollama-agentes ollama pull {self.model})"
        )
        return ModelStatus(ok=False, detail=detail, latency_ms=latency)

    @staticmethod
    def _elapsed_ms(started: float) -> float:
        return round((time.monotonic() - started) * 1000, 3)


__all__ = ["OllamaChatModelPort"]
