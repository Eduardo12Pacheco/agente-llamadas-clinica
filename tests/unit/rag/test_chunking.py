"""Markdown chunking for the bundled knowledge base (D24, S37)."""

from __future__ import annotations

from itertools import pairwise
from pathlib import Path

from clinic_voice_agent.application.rag.chunking import (
    MAX_CHARS,
    OVERLAP_CHARS,
    Chunk,
    parse_front_matter,
    split_markdown,
)

DOC = """---
id: demo-doc
title: Documento de prueba
version: 1
updated: 2026-11-22
classification: public
---

# Documento de prueba

Introducción general antes de las secciones.

## Horarios

Abrimos de lunes a viernes.

## Servicios

Ofrecemos limpieza y restauración.

### Precios

La limpieza cuesta cuarenta dólares.
"""


def test_front_matter_is_parsed() -> None:
    meta, body = parse_front_matter(DOC)
    assert meta["id"] == "demo-doc"
    assert meta["classification"] == "public"
    assert body.startswith("# Documento de prueba")


def test_front_matter_is_optional() -> None:
    meta, body = parse_front_matter("# Hola\n\ntexto")
    assert meta == {}
    assert body.startswith("# Hola")


def test_chunks_keep_doc_metadata_and_headings() -> None:
    chunks = split_markdown(DOC)
    assert {chunk.doc_id for chunk in chunks} == {"demo-doc"}
    assert {chunk.title for chunk in chunks} == {"Documento de prueba"}
    headings = {chunk.heading for chunk in chunks}
    assert {"Horarios", "Servicios", "Precios"} <= headings
    assert all(chunk.classification == "public" for chunk in chunks)


def test_chunk_sizes_respect_the_limit() -> None:
    chunks = split_markdown(DOC)
    assert chunks
    assert all(len(chunk.text) <= MAX_CHARS for chunk in chunks)


def test_doc_id_falls_back_to_the_given_hint() -> None:
    chunks = split_markdown("# Hola\n\nTexto", doc_id="manual")
    assert chunks[0].doc_id == "manual"


def test_long_sections_are_packed_with_overlap() -> None:
    paragraphs = "\n\n".join(f"Párrafo {index} " + ("palabra " * 60) for index in range(8))
    doc = f"## Sección\n\n{paragraphs}\n"
    chunks = split_markdown(doc)
    assert len(chunks) > 1
    assert all(len(chunk.text) <= MAX_CHARS for chunk in chunks)
    overlaps = [
        any(left.text[-length:] == right.text[:length] for length in range(100, OVERLAP_CHARS + 1))
        for left, right in pairwise(chunks)
    ]
    assert any(overlaps)


def test_very_long_paragraph_is_split() -> None:
    doc = "## Largo\n\n" + " ".join(["palabra"] * 500) + "\n"
    chunks = split_markdown(doc)
    assert len(chunks) > 1
    assert all(len(chunk.text) <= MAX_CHARS for chunk in chunks)
    joined = " ".join(chunk.text for chunk in chunks)
    assert joined.count("palabra") >= 500


def test_real_knowledge_base_chunks() -> None:
    kb_dir = Path(__file__).resolve().parents[3] / "src/clinic_voice_agent/resources/kb"
    for path in sorted(kb_dir.glob("*.md")):
        chunks = split_markdown(path.read_text(encoding="utf-8"), doc_id=path.stem)
        assert chunks, path.name
        assert all(len(chunk.text) <= MAX_CHARS for chunk in chunks)
        assert all(isinstance(chunk, Chunk) for chunk in chunks)
