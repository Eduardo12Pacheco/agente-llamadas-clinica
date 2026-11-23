"""Chunk the bundled Markdown knowledge base (D24, S37).

Splitting is deterministic: front-matter is parsed, sections are delimited by
``##``/``###`` headings, and paragraphs are greedily packed into chunks of at
most 900 characters with 120 characters of overlap between consecutive chunks
of the same section.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_CHARS = 900
OVERLAP_CHARS = 120

_FRONT_MATTER = re.compile(r"\A---\s*\n(.*?)\n---\s*\n", re.DOTALL)
_HEADING = re.compile(r"^(#{2,3})\s+(.+?)\s*$")
_TITLE = re.compile(r"^#\s+(.+?)\s*$")
_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")


@dataclass(frozen=True, slots=True)
class Chunk:
    """One retrievable knowledge-base chunk with its provenance."""

    doc_id: str
    title: str
    heading: str
    text: str
    classification: str = "public"
    ordinal: int = 0
    chunk_id: int | None = None


def parse_front_matter(text: str) -> tuple[dict[str, str], str]:
    """Return ``(metadata, body)``; missing front-matter yields empty metadata."""
    match = _FRONT_MATTER.match(text)
    if match is None:
        return {}, text
    metadata: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" not in line or line.lstrip().startswith("#"):
            continue
        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip()
    return metadata, text[match.end() :]


def _split_words(text: str, limit: int) -> list[str]:
    pieces: list[str] = []
    current = ""
    for word in text.split():
        candidate = f"{current} {word}" if current else word
        if len(candidate) <= limit:
            current = candidate
            continue
        if current:
            pieces.append(current)
        remaining = word
        while len(remaining) > limit:
            pieces.append(remaining[:limit])
            remaining = remaining[limit:]
        current = remaining
    if current:
        pieces.append(current)
    return pieces


def _pack_paragraphs(paragraphs: list[str], *, max_chars: int, overlap: int) -> list[str]:
    chunks: list[str] = []
    current = ""
    for raw in paragraphs:
        paragraph = raw.strip()
        if not paragraph:
            continue
        if len(paragraph) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            pieces = _split_words(paragraph, max_chars)
            chunks.extend(pieces[:-1])
            current = pieces[-1] if pieces else ""
            continue
        candidate = f"{current}\n\n{paragraph}" if current else paragraph
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if not current:
            current = paragraph
            continue
        chunks.append(current)
        prefix = current[-overlap:] if overlap and len(current) > overlap else ""
        candidate = f"{prefix}\n\n{paragraph}" if prefix else paragraph
        current = candidate if len(candidate) <= max_chars else paragraph
    if current:
        chunks.append(current)
    return [chunk.strip() for chunk in chunks if chunk.strip()]


def _sections(body: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, list[str]]] = [("", [])]
    for line in body.splitlines():
        match = _HEADING.match(line)
        if match is not None:
            sections.append((match.group(2).strip(), []))
        else:
            sections[-1][1].append(line)
    return [(heading, "\n".join(lines)) for heading, lines in sections]


def split_markdown(
    text: str,
    *,
    doc_id: str | None = None,
    classification: str | None = None,
) -> list[Chunk]:
    """Split one Markdown document into ordered :class:`Chunk` objects."""
    metadata, body = parse_front_matter(text)
    resolved_id = metadata.get("id") or doc_id or "document"
    title_match = _TITLE.search(body)
    title = metadata.get("title") or (title_match.group(1).strip() if title_match else resolved_id)
    resolved_classification = classification or metadata.get("classification", "public")

    chunks: list[Chunk] = []
    for heading, section_text in _sections(body):
        cleaned = "\n".join(
            line for line in section_text.splitlines() if not re.match(r"^#\s+", line)
        )
        paragraphs = [part for part in _PARAGRAPH_BREAK.split(cleaned) if part.strip()]
        for piece in _pack_paragraphs(paragraphs, max_chars=MAX_CHARS, overlap=OVERLAP_CHARS):
            chunks.append(
                Chunk(
                    doc_id=resolved_id,
                    title=title,
                    heading=heading or title,
                    text=piece,
                    classification=resolved_classification,
                    ordinal=len(chunks),
                )
            )
    return chunks


__all__ = [
    "MAX_CHARS",
    "OVERLAP_CHARS",
    "Chunk",
    "parse_front_matter",
    "split_markdown",
]
