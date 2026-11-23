"""Per-index ingestion and bundled knowledge-base loading (D24).

The application layer only knows ``IngestableIndex``; the concrete SQLite index
lives in ``adapters/vectorstore``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from typing import Protocol

from clinic_voice_agent.application.rag.chunking import Chunk, split_markdown


class IngestableIndex(Protocol):
    """Minimal writable index contract used by the ingestion use case."""

    name: str
    vec_enabled: bool

    def ensure_schema(self) -> None: ...

    async def ingest(self, chunks: Sequence[Chunk]) -> IngestReport: ...


@dataclass(frozen=True, slots=True)
class IngestReport:
    """Outcome of ingesting documents into one index."""

    documents: int
    chunks: int
    skipped: int
    vec_enabled: bool = False


@dataclass(frozen=True, slots=True)
class IngestSummary:
    """Aggregated outcome across both indexes."""

    documents: int
    chunks: int
    skipped: int
    vec_enabled: bool


def load_kb_chunks(kind: str = "public", *, root: Path | None = None) -> list[Chunk]:
    """Load and chunk every Markdown document of one bundled knowledge base."""
    if kind == "public":
        directory = "kb"
        fallback_classification = "public"
    elif kind == "internal":
        directory = "kb-internal"
        fallback_classification = "internal"
    else:
        raise ValueError(f"unknown knowledge base: {kind}")

    if root is not None:
        paths = sorted((root / directory).glob("*.md"))
        documents = [(path.stem, path.read_text(encoding="utf-8")) for path in paths]
    else:
        resource_dir = files("clinic_voice_agent").joinpath("resources", directory)
        documents = [
            (entry.name.removesuffix(".md"), entry.read_text(encoding="utf-8"))
            for entry in sorted(resource_dir.iterdir(), key=lambda entry: entry.name)
            if entry.name.endswith(".md")
        ]

    chunks: list[Chunk] = []
    for name, text in documents:
        chunks.extend(split_markdown(text, doc_id=name, classification=fallback_classification))
    return chunks


async def ingest_kb(
    indexes: Sequence[IngestableIndex], *, root: Path | None = None
) -> IngestSummary:
    """Ingest the public and internal knowledge bases into their indexes."""
    documents = chunks = skipped = 0
    vec_enabled = True
    for index in indexes:
        index.ensure_schema()
        chunks_to_ingest = load_kb_chunks(index.name, root=root)
        report = await index.ingest(chunks_to_ingest)
        documents += report.documents
        chunks += report.chunks
        skipped += report.skipped
        vec_enabled = vec_enabled and report.vec_enabled
    return IngestSummary(
        documents=documents, chunks=chunks, skipped=skipped, vec_enabled=vec_enabled
    )


__all__ = [
    "IngestReport",
    "IngestSummary",
    "IngestableIndex",
    "ingest_kb",
    "load_kb_chunks",
]
