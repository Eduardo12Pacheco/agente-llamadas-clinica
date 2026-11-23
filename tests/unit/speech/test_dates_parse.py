"""Table tests for the spoken-date parser (S18, D16)."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml

from clinic_voice_agent.domain.speech.dates_parse import parse_spoken_date

VECTORS: dict[str, Any] = yaml.safe_load(
    (Path(__file__).parent.parent.parent / "fixtures" / "speech_vectors.yaml").read_text(
        encoding="utf-8"
    )
)


@pytest.mark.parametrize("case", VECTORS["spoken_dates"], ids=lambda c: c["text"])
def test_parse_spoken_date_vectors(case: dict[str, Any]) -> None:
    today = date.fromisoformat(case["today"])
    expected = date.fromisoformat(case["date"]) if case["date"] else None
    assert parse_spoken_date(case["text"], today) == expected


def test_parse_spoken_date_never_raises() -> None:
    assert parse_spoken_date("", date(2026, 12, 1)) is None
    assert parse_spoken_date("de de de", date(2026, 12, 1)) is None
    assert parse_spoken_date("\x00\x01", date(2026, 12, 1)) is None


def test_dates_missing_or_invalid_parts() -> None:
    today = date(2026, 12, 1)
    assert parse_spoken_date("15 de marzo", today) is None
    assert parse_spoken_date("15 de marzo de hola", today) is None
    assert parse_spoken_date("15 de trece de 1995", today) is None
