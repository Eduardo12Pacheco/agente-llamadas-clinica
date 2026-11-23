"""Table tests for Spanish time, date and greeting verbalization (S17, D16)."""

from __future__ import annotations

from datetime import date, datetime, time
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import yaml

from clinic_voice_agent.domain.speech.datetime_es import (
    birthdate_to_words,
    date_to_words,
    month_name,
    part_of_day_greeting,
    time_to_words,
    weekday_name,
)

VECTORS: dict[str, Any] = yaml.safe_load(
    (Path(__file__).parent.parent.parent / "fixtures" / "speech_vectors.yaml").read_text(
        encoding="utf-8"
    )
)


@pytest.mark.parametrize("case", VECTORS["times"], ids=lambda c: c["time"])
def test_time_to_words_vectors(case: dict[str, Any]) -> None:
    hour, minute = (int(part) for part in case["time"].split(":"))
    assert time_to_words(time(hour, minute)) == case["words"]


@pytest.mark.parametrize("case", VECTORS["dates"], ids=lambda c: c["date"])
def test_date_to_words_vectors(case: dict[str, Any]) -> None:
    today = date.fromisoformat(case["today"])
    assert date_to_words(date.fromisoformat(case["date"]), today) == case["words"]


@pytest.mark.parametrize("case", VECTORS["birthdates"], ids=lambda c: c["date"])
def test_birthdate_to_words_vectors(case: dict[str, Any]) -> None:
    assert birthdate_to_words(date.fromisoformat(case["date"])) == case["words"]


def test_date_to_words_without_today_has_no_year() -> None:
    assert date_to_words(date(2026, 12, 2)) == "el miércoles dos de diciembre"


def test_weekday_and_month_names() -> None:
    assert [weekday_name(date(2026, 12, day)) for day in range(1, 8)] == [
        "martes",
        "miércoles",
        "jueves",
        "viernes",
        "sábado",
        "domingo",
        "lunes",
    ]
    assert month_name(1) == "enero"
    assert month_name(12) == "diciembre"
    with pytest.raises(ValueError, match="month out of range"):
        month_name(13)


def test_part_of_day_greeting() -> None:
    zone = ZoneInfo("America/Guayaquil")
    assert part_of_day_greeting(datetime(2026, 12, 1, 8, 0, tzinfo=zone)) == "buenos días"
    assert part_of_day_greeting(datetime(2026, 12, 1, 12, 0, tzinfo=zone)) == "buenas tardes"
    assert part_of_day_greeting(datetime(2026, 12, 1, 19, 0, tzinfo=zone)) == "buenas noches"
