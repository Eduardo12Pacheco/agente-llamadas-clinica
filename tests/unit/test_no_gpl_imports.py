"""GPL-licensed speech engines must never be imported by the application."""

from __future__ import annotations

import ast
from pathlib import Path

FORBIDDEN_ROOTS = {"piper", "phonemizer", "espeakng", "espeakng_loader"}

SRC_DIR = Path(__file__).resolve().parents[2] / "src"


def _imported_roots(tree: ast.AST) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def test_no_gpl_speech_engine_is_imported() -> None:
    violations: list[str] = []
    for path in sorted(SRC_DIR.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        forbidden = _imported_roots(tree) & FORBIDDEN_ROOTS
        if forbidden:
            violations.append(f"{path.relative_to(SRC_DIR)} imports {sorted(forbidden)}")
    assert violations == []
