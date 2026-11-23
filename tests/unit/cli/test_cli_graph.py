"""Graph CLI command and committed Mermaid document (T10, S38)."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from clinic_voice_agent.adapters.cli.main import app

RUNNER = CliRunner()


def test_graph_command_prints_a_mermaid_flowchart() -> None:
    result = RUNNER.invoke(app, ["graph", "--mermaid"])
    assert result.exit_code == 0, result.output
    assert "```mermaid" in result.output
    assert "flowchart" in result.output
    assert "policy_gate" in result.output
    assert "execute_tools" in result.output


def test_graph_write_creates_the_document(tmp_path: Path) -> None:
    target = tmp_path / "graph.md"
    result = RUNNER.invoke(app, ["graph", "--mermaid", "--write", str(target)])
    assert result.exit_code == 0, result.output
    body = target.read_text(encoding="utf-8")
    assert body.startswith("# Grafo")
    assert "```mermaid" in body
    assert "| Nodo |" in body
