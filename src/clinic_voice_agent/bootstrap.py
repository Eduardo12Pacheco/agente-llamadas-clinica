"""Partial composition root for T6: chat model, embedder and knowledge (S37/S39).

The rest of the bootstrap (services, graph, voice components) arrives in later
tasks; these builders are already the single place where settings turn into
concrete adapters.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.engine import Engine

from clinic_voice_agent.adapters.embeddings.fake import FakeEmbedder
from clinic_voice_agent.adapters.embeddings.ollama import OllamaEmbedder
from clinic_voice_agent.adapters.embeddings.openai import OpenAIEmbedder
from clinic_voice_agent.adapters.llm.fake import FakeChatModelPort, load_script
from clinic_voice_agent.adapters.llm.ollama import OllamaChatModelPort
from clinic_voice_agent.adapters.llm.openai import OpenAIChatModelPort
from clinic_voice_agent.adapters.vectorstore.sqlite_vec_index import KnowledgeIndex
from clinic_voice_agent.application.ports import (
    ChatModelPort,
    EmbeddingPort,
    KnowledgeSearchPort,
    SecretStore,
)
from clinic_voice_agent.application.rag.ingest import IngestSummary, ingest_kb
from clinic_voice_agent.application.rag.retriever import HybridKnowledgeSearch
from clinic_voice_agent.config import Settings


@dataclass(frozen=True, slots=True)
class KnowledgeBundle:
    """The two physically separate indexes and their ingestion summary."""

    public: KnowledgeSearchPort
    internal: KnowledgeSearchPort
    public_index: KnowledgeIndex
    internal_index: KnowledgeIndex
    summary: IngestSummary

    @property
    def vec_enabled(self) -> bool:
        return self.summary.vec_enabled


def build_chat_model(
    settings: Settings, *, secret_store: SecretStore | None = None
) -> ChatModelPort:
    """Build the configured chat model adapter."""
    if settings.llm_provider == "fake":
        steps = load_script(settings.llm_script) if settings.llm_script is not None else []
        return FakeChatModelPort(steps)
    if settings.llm_provider == "openai":
        if not settings.openai_model:
            raise ValueError("openai_model is required when llm_provider is openai")
        return OpenAIChatModelPort(
            model=settings.openai_model,
            secret_store=secret_store,
            timeout_s=settings.llm_timeout_s,
        )
    return OllamaChatModelPort(
        model=settings.llm_model,
        base_url=settings.ollama_url,
        temperature=settings.llm_temperature,
        num_ctx=settings.llm_num_ctx,
        timeout_s=settings.llm_timeout_s,
    )


def build_embedder(settings: Settings, *, secret_store: SecretStore | None = None) -> EmbeddingPort:
    """Build the configured embedding adapter."""
    if settings.embed_provider == "fake":
        return FakeEmbedder(dim=settings.embed_dim)
    if settings.embed_provider == "openai":
        return OpenAIEmbedder(
            model=settings.embed_model, dim=settings.embed_dim, secret_store=secret_store
        )
    return OllamaEmbedder(
        base_url=settings.ollama_url, model=settings.embed_model, dim=settings.embed_dim
    )


async def build_knowledge(
    settings: Settings,
    engine: Engine,
    *,
    embedder: EmbeddingPort | None = None,
    secret_store: SecretStore | None = None,
    ingest: bool = True,
) -> KnowledgeBundle:
    """Build both indexes and (incrementally) ingest the bundled knowledge base."""
    resolved = embedder or build_embedder(settings, secret_store=secret_store)
    public_index = KnowledgeIndex(
        "public", engine=engine, embedder=resolved, dim=settings.embed_dim
    )
    internal_index = KnowledgeIndex(
        "internal", engine=engine, embedder=resolved, dim=settings.embed_dim
    )
    public_index.ensure_schema()
    internal_index.ensure_schema()
    summary = (
        await ingest_kb([public_index, internal_index])
        if ingest
        else IngestSummary(documents=0, chunks=0, skipped=0, vec_enabled=public_index.vec_enabled)
    )
    return KnowledgeBundle(
        public=HybridKnowledgeSearch(public_index),
        internal=HybridKnowledgeSearch(internal_index),
        public_index=public_index,
        internal_index=internal_index,
        summary=summary,
    )


def resource_kb_root() -> Path:
    """Filesystem location of the bundled knowledge base (source checkouts)."""
    from importlib.resources import files  # noqa: PLC0415 - cheap, avoids import cost

    return Path(str(files("clinic_voice_agent") / "resources"))


__all__ = [
    "KnowledgeBundle",
    "build_chat_model",
    "build_embedder",
    "build_knowledge",
    "resource_kb_root",
]
