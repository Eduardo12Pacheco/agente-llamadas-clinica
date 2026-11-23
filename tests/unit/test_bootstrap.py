"""Composition root builders added by T6."""

from __future__ import annotations

from pathlib import Path

import pytest

from clinic_voice_agent.adapters.embeddings.fake import FakeEmbedder
from clinic_voice_agent.adapters.llm.fake import FakeChatModelPort, ScriptExhausted
from clinic_voice_agent.adapters.persistence.db import make_engine
from clinic_voice_agent.application.rag.retriever import HybridKnowledgeSearch
from clinic_voice_agent.bootstrap import build_chat_model, build_embedder, build_knowledge
from clinic_voice_agent.config import Settings


def test_build_fake_chat_model_from_script(tmp_path: Path) -> None:
    script = tmp_path / "script.yaml"
    script.write_text("- text: hola desde el guion\n", encoding="utf-8")
    settings = Settings(home=tmp_path, llm_provider="fake", llm_script=script)
    port = build_chat_model(settings)
    assert isinstance(port, FakeChatModelPort)
    assert port.describe().provider == "fake"
    assert port.build([]).invoke("x").content == "hola desde el guion"


def test_build_fake_chat_model_without_script_is_strict(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path, llm_provider="fake")
    with pytest.raises(ScriptExhausted):
        build_chat_model(settings).build([]).invoke("x")


def test_build_ollama_and_openai_ports(tmp_path: Path) -> None:
    ollama = build_chat_model(Settings(home=tmp_path, llm_provider="ollama"))
    assert ollama.describe().provider == "ollama"
    assert ollama.describe().model == "qwen2.5:7b-instruct"
    openai = build_chat_model(
        Settings(home=tmp_path, llm_provider="openai", openai_model="gpt-demo")
    )
    assert openai.describe().provider == "openai"


def test_build_embedder_fake(tmp_path: Path) -> None:
    embedder = build_embedder(Settings(home=tmp_path, embed_provider="fake", embed_dim=16))
    assert isinstance(embedder, FakeEmbedder)
    assert embedder.dim == 16


async def test_build_knowledge_ingests_both_indexes(tmp_path: Path) -> None:
    engine = make_engine(tmp_path)
    settings = Settings(home=tmp_path, embed_provider="fake", embed_dim=64)
    bundle = await build_knowledge(settings, engine)
    assert bundle.summary.documents == 16
    assert bundle.vec_enabled is True
    public_hits = await bundle.public.search("horario de atención", k=3)
    assert public_hits
    internal_hits = await HybridKnowledgeSearch(bundle.internal_index).search(
        "protocolo de recepción", k=3
    )
    assert internal_hits[0].doc_id == "protocolo-recepcion"
    # Idempotent: a second build skips every unchanged document.
    again = await build_knowledge(settings, engine)
    assert again.summary.skipped == 16
    assert again.summary.documents == 0


async def test_build_knowledge_can_skip_ingestion(tmp_path: Path) -> None:
    engine = make_engine(tmp_path)
    settings = Settings(home=tmp_path, embed_provider="fake", embed_dim=64)
    bundle = await build_knowledge(settings, engine, ingest=False)
    assert bundle.summary.documents == 0
    assert await bundle.public.search("horario", k=3) == []
