"""ADRs must follow the agreed structure."""

from __future__ import annotations

from pathlib import Path

ADR_DIR = Path(__file__).resolve().parents[2] / "docs" / "adr"

REQUIRED_HEADINGS = (
    "## Context",
    "## Decision",
    "## Consequences",
    "## Alternatives considered",
)

ADR_FILES = (
    "0000-template.md",
    "0001-langgraph-over-plain-chains.md",
    "0002-policy-as-code-and-custom-tool-executor.md",
    "0003-packaging-strategy.md",
)


def test_every_adr_exists_and_has_the_required_headings() -> None:
    for filename in ADR_FILES:
        path = ADR_DIR / filename
        assert path.is_file(), f"missing ADR {filename}"
        text = path.read_text(encoding="utf-8")
        for heading in REQUIRED_HEADINGS:
            assert heading in text, f"{filename} is missing {heading!r}"
