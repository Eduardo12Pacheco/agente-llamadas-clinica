"""Mermaid export of the compiled graph (S38, T8)."""

from __future__ import annotations

from typing import Any

from langgraph.graph.state import CompiledStateGraph


def render_mermaid(graph: CompiledStateGraph[Any, Any, Any, Any]) -> str:
    """Return the graph as a fenced Mermaid flowchart."""
    body = graph.get_graph().draw_mermaid().strip()
    return f"```mermaid\n{body}\n```\n"


__all__ = ["render_mermaid"]
