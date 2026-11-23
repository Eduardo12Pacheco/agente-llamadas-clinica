"""SQLite FTS5 + sqlite-vec knowledge index (D24, D23).

Table names are validated with ``_NAME`` and every value is a bound parameter;
the f-strings below only interpolate those validated identifiers.


One physical table set per index name (``public`` / ``internal``) guarantees the
patient-facing retriever can never reach an internal document. When the
``sqlite-vec`` extension cannot be loaded the index degrades to FTS5 and reports
``vec_enabled = False`` (D23/D24).
"""

# ruff: noqa: S608 - only validated table identifiers are interpolated

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from collections.abc import Sequence
from typing import Any

import sqlite_vec  # type: ignore[import-untyped]
from sqlalchemy import event
from sqlalchemy import text as sql_text
from sqlalchemy.engine import Engine

from clinic_voice_agent.adapters.persistence.db import try_load_vec
from clinic_voice_agent.application.ports import EmbeddingPort
from clinic_voice_agent.application.rag.chunking import Chunk
from clinic_voice_agent.application.rag.ingest import IngestReport
from clinic_voice_agent.application.rag.text import content_tokens

_NAME = re.compile(r"^[a-z][a-z0-9_]*$")

_CANDIDATES = 24


def _canonical_hash(chunks: Sequence[Chunk]) -> str:
    payload = [
        {
            "doc_id": chunk.doc_id,
            "title": chunk.title,
            "heading": chunk.heading,
            "text": chunk.text,
            "classification": chunk.classification,
            "ordinal": chunk.ordinal,
        }
        for chunk in chunks
    ]
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def _fts_query(query: str) -> str:
    tokens = content_tokens(query)
    return " OR ".join(f'"{token}"*' for token in tokens)


def register_vec_loader(engine: Engine) -> None:
    """Load sqlite-vec on every new connection of ``engine`` (best effort)."""
    if getattr(engine, "_clinic_vec_loader", False):
        return

    def _on_connect(dbapi_connection: Any, _record: Any) -> None:
        try_load_vec(dbapi_connection)

    event.listen(engine, "connect", _on_connect)
    engine._clinic_vec_loader = True  # type: ignore[attr-defined]


class KnowledgeIndex:
    """A single hybrid index (``public`` or ``internal``)."""

    def __init__(
        self,
        name: str,
        *,
        engine: Engine,
        embedder: EmbeddingPort,
        vec_enabled: bool = True,
        dim: int | None = None,
    ) -> None:
        if not _NAME.match(name):
            raise ValueError(f"invalid index name: {name!r}")
        self.name = name
        self.engine = engine
        self.embedder = embedder
        self.vec_enabled = vec_enabled
        self.dim = dim or embedder.dim
        register_vec_loader(engine)

    # --- schema ------------------------------------------------------------
    @property
    def chunks_table(self) -> str:
        return f"kb_{self.name}_chunks"

    @property
    def fts_table(self) -> str:
        return f"kb_{self.name}_fts"

    @property
    def vec_table(self) -> str:
        return f"kb_{self.name}_vec"

    @property
    def documents_table(self) -> str:
        return f"kb_{self.name}_documents"

    def ensure_schema(self) -> None:
        """Create the metadata, chunk, FTS5 and (when available) vec tables."""
        with self.engine.begin() as conn:
            conn.execute(
                sql_text(
                    f"CREATE TABLE IF NOT EXISTS {self.documents_table} ("
                    "doc_id TEXT PRIMARY KEY, title TEXT NOT NULL, "
                    "classification TEXT NOT NULL, sha256 TEXT NOT NULL, "
                    "updated_at TEXT NOT NULL)"
                )
            )
            conn.execute(
                sql_text(
                    f"CREATE TABLE IF NOT EXISTS {self.chunks_table} ("
                    "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                    "doc_id TEXT NOT NULL, title TEXT NOT NULL, heading TEXT NOT NULL, "
                    "text TEXT NOT NULL, classification TEXT NOT NULL, "
                    "ordinal INTEGER NOT NULL)"
                )
            )
            conn.execute(
                sql_text(
                    f"CREATE VIRTUAL TABLE IF NOT EXISTS {self.fts_table} USING fts5("
                    "text, title, "
                    f"content='{self.chunks_table}', content_rowid='id', "
                    "tokenize='unicode61 remove_diacritics 2')"
                )
            )
            if self.vec_enabled:
                try:
                    conn.execute(
                        sql_text(
                            f"CREATE VIRTUAL TABLE IF NOT EXISTS {self.vec_table} "
                            f"USING vec0(embedding float[{int(self.dim)}])"
                        )
                    )
                except Exception:  # missing extension => FTS-only mode
                    self.vec_enabled = False

    # --- ingestion ---------------------------------------------------------
    async def ingest(self, chunks: Sequence[Chunk]) -> IngestReport:
        """Insert or replace changed documents; unchanged documents are skipped."""
        grouped: dict[str, list[Chunk]] = {}
        for chunk in chunks:
            grouped.setdefault(chunk.doc_id, []).append(chunk)
        existing = await asyncio.to_thread(self._document_hashes)
        changed = {
            doc_id: items
            for doc_id, items in grouped.items()
            if existing.get(doc_id) != _canonical_hash(items)
        }
        if not changed:
            return IngestReport(
                documents=0, chunks=0, skipped=len(grouped), vec_enabled=self.vec_enabled
            )
        all_chunks = [chunk for items in changed.values() for chunk in items]
        vectors = await self.embedder.embed([chunk.text for chunk in all_chunks])
        if len(vectors) != len(all_chunks):
            raise ValueError("embedder returned the wrong number of vectors")
        for vector in vectors:
            if len(vector) != self.dim:
                raise ValueError("embedding dimension mismatch")
        inserted = await asyncio.to_thread(self._write_changed, changed, vectors)
        return IngestReport(
            documents=len(changed),
            chunks=inserted,
            skipped=len(grouped) - len(changed),
            vec_enabled=self.vec_enabled,
        )

    def _document_hashes(self) -> dict[str, str]:
        with self.engine.connect() as conn:
            rows = conn.execute(
                sql_text(f"SELECT doc_id, sha256 FROM {self.documents_table}")
            ).all()
        return {str(row[0]): str(row[1]) for row in rows}

    def _write_changed(
        self, changed: dict[str, list[Chunk]], vectors: Sequence[Sequence[float]]
    ) -> int:
        offset = 0
        inserted = 0
        with self.engine.begin() as conn:
            for doc_id, doc_chunks in changed.items():
                self._delete_document(conn, doc_id)
                title = doc_chunks[0].title
                classification = doc_chunks[0].classification
                conn.execute(
                    sql_text(
                        f"INSERT INTO {self.documents_table} "
                        "(doc_id, title, classification, sha256, updated_at) "
                        "VALUES (:doc_id, :title, :classification, :sha256, :updated_at)"
                    ),
                    {
                        "doc_id": doc_id,
                        "title": title,
                        "classification": classification,
                        "sha256": _canonical_hash(doc_chunks),
                        "updated_at": "",
                    },
                )
                for chunk in doc_chunks:
                    result = conn.execute(
                        sql_text(
                            f"INSERT INTO {self.chunks_table} "
                            "(doc_id, title, heading, text, classification, ordinal) "
                            "VALUES (:doc_id, :title, :heading, :text, :classification, :ordinal)"
                        ),
                        {
                            "doc_id": chunk.doc_id,
                            "title": chunk.title,
                            "heading": chunk.heading,
                            "text": chunk.text,
                            "classification": chunk.classification,
                            "ordinal": chunk.ordinal,
                        },
                    )
                    chunk_id = int(result.lastrowid or 0)
                    conn.execute(
                        sql_text(
                            f"INSERT INTO {self.fts_table}(rowid, text, title) "
                            "VALUES (:rowid, :text, :title)"
                        ),
                        {
                            "rowid": chunk_id,
                            "text": chunk.text,
                            "title": f"{chunk.title} {chunk.heading}",
                        },
                    )
                    if self.vec_enabled:
                        conn.execute(
                            sql_text(
                                f"INSERT INTO {self.vec_table}(rowid, embedding) "
                                "VALUES (:rowid, :embedding)"
                            ),
                            {
                                "rowid": chunk_id,
                                "embedding": sqlite_vec.serialize_float32(list(vectors[offset])),
                            },
                        )
                    offset += 1
                    inserted += 1
        return inserted

    def _delete_document(self, conn: Any, doc_id: str) -> None:
        rows = conn.execute(
            sql_text(f"SELECT id, text, title FROM {self.chunks_table} WHERE doc_id = :doc_id"),
            {"doc_id": doc_id},
        ).all()
        for row in rows:
            chunk_id, chunk_text, chunk_title = int(row[0]), str(row[1]), str(row[2])
            conn.execute(
                sql_text(
                    f"INSERT INTO {self.fts_table}({self.fts_table}, rowid, text, title) "
                    "VALUES ('delete', :rowid, :text, :title)"
                ),
                {"rowid": chunk_id, "text": chunk_text, "title": chunk_title},
            )
            if self.vec_enabled:
                conn.execute(
                    sql_text(f"DELETE FROM {self.vec_table} WHERE rowid = :rowid"),
                    {"rowid": chunk_id},
                )
        conn.execute(
            sql_text(f"DELETE FROM {self.chunks_table} WHERE doc_id = :doc_id"),
            {"doc_id": doc_id},
        )
        conn.execute(
            sql_text(f"DELETE FROM {self.documents_table} WHERE doc_id = :doc_id"),
            {"doc_id": doc_id},
        )

    # --- search ------------------------------------------------------------
    async def search_fts(self, query: str, k: int = _CANDIDATES) -> list[tuple[Chunk, float]]:
        return await asyncio.to_thread(self._search_fts, query, k)

    def _search_fts(self, query: str, k: int) -> list[tuple[Chunk, float]]:
        match = _fts_query(query)
        if not match:
            return []
        statement = sql_text(
            f"SELECT c.id, c.doc_id, c.title, c.heading, c.text, c.classification, "
            f"c.ordinal, bm25({self.fts_table}) AS rank "
            f"FROM {self.fts_table} JOIN {self.chunks_table} c "
            f"ON c.id = {self.fts_table}.rowid "
            f"WHERE {self.fts_table} MATCH :match ORDER BY rank LIMIT :k"
        )
        with self.engine.connect() as conn:
            rows = conn.execute(statement, {"match": match, "k": k}).all()
        return [(_row_to_chunk(row), -float(row[7])) for row in rows]

    async def search_vec_text(self, query: str, k: int = _CANDIDATES) -> list[tuple[Chunk, float]]:
        if not self.vec_enabled:
            return []
        [embedding] = await self.embedder.embed([query])
        return await asyncio.to_thread(self._search_vec, embedding, k)

    def _search_vec(self, embedding: Sequence[float], k: int) -> list[tuple[Chunk, float]]:
        if not self.vec_enabled:
            return []
        with self.engine.connect() as conn:
            rows = conn.execute(
                sql_text(
                    f"SELECT rowid, distance FROM {self.vec_table} "
                    "WHERE embedding MATCH :embedding AND k = :k ORDER BY distance"
                ),
                {"embedding": sqlite_vec.serialize_float32(list(embedding)), "k": k},
            ).all()
            results: list[tuple[Chunk, float]] = []
            for rowid, distance in rows:
                chunk_row = conn.execute(
                    sql_text(
                        f"SELECT id, doc_id, title, heading, text, classification, ordinal "
                        f"FROM {self.chunks_table} WHERE id = :rowid"
                    ),
                    {"rowid": int(rowid)},
                ).first()
                if chunk_row is not None:
                    results.append((_row_to_chunk(chunk_row), float(distance)))
        return results


def _row_to_chunk(row: Any) -> Chunk:
    return Chunk(
        doc_id=str(row[1]),
        title=str(row[2]),
        heading=str(row[3]),
        text=str(row[4]),
        classification=str(row[5]),
        ordinal=int(row[6]),
        chunk_id=int(row[0]),
    )


__all__ = ["KnowledgeIndex", "register_vec_loader"]
