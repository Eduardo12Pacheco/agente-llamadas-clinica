"""Recall@3 on 20 fixed Spanish questions with the fake embedder + FTS (S37)."""

from __future__ import annotations

from pathlib import Path

import yaml

from clinic_voice_agent.adapters.embeddings.fake import FakeEmbedder
from clinic_voice_agent.adapters.persistence.db import make_engine
from clinic_voice_agent.adapters.vectorstore.sqlite_vec_index import KnowledgeIndex
from clinic_voice_agent.application.rag.ingest import ingest_kb
from clinic_voice_agent.application.rag.retriever import HybridKnowledgeSearch

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "kb_questions.yaml"


async def test_recall_at_3_is_at_least_ninety_percent(tmp_path: Path) -> None:
    engine = make_engine(tmp_path)
    embedder = FakeEmbedder(dim=64)
    public = KnowledgeIndex("public", engine=engine, embedder=embedder, dim=64)
    internal = KnowledgeIndex("internal", engine=engine, embedder=embedder, dim=64)
    public.ensure_schema()
    internal.ensure_schema()
    await ingest_kb([public, internal])

    questions = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))
    assert len(questions) == 20
    search = HybridKnowledgeSearch(public)
    misses: list[tuple[str, str, list[str]]] = []
    for item in questions:
        hits = await search.search(item["question"], k=3)
        doc_ids = [hit.doc_id for hit in hits]
        if not set(item["expected_docs"]) & set(doc_ids):
            misses.append((item["question"], item["expected_docs"], doc_ids))
    recall = (len(questions) - len(misses)) / len(questions)
    assert recall >= 0.9, misses
