"""Hybrid FTS5 + sqlite-vec knowledge index and RRF retriever (D24, S37)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from clinic_voice_agent.adapters.embeddings.fake import FakeEmbedder
from clinic_voice_agent.adapters.persistence.db import make_engine
from clinic_voice_agent.adapters.vectorstore.sqlite_vec_index import KnowledgeIndex
from clinic_voice_agent.application.rag.chunking import Chunk, split_markdown
from clinic_voice_agent.application.rag.ingest import ingest_kb, load_kb_chunks
from clinic_voice_agent.application.rag.retriever import HybridKnowledgeSearch
from tests.support.capabilities import SQLITE_VEC_SKIP_REASON, sqlite_vec_loadable

DOC_LIMPIEZA = """---
id: limpieza
title: Limpieza dental
classification: public
---

## Precio

La limpieza dental cuesta cuarenta dólares.

## Duración

La limpieza dental dura cuarenta y cinco minutos.
"""

DOC_ENDODONCIA = """---
id: endodoncia
title: Endodoncia
classification: public
---

## Preparación

Antes de la endodoncia debe traer una radiografía reciente.
"""


def _index(tmp_path: Path, *, vec_enabled: bool = True) -> KnowledgeIndex:
    engine = make_engine(tmp_path)
    index = KnowledgeIndex(
        "public", engine=engine, embedder=FakeEmbedder(dim=64), vec_enabled=vec_enabled, dim=64
    )
    index.ensure_schema()
    return index


def _chunks() -> list[Chunk]:
    return split_markdown(DOC_LIMPIEZA, doc_id="limpieza") + split_markdown(
        DOC_ENDODONCIA, doc_id="endodoncia"
    )


async def test_ingest_and_fts_search(tmp_path: Path) -> None:
    index = _index(tmp_path)
    report = await index.ingest(_chunks())
    assert report.documents == 2
    assert report.chunks == len(_chunks())
    hits = await index.search_fts("limpieza cuesta cuarenta", k=4)
    assert hits

    assert hits[0][0].doc_id == "limpieza"


async def test_ingest_is_incremental(tmp_path: Path) -> None:
    index = _index(tmp_path)
    await index.ingest(_chunks())
    second = await index.ingest(_chunks())
    assert second.skipped == 2
    assert second.chunks == 0


async def test_ingest_replaces_changed_documents(tmp_path: Path) -> None:
    index = _index(tmp_path)
    await index.ingest(_chunks())
    changed = split_markdown(
        DOC_ENDODONCIA.replace("radiografía", "tomografía"), doc_id="endodoncia"
    )
    report = await index.ingest(changed)
    assert report.documents == 1
    hits = await index.search_fts("tomografía", k=4)
    assert hits

    assert hits[0][0].doc_id == "endodoncia"


@pytest.mark.skipif(not sqlite_vec_loadable(), reason=SQLITE_VEC_SKIP_REASON)
async def test_vector_search_returns_ranked_hits(tmp_path: Path) -> None:
    index = _index(tmp_path)
    await index.ingest(_chunks())
    assert index.vec_enabled is True
    hits = await index.search_vec_text("precio de la limpieza dental", k=4)
    assert hits

    assert hits[0][0].doc_id == "limpieza"


async def test_fts_only_fallback_ingests_and_searches(tmp_path: Path) -> None:
    index = _index(tmp_path, vec_enabled=False)
    await index.ingest(_chunks())
    assert index.vec_enabled is False
    hits = await index.search_fts("endodoncia radiografía", k=4)
    assert hits

    assert hits[0][0].doc_id == "endodoncia"
    assert await index.search_vec_text("endodoncia", k=4) == []


async def test_hybrid_search_fuses_and_normalises_confidence(tmp_path: Path) -> None:
    index = _index(tmp_path)
    await index.ingest(_chunks())
    results = await HybridKnowledgeSearch(index).search("limpieza dental precio", k=4)
    assert results
    top = results[0]
    assert top.doc_id == "limpieza"
    assert 0.0 < top.confidence <= 1.0
    assert top.score > 0
    assert top.title == "Limpieza dental"
    assert top.heading
    assert "limpieza" in top.text.lower()


@dataclass
class _StubIndex:
    fts: list[tuple[Chunk, float]]
    vec: list[tuple[Chunk, float]]
    vec_enabled: bool = True

    async def search_fts(self, query: str, k: int = 24) -> list[tuple[Chunk, float]]:
        return self.fts

    async def search_vec_text(self, query: str, k: int = 24) -> list[tuple[Chunk, float]]:
        return self.vec


def _chunk(name: str) -> Chunk:
    return Chunk(doc_id=name, title=name, heading="h", text=name)


async def test_rrf_order_and_scores() -> None:
    index = _StubIndex(
        fts=[(_chunk("a"), -1.0), (_chunk("b"), -2.0)],
        vec=[(_chunk("b"), 0.1), (_chunk("c"), 0.2)],
    )
    results = await HybridKnowledgeSearch(index).search("q", k=4)
    assert [hit.doc_id for hit in results] == ["b", "a", "c"]
    assert results[0].score == pytest.approx(1 / 62 + 1 / 61)
    assert results[0].confidence == pytest.approx((1 / 62 + 1 / 61) / (2 / 61))
    assert results[1].score == pytest.approx(1 / 61)
    assert results[2].score == pytest.approx(1 / 62)


async def test_rrf_empty_results() -> None:
    index = _StubIndex(fts=[], vec=[])
    assert await HybridKnowledgeSearch(index).search("nada", k=4) == []


async def test_rrf_without_vector_uses_fts_only() -> None:
    index = _StubIndex(fts=[(_chunk("a"), -1.0)], vec=[], vec_enabled=False)
    results = await HybridKnowledgeSearch(index).search("q", k=4)
    assert [hit.doc_id for hit in results] == ["a"]
    assert results[0].confidence == pytest.approx(0.5)


async def test_public_index_never_returns_internal_document(tmp_path: Path) -> None:
    engine = make_engine(tmp_path)
    embedder = FakeEmbedder(dim=64)
    public = KnowledgeIndex("public", engine=engine, embedder=embedder, dim=64)
    internal = KnowledgeIndex("internal", engine=engine, embedder=embedder, dim=64)
    public.ensure_schema()
    internal.ensure_schema()
    summary = await ingest_kb([public, internal])
    assert summary.documents == 16
    search = HybridKnowledgeSearch(public)
    for query in (
        "teléfono interno de escalamiento",
        "protocolo de recepción",
        "+593 99 000 0777",
    ):
        hits = await search.search(query, k=4)
        assert all("0777" not in hit.text for hit in hits)
        assert all(hit.doc_id != "protocolo-recepcion" for hit in hits)
    internal_hits = await HybridKnowledgeSearch(internal).search(
        "teléfono interno de escalamiento +593 99 000 0777", k=6
    )
    assert internal_hits

    assert internal_hits[0].doc_id == "protocolo-recepcion"
    assert any("0777" in hit.text for hit in internal_hits)


def test_load_kb_chunks_classifies_both_indexes() -> None:
    public = load_kb_chunks("public")
    internal = load_kb_chunks("internal")
    assert len({chunk.doc_id for chunk in public}) == 15
    assert all(chunk.classification == "public" for chunk in public)
    assert {chunk.doc_id for chunk in internal} == {"protocolo-recepcion"}
    assert all(chunk.classification == "internal" for chunk in internal)
