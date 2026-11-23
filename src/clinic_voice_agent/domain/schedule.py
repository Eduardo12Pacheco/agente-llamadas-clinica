"""Appointment slot generation (S36).

The rules are pure domain rules: practitioner working days per branch, opening
hours, 15-minute grid, service duration, holidays, lead time and existing
bookings. Persistence-aware scheduling lives in the application layer.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from importlib.resources import files

from clinic_voice_agent.domain.clinic import (
    OPENING_HOURS,
    Service,
    practitioner_by_id,
)
from clinic_voice_agent.domain.clock import TZ

HOLIDAY_FILE = "resources/holidays.json"


@dataclass(frozen=True, slots=True, order=True)
class Interval:
    """A half-open time interval ``[start, end)``."""

    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError("interval end cannot be before its start")

    def overlaps(self, other: Interval) -> bool:
        """Return whether the two half-open intervals share any instant."""
        return self.start < other.end and other.start < self.end


@dataclass(frozen=True, slots=True)
class Slot:
    """A bookable appointment slot."""

    start: datetime
    end: datetime
    branch: str
    practitioner_id: str
    service_code: str


@lru_cache(maxsize=1)
def load_holidays() -> frozenset[date]:
    """Load the bundled Ecuadorian national holidays (D38)."""
    resource = files("clinic_voice_agent") / HOLIDAY_FILE
    payload = json.loads(resource.read_text(encoding="utf-8"))
    return frozenset(date.fromisoformat(item) for item in payload["holidays"])


def next_open_day(day: date) -> date:
    """Return ``day`` if the clinic opens that weekday, else the next open day."""
    while day.weekday() not in OPENING_HOURS:
        day += timedelta(days=1)
    return day


def generate_slots(  # noqa: PLR0913 - documented keyword-only API
    *,
    now: datetime,
    service: Service,
    practitioner_id: str,
    branch: str,
    date_from: date,
    date_to: date,
    booked: Iterable[Interval],
    holidays: Iterable[date],
    min_lead_minutes: int = 60,
    grid_minutes: int = 15,
) -> list[Slot]:
    """Generate valid slots for one practitioner, branch and service.

    A slot is valid when the practitioner works that weekday at the branch, the
    day is not a holiday or Sunday, the service fits inside the opening hours,
    it starts on the grid at least ``min_lead_minutes`` in the future and it
    does not overlap any booked interval.
    """
    practitioner = practitioner_by_id(practitioner_id)
    working_days = set(practitioner.schedule.get(branch, ()))
    if not working_days or date_to < date_from:
        return []

    holiday_set = frozenset(holidays)
    booked_intervals = tuple(booked)
    tzinfo = now.tzinfo or TZ
    if now.tzinfo is None:
        now = now.replace(tzinfo=tzinfo)
    earliest = now + timedelta(minutes=min_lead_minutes)
    duration = timedelta(minutes=service.duration_min)

    slots: list[Slot] = []
    day = date_from
    while day <= date_to:
        hours = OPENING_HOURS.get(day.weekday())
        if hours is None or day.weekday() not in working_days or day in holiday_set:
            day += timedelta(days=1)
            continue
        opening = datetime.combine(day, hours.start, tzinfo=tzinfo)
        closing = datetime.combine(day, hours.end, tzinfo=tzinfo)
        candidate = opening
        while candidate + duration <= closing:
            end = candidate + duration
            slot_interval = Interval(candidate, end)
            if candidate >= earliest and not any(
                slot_interval.overlaps(interval) for interval in booked_intervals
            ):
                slots.append(
                    Slot(
                        start=candidate,
                        end=end,
                        branch=branch,
                        practitioner_id=practitioner_id,
                        service_code=service.code,
                    )
                )
            candidate += timedelta(minutes=grid_minutes)
        day += timedelta(days=1)
    return slots
