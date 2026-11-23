"""Reciprocal Rank Fusion retriever over the hybrid knowledge index (D24)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from clinic_voice_agent.application.rag.chunking import Chunk
from clinic_voice_agent.domain.models import KbHit

RRF_K = 60
RRF_CANDIDATES = 24
MAX_CONFIDENCE_DENOMINATOR = RRF_K + 1


class SearchIndexPort(Protocol):
    """Read side of the knowledge index used by the retriever."""

    vec_enabled: bool

    async def search_fts(
        self, query: str, k: int = RRF_CANDIDATES
    ) -> list[tuple[Chunk, float]]: ...

    async def search_vec_text(
        self, query: str, k: int = RRF_CANDIDATES
    ) -> list[tuple[Chunk, float]]: ...


def _key(chunk: Chunk) -> tuple[str, str, str] | int:
    if chunk.chunk_id is not None:
        return chunk.chunk_id
    return (chunk.doc_id, chunk.heading, chunk.text)


def reciprocal_rank_fusion(
    ranked_lists: Sequence[Sequence[Chunk]], *, k: int = RRF_K
) -> list[tuple[Chunk, float]]:
    """Fuse ranked lists with ``score = Σ 1 / (k + rank)``."""
    scores: dict[tuple[str, str, str] | int, float] = {}
    chunks: dict[tuple[str, str, str] | int, Chunk] = {}
    order: dict[tuple[str, str, str] | int, int] = {}
    for ranked in ranked_lists:
        for rank, chunk in enumerate(ranked, start=1):
            key = _key(chunk)
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
            chunks.setdefault(key, chunk)
            order.setdefault(key, len(order))
    fused = sorted(scores, key=lambda key: (-scores[key], order[key]))
    return [(chunks[key], scores[key]) for key in fused]


class HybridKnowledgeSearch:
    """``KnowledgeSearchPort`` implementation combining FTS5 and vector hits."""

    def __init__(self, index: SearchIndexPort, *, candidates: int = RRF_CANDIDATES) -> None:
        self.index = index
        self.candidates = candidates

    async def search(self, query: str, k: int = 4) -> list[KbHit]:
        fts = await self.index.search_fts(query, self.candidates)
        vec: list[tuple[Chunk, float]] = []
        if self.index.vec_enabled:
            vec = await self.index.search_vec_text(query, self.candidates)
        fused = reciprocal_rank_fusion([[chunk for chunk, _ in fts], [chunk for chunk, _ in vec]])
        if not fused:
            return []
        theoretical_max = 2.0 / MAX_CONFIDENCE_DENOMINATOR
        confidence = min(1.0, max(0.0, fused[0][1] / theoretical_max))
        return [
            KbHit(
                doc_id=chunk.doc_id,
                title=chunk.title,
                heading=chunk.heading,
                text=chunk.text,
                score=score,
                confidence=confidence,
            )
            for chunk, score in fused[:k]
        ]


__all__ = [
    "RRF_CANDIDATES",
    "RRF_K",
    "HybridKnowledgeSearch",
    "SearchIndexPort",
    "reciprocal_rank_fusion",
]
