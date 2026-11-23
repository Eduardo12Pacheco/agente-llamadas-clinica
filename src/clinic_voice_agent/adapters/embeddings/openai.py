"""Optional OpenAI embeddings adapter (extra ``[openai]``, D24).

The key follows the same resolution order as the chat adapter: explicit
argument, local secret store, then ``OPENAI_API_KEY``. It is never logged.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence

from pydantic import SecretStr

from clinic_voice_agent.adapters.llm.openai import SECRET_NAME, MissingExtra
from clinic_voice_agent.application.ports import SecretStore


class OpenAIEmbedder:
    """Embedding adapter built on ``langchain-openai`` (imported lazily)."""

    def __init__(
        self,
        *,
        model: str,
        dim: int = 1024,
        api_key: str | None = None,
        secret_store: SecretStore | None = None,
        env: Mapping[str, str] | None = None,
    ) -> None:
        if dim <= 0:
            raise ValueError("embedding dimension must be positive")
        self.dim = dim
        self.model = model
        self._api_key = api_key
        self._secret_store = secret_store
        self._env = env if env is not None else os.environ

    def _resolve_key(self) -> str:
        key = self._api_key
        if not key and self._secret_store is not None:
            key = self._secret_store.get(SECRET_NAME)
        if not key:
            key = self._env.get("OPENAI_API_KEY")
        if not key:
            raise MissingExtra("OPENAI_API_KEY is not configured")
        return key

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        key = self._resolve_key()
        try:
            from langchain_openai import OpenAIEmbeddings  # noqa: PLC0415 - optional extra
        except ImportError as exc:  # pragma: no cover - depends on the environment
            raise MissingExtra(
                "the OpenAI adapter needs the optional extra: "
                "pip install 'agente-llamadas-clinica[openai]'"
            ) from exc
        embedder = OpenAIEmbeddings(
            model=self.model, openai_api_key=SecretStr(key), dimensions=self.dim
        )
        vectors = await embedder.aembed_documents(list(texts))
        for vector in vectors:
            if len(vector) != self.dim:
                raise ValueError("embedding dimension mismatch")
        return vectors


__all__ = ["OpenAIEmbedder"]
