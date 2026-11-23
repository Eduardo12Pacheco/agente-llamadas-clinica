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


def test_every_delivery_adr_exists_and_has_the_required_headings() -> None:
    adrs = sorted(
        path
        for path in ADR_DIR.glob("0*.md")
        if path.name[:4].isdigit() and not path.name.startswith("0000-")
    )
    assert len(adrs) >= 8, f"expected at least 8 ADRs, found {len(adrs)}"
    for path in adrs:
        text = path.read_text(encoding="utf-8")
        for heading in REQUIRED_HEADINGS:
            assert heading in text, f"{path.name} is missing {heading!r}"
