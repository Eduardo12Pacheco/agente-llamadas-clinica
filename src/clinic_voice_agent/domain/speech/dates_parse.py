"""Spoken birth-date parsing (S18, D16)."""

from __future__ import annotations

from datetime import date

from clinic_voice_agent.domain.speech.asr_normalize import fold_accents
from clinic_voice_agent.domain.speech.numbers import words_to_number

_MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

_SEPARATORS = ",.;:/-"
_DROPPED = frozenset({"de", "del", "el"})
_MAX_DAY_TOKENS = 3
_YEAR_CENTURY_CUTOFF = 100
_MIN_YEAR = 1
_MAX_YEAR = 9999
_TWO_DIGIT_LIMIT = 100
_TWO_DIGIT_YEAR_DIGITS = 2
_MONTHS_IN_YEAR = 12


def _parse_number(tokens: list[str]) -> int | None:
    if not tokens:
        return None
    joined = " ".join(tokens)
    if tokens[0] == "primero":
        return 1
    if all(char in "0123456789" for char in joined):
        return int(joined)
    return words_to_number(joined)


def _pivot_year(value: int, today: date) -> int:
    cutoff = today.year % _YEAR_CENTURY_CUTOFF
    return 1900 + value if value > cutoff else 2000 + value


def _valid_year(value: int | None) -> int | None:
    if value is None or not _MIN_YEAR <= value <= _MAX_YEAR:
        return None
    return value


def _parse_year(tokens: list[str], today: date) -> int | None:
    if not tokens:
        return None
    if all(char in "0123456789" for char in "".join(tokens)):
        if len(tokens) == 1 and len(tokens[0]) <= _TWO_DIGIT_YEAR_DIGITS:
            return _pivot_year(int(tokens[0]), today)
        return _valid_year(int("".join(tokens)))
    value = words_to_number(" ".join(tokens))
    if value is None:
        return None
    if value < _TWO_DIGIT_LIMIT:
        return _pivot_year(value, today)
    return _valid_year(value)


def _parse_month(month_tokens: list[str]) -> int | None:
    if not month_tokens:
        return None
    month_token = month_tokens[0]
    month = _MONTHS[month_token] if month_token in _MONTHS else _parse_number([month_token])
    if month is None or not 1 <= month <= _MONTHS_IN_YEAR:
        return None
    return month


def _try_parse(
    day_tokens: list[str],
    month_tokens: list[str],
    year_tokens: list[str],
    today: date,
) -> date | None:
    day = _parse_number(day_tokens)
    month = _parse_month(month_tokens)
    year = _parse_year(year_tokens, today)
    if day is None or month is None or year is None:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_spoken_date(text: str, today: date) -> date | None:
    """Parse a spoken or numeric date in day-month-year order; never raises."""
    cleaned = fold_accents(text).lower()
    cleaned = "".join(" " if char in _SEPARATORS else char for char in cleaned)
    tokens = [token for token in cleaned.split() if token not in _DROPPED]
    if not tokens:
        return None
    month_index = next(
        (index for index, token in enumerate(tokens) if token in _MONTHS),
        None,
    )
    if month_index is not None:
        return _try_parse(
            tokens[:month_index],
            tokens[month_index : month_index + 1],
            tokens[month_index + 1 :],
            today,
        )
    for day_count in range(1, min(_MAX_DAY_TOKENS, len(tokens) - 1) + 1):
        parsed = _try_parse(
            tokens[:day_count],
            tokens[day_count : day_count + 1],
            tokens[day_count + 1 :],
            today,
        )
        if parsed is not None:
            return parsed
    return None
