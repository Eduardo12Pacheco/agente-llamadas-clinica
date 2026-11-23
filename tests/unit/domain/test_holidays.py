"""Tests for the bundled Ecuadorian holiday data (D38)."""

from __future__ import annotations

import json
from datetime import date, timedelta
from importlib.resources import files

import pytest

from clinic_voice_agent.domain.schedule import load_holidays

EXPECTED_2026 = {
    date(2026, 1, 1),
    date(2026, 2, 16),
    date(2026, 2, 17),
    date(2026, 4, 3),
    date(2026, 5, 1),
    date(2026, 5, 24),
    date(2026, 8, 10),
    date(2026, 10, 9),
    date(2026, 11, 2),
    date(2026, 11, 3),
    date(2026, 12, 25),
}
EXPECTED_2027 = {
    date(2027, 1, 1),
    date(2027, 2, 8),
    date(2027, 2, 9),
    date(2027, 3, 26),
    date(2027, 5, 1),
    date(2027, 5, 24),
    date(2027, 8, 10),
    date(2027, 10, 9),
    date(2027, 11, 2),
    date(2027, 11, 3),
    date(2027, 12, 25),
}


def easter_sunday(year: int) -> date:
    """Meeus/Jones/Butcher Gregorian algorithm."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    ell = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ell) // 451
    month = (h + ell - 7 * m + 114) // 31
    day = ((h + ell - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def test_holiday_file_schema_and_years() -> None:
    raw = (files("clinic_voice_agent") / "resources/holidays.json").read_text(encoding="utf-8")
    payload = json.loads(raw)
    assert payload["schema"] == "clinic-voice.holidays/v1"
    assert payload["timezone"] == "America/Guayaquil"
    parsed = [date.fromisoformat(item) for item in payload["holidays"]]
    assert parsed == sorted(parsed)
    assert len(parsed) == len(set(parsed))
    assert {item.year for item in parsed} == {2026, 2027}


def test_expected_nominal_holidays() -> None:
    holidays = load_holidays()
    assert {item for item in holidays if item.year == 2026} == EXPECTED_2026
    assert {item for item in holidays if item.year == 2027} == EXPECTED_2027


@pytest.mark.parametrize("year", [2026, 2027])
def test_easter_derived_holidays_are_present(year: int) -> None:
    holidays = load_holidays()
    easter = easter_sunday(year)
    assert easter - timedelta(days=48) in holidays  # Carnival Monday
    assert easter - timedelta(days=47) in holidays  # Carnival Tuesday
    assert easter - timedelta(days=2) in holidays  # Good Friday


def test_known_easter_dates() -> None:
    assert easter_sunday(2026) == date(2026, 4, 5)
    assert easter_sunday(2027) == date(2027, 3, 28)


def test_holidays_are_loaded_once_from_the_bundle() -> None:
    assert load_holidays() is load_holidays()


def test_load_holidays_has_no_weekend_duplicates() -> None:
    holidays = load_holidays()
    assert all(isinstance(item, date) for item in holidays)
    assert date(2026, 12, 25) in holidays
    assert date(2026, 12, 26) not in holidays
