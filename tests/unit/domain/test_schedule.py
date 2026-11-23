"""Tests for slot generation (S36)."""

from __future__ import annotations

import itertools
from datetime import date, datetime, time, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from clinic_voice_agent.domain.clinic import OPENING_HOURS, practitioner_by_id, service_by_code
from clinic_voice_agent.domain.clock import DEMO_NOW, TZ
from clinic_voice_agent.domain.schedule import (
    Interval,
    Slot,
    generate_slots,
    load_holidays,
    next_open_day,
)

HOLIDAYS = load_holidays()


def _at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=TZ)


def _slots(  # noqa: PLR0913 - test helper mirrors the domain signature
    *,
    service_code: str = "LIM",
    practitioner_id: str = "D01",
    branch: str = "URD",
    date_from: date,
    date_to: date | None = None,
    booked: tuple[Interval, ...] = (),
    now: datetime = DEMO_NOW,
    min_lead_minutes: int = 60,
) -> list[Slot]:
    return generate_slots(
        now=now,
        service=service_by_code(service_code),
        practitioner_id=practitioner_id,
        branch=branch,
        date_from=date_from,
        date_to=date_to or date_from,
        booked=booked,
        holidays=HOLIDAYS,
        min_lead_minutes=min_lead_minutes,
    )


def test_interval_overlap_rules() -> None:
    base = _at(date(2026, 12, 2), 8)
    assert Interval(base, base + timedelta(minutes=30)).overlaps(
        Interval(base + timedelta(minutes=15), base + timedelta(minutes=45))
    )
    assert not Interval(base, base + timedelta(minutes=30)).overlaps(
        Interval(base + timedelta(minutes=30), base + timedelta(minutes=60))
    )
    assert not Interval(base, base + timedelta(minutes=30)).overlaps(
        Interval(base - timedelta(minutes=30), base)
    )
    with pytest.raises(ValueError, match="interval end"):
        Interval(base + timedelta(minutes=30), base)


def test_generate_slots_on_a_regular_weekday() -> None:
    slots = _slots(date_from=date(2026, 12, 2))
    assert len(slots) == 42
    assert slots[0].start == _at(date(2026, 12, 2), 8)
    assert slots[0].end == _at(date(2026, 12, 2), 8, 45)
    assert slots[-1].start == _at(date(2026, 12, 2), 18, 15)
    assert slots[-1].end == _at(date(2026, 12, 2), 19)
    for previous, current in itertools.pairwise(slots):
        assert current.start - previous.start == timedelta(minutes=15)
    assert all(slot.service_code == "LIM" for slot in slots)
    assert all(slot.practitioner_id == "D01" for slot in slots)
    assert all(slot.branch == "URD" for slot in slots)


def test_sunday_and_holidays_have_no_slots() -> None:
    assert _slots(date_from=date(2026, 12, 6)) == []
    assert _slots(date_from=date(2026, 12, 25)) == []


def test_practitioner_day_and_branch_rules() -> None:
    # D03 works Tuesday, Thursday and Saturday only at SAM.
    assert (
        _slots(service_code="ORV", practitioner_id="D03", branch="SAM", date_from=date(2026, 12, 7))
        == []
    )
    assert _slots(
        service_code="ORV", practitioner_id="D03", branch="SAM", date_from=date(2026, 12, 8)
    )
    assert (
        _slots(service_code="ORV", practitioner_id="D03", branch="URD", date_from=date(2026, 12, 8))
        == []
    )
    # D02: Monday at URD, Wednesday at SAM.
    assert _slots(practitioner_id="D02", branch="URD", date_from=date(2026, 12, 2)) == []
    assert _slots(practitioner_id="D02", branch="SAM", date_from=date(2026, 12, 2))
    assert _slots(practitioner_id="D02", branch="URD", date_from=date(2026, 12, 7))


def test_booked_intervals_are_excluded() -> None:
    busy = Interval(_at(date(2026, 12, 2), 8), _at(date(2026, 12, 2), 9))
    slots = _slots(date_from=date(2026, 12, 2), booked=(busy,))
    assert slots[0].start == _at(date(2026, 12, 2), 9)
    assert all(not busy.overlaps(Interval(slot.start, slot.end)) for slot in slots)


def test_lead_time_is_respected() -> None:
    now = _at(date(2026, 12, 2), 8)
    slots = _slots(date_from=date(2026, 12, 2), now=now, min_lead_minutes=60)
    assert slots[0].start == _at(date(2026, 12, 2), 9)
    slots = _slots(date_from=date(2026, 12, 2), now=now, min_lead_minutes=0)
    assert slots[0].start == _at(date(2026, 12, 2), 8)


def test_naive_now_is_interpreted_in_guayaquil_time() -> None:
    naive = datetime(2026, 12, 2, 8, 0)
    slots = _slots(date_from=date(2026, 12, 2), now=naive)  # type: ignore[arg-type]
    assert slots
    assert slots[0].start.tzinfo == TZ


def test_slot_never_crosses_closing_time() -> None:
    saturday = date(2026, 12, 5)
    slots = _slots(service_code="CON", practitioner_id="D04", date_from=saturday)
    closing = datetime.combine(saturday, OPENING_HOURS[5].end, tzinfo=TZ)
    assert slots
    assert all(slot.end <= closing for slot in slots)
    assert slots[-1].end == closing


def test_date_range_is_inclusive() -> None:
    slots = _slots(date_from=date(2026, 12, 2), date_to=date(2026, 12, 3))
    days = {slot.start.date() for slot in slots}
    assert days == {date(2026, 12, 2), date(2026, 12, 3)}
    assert _slots(date_from=date(2026, 12, 3), date_to=date(2026, 12, 2)) == []


def test_invalid_branch_returns_no_slots() -> None:
    assert _slots(branch="XXX", date_from=date(2026, 12, 2)) == []


def test_load_holidays_returns_aware_dates() -> None:
    assert date(2026, 12, 25) in HOLIDAYS
    assert date(2027, 1, 1) in HOLIDAYS
    assert date(2026, 12, 24) not in HOLIDAYS


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 12, 1), date(2026, 12, 1)),
        (date(2026, 12, 5), date(2026, 12, 5)),
        (date(2026, 12, 6), date(2026, 12, 7)),
        (date(2026, 12, 13), date(2026, 12, 14)),
    ],
)
def test_next_open_day(day: date, expected: date) -> None:
    assert next_open_day(day) == expected


@given(
    st.sampled_from(["LIM", "CON", "RES", "END"]),
    st.sampled_from(["D01", "D02", "D04"]),
    st.dates(min_value=date(2026, 12, 1), max_value=date(2026, 12, 19)),
    st.lists(
        st.tuples(
            st.integers(min_value=8, max_value=18),
            st.integers(min_value=0, max_value=45),
            st.integers(min_value=15, max_value=120),
        ),
        max_size=4,
    ),
)
def test_property_slots_are_valid(
    service_code: str, practitioner_id: str, day: date, busy_specs: list[tuple[int, int, int]]
) -> None:
    branch = "SAM" if practitioner_id == "D02" else "URD"
    booked = tuple(
        Interval(
            _at(day, hour, minute),
            _at(day, hour, minute) + timedelta(minutes=duration),
        )
        for hour, minute, duration in busy_specs
    )
    slots = _slots(
        service_code=service_code,
        practitioner_id=practitioner_id,
        branch=branch,
        date_from=day,
        booked=booked,
    )
    service = service_by_code(service_code)
    practitioner = practitioner_by_id(practitioner_id)
    allowed_weekdays = practitioner.schedule.get(branch, ())
    for slot in slots:
        assert slot.start.weekday() in allowed_weekdays
        assert slot.start.date() not in HOLIDAYS
        assert slot.start.minute % 15 == 0
        assert slot.start.second == 0
        assert slot.end - slot.start == timedelta(minutes=service.duration_min)
        assert slot.start >= DEMO_NOW + timedelta(minutes=60)
        if slot.start.weekday() in OPENING_HOURS:
            assert slot.start.time() >= OPENING_HOURS[slot.start.weekday()].start
            assert slot.end.time() <= OPENING_HOURS[slot.start.weekday()].end
        for interval in booked:
            assert not interval.overlaps(Interval(slot.start, slot.end))
