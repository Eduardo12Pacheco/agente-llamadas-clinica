"""Spanish (Ecuador) time, date and greeting verbalization (S17, D16)."""

from __future__ import annotations

from datetime import date, datetime, time

from clinic_voice_agent.domain.speech.numbers import number_to_words, ordinal_day

_WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")

_MONTHS = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)

_DAWN_LIMIT = 6
_NOON = 12
_EVENING_LIMIT = 19
_HOURS_PER_DAY = 24
_MONTHS_IN_YEAR = 12
_QUARTER_HOUR = 15
_HALF_HOUR = 30
_QUARTER_TO = 45
_TOMORROW = 1
_DAY_AFTER_TOMORROW = 2


def weekday_name(day: date) -> str:
    """Lower-case Spanish weekday name."""
    return _WEEKDAYS[day.weekday()]


def month_name(month: int) -> str:
    """Lower-case Spanish month name for ``1..12``."""
    if not 1 <= month <= _MONTHS_IN_YEAR:
        raise ValueError(f"month out of range: {month!r}")
    return _MONTHS[month - 1]


def _hour_words(hour: int) -> str:
    hour12 = hour % 12 or 12
    return "la una" if hour12 == 1 else f"las {number_to_words(hour12)}"


def _period(hour: int, minute: int) -> str:
    if hour == 0 and minute == 0:
        return "de la noche"
    if hour < _DAWN_LIMIT:
        return "de la madrugada"
    if hour < _NOON:
        return "de la mañana"
    if hour == _NOON and minute == 0:
        return "del mediodía"
    if hour < _EVENING_LIMIT:
        return "de la tarde"
    return "de la noche"


def time_to_words(value: time) -> str:
    """Verbalize a clock time; the period always comes from the actual hour."""
    period = _period(value.hour, value.minute)
    if value.minute == _QUARTER_TO:
        next_hour = (value.hour + 1) % _HOURS_PER_DAY
        return f"{_hour_words(next_hour)} menos cuarto {period}"
    base = _hour_words(value.hour)
    if value.minute == _QUARTER_HOUR:
        base += " y cuarto"
    elif value.minute == _HALF_HOUR:
        base += " y media"
    elif value.minute:
        base += f" y {number_to_words(value.minute)}"
    return f"{base} {period}"


def _absolute_date(day: date) -> str:
    return f"{weekday_name(day)} {ordinal_day(day.day)} de {month_name(day.month)}"


def date_to_words(day: date, today: date | None = None) -> str:
    """Verbalize an appointment date, using relative words when ``today`` is known."""
    core = _absolute_date(day)
    if today is None:
        return f"el {core}"
    delta = (day - today).days
    if delta == 0:
        result = "hoy"
    elif delta == _TOMORROW:
        result = f"mañana {core}"
    elif delta == _DAY_AFTER_TOMORROW:
        result = f"pasado mañana {core}"
    else:
        result = f"el {core}"
    if day.year != today.year:
        result += f" de {number_to_words(day.year)}"
    return result


def birthdate_to_words(day: date) -> str:
    """Verbalize a birth date, always including the year in words."""
    return f"{ordinal_day(day.day)} de {month_name(day.month)} de {number_to_words(day.year)}"


def part_of_day_greeting(now: datetime) -> str:
    """Greeting that matches the current hour."""
    if now.hour < _NOON:
        return "buenos días"
    if now.hour < _EVENING_LIMIT:
        return "buenas tardes"
    return "buenas noches"
