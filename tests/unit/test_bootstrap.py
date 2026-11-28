"""Composition root builders added by T6."""

from __future__ import annotations

from pathlib import Path

import pytest

from clinic_voice_agent.adapters.audio.energy_vad import EnergyVad
from clinic_voice_agent.adapters.audio.fake_tts import FakeTts
from clinic_voice_agent.adapters.audio.faster_whisper_stt import FasterWhisperStt
from clinic_voice_agent.adapters.audio.piper_http_tts import PiperHttpTts
from clinic_voice_agent.adapters.audio.silero_vad import SileroVad
from clinic_voice_agent.adapters.embeddings.fake import FakeEmbedder
from clinic_voice_agent.adapters.llm.fake import FakeChatModelPort, ScriptExhausted
from clinic_voice_agent.adapters.persistence.db import make_engine
from clinic_voice_agent.application.rag.retriever import HybridKnowledgeSearch
from clinic_voice_agent.bootstrap import (
    build_chat_model,
    build_embedder,
    build_knowledge,
    build_stt,
    build_tts,
    build_vad,
)
from clinic_voice_agent.config import Settings
from tests.support.capabilities import SQLITE_VEC_SKIP_REASON, sqlite_vec_loadable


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


@pytest.mark.skipif(not sqlite_vec_loadable(), reason=SQLITE_VEC_SKIP_REASON)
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


def test_build_stt_fake_reads_the_transcript_script(tmp_path: Path) -> None:
    script = tmp_path / "stt.txt"
    script.write_text("# caller lines\nHola, buenos días.\n\nQuiero una cita.\n", encoding="utf-8")
    settings = Settings(home=tmp_path, stt_provider="fake", stt_script=script)
    port = build_stt(settings)
    transcript = port.transcribe_sync(b"\x00\x00")  # type: ignore[attr-defined]
    assert transcript.text == "Hola, buenos días."


def test_build_stt_faster_whisper_does_not_load_the_model(tmp_path: Path) -> None:
    port = build_stt(Settings(home=tmp_path, stt_provider="faster-whisper", stt_model="tiny"))
    assert isinstance(port, FasterWhisperStt)
    assert port.describe().model == "tiny"
    assert port.describe().loaded is False


def test_build_tts_fake_and_piper(tmp_path: Path) -> None:
    fake = build_tts(Settings(home=tmp_path, tts_engine="fake"))
    assert isinstance(fake, FakeTts)
    piper = build_tts(Settings(home=tmp_path, tts_engine="piper-http"))
    assert isinstance(piper, PiperHttpTts)
    assert piper.describe().voice == "es_ES-davefx-medium"


def test_build_vad_uses_silero_and_falls_back(tmp_path: Path) -> None:
    settings = Settings(home=tmp_path)
    assert isinstance(build_vad(settings), SileroVad)
    assert isinstance(build_vad(settings, model_path=tmp_path / "missing.onnx"), EnergyVad)
