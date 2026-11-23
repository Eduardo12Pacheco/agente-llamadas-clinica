"""Structural checks for the hexagonal dependency direction."""

from __future__ import annotations

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PACKAGE_ROOT = REPO_ROOT / "src" / "clinic_voice_agent"


def test_importlinter_declares_layers_and_forbidden_contracts() -> None:
    config = (REPO_ROOT / ".importlinter").read_text(encoding="utf-8")
    assert config.count("[importlinter:contract:") == 3
    assert "type = layers" in config
    assert "type = forbidden" in config
    assert "clinic_voice_agent.adapters" in config
    assert "clinic_voice_agent.application" in config
    assert "clinic_voice_agent.domain" in config
    assert "[importlinter:contract:application-frameworks]" in config


def test_domain_does_not_import_outer_layers() -> None:
    violations: list[str] = []
    for path in sorted((PACKAGE_ROOT / "domain").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            modules: list[str] = []
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules = [node.module]
            for module in modules:
                if module.startswith(
                    ("clinic_voice_agent.adapters", "clinic_voice_agent.application")
                ):
                    violations.append(f"{path.name} imports {module}")
    assert violations == []
