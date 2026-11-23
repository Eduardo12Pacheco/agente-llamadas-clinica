"""Optional OpenAI chat model adapter (extra ``[openai]``, S39, D5).

The key is resolved at build time from (1) the explicit argument, (2) the local
secret store or (3) ``OPENAI_API_KEY``. It is never logged, echoed by the API or
included in :meth:`describe`.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence

from langchain_core.language_models import LanguageModelInput
from langchain_core.messages import AIMessage
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool
from pydantic import SecretStr

from clinic_voice_agent.application.ports import SecretStore
from clinic_voice_agent.domain.models import ModelInfo, ModelStatus

SECRET_NAME = "openai_api_key"  # noqa: S105 - key name, not a value


class MissingExtra(RuntimeError):
    """Raised when the optional OpenAI dependency or the key is missing."""


class OpenAIChatModelPort:
    """Builds ``ChatOpenAI`` runnables without importing the extra eagerly."""

    def __init__(
        self,
        *,
        model: str,
        api_key: str | None = None,
        secret_store: SecretStore | None = None,
        env: Mapping[str, str] | None = None,
        timeout_s: float = 60.0,
    ) -> None:
        self.model = model
        self._api_key = api_key
        self._secret_store = secret_store
        self._env = env if env is not None else os.environ
        self.timeout_s = timeout_s

    def _resolve_key(self) -> str:
        key = self._api_key
        if not key and self._secret_store is not None:
            key = self._secret_store.get(SECRET_NAME)
        if not key:
            key = self._env.get("OPENAI_API_KEY")
        if not key:
            raise MissingExtra(
                "OPENAI_API_KEY is not configured; set the environment variable or the "
                "write-only secret in Ajustes"
            )
        return key

    def build(self, tools: Sequence[BaseTool]) -> Runnable[LanguageModelInput, AIMessage]:
        key = self._resolve_key()
        try:
            from langchain_openai import ChatOpenAI  # noqa: PLC0415 - optional extra
        except ImportError as exc:  # pragma: no cover - depends on the environment
            raise MissingExtra(
                "the OpenAI adapter needs the optional extra: "
                "pip install 'agente-llamadas-clinica[openai]'"
            ) from exc
        model = ChatOpenAI(
            model=self.model,
            api_key=SecretStr(key),
            timeout=self.timeout_s,
        )
        return model.bind_tools(list(tools))

    def describe(self) -> ModelInfo:
        return ModelInfo(provider="openai", model=self.model)

    async def healthcheck(self) -> ModelStatus:
        try:
            self._resolve_key()
        except MissingExtra as exc:
            return ModelStatus(ok=False, detail=str(exc))
        return ModelStatus(ok=True, detail="OpenAI API key is configured")


__all__ = ["MissingExtra", "OpenAIChatModelPort"]
