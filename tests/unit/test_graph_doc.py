"""Committed ``docs/graph.md`` drift test (T10, S38)."""

from __future__ import annotations

from pathlib import Path

from clinic_voice_agent.application.graph.builder import build_graph
from clinic_voice_agent.application.graph.mermaid import render_graph_document

DOC_PATH = Path(__file__).resolve().parents[2] / "docs" / "graph.md"


def test_committed_graph_document_matches_the_compiled_graph() -> None:
    expected = render_graph_document(build_graph())
    assert DOC_PATH.read_text(encoding="utf-8") == expected
