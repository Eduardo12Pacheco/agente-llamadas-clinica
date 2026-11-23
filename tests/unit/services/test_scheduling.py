"""Scheduling service tests (T7)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from clinic_voice_agent.application.services.scheduling import parse_slot_id


def test_find_slots_returns_at_most_four_spoken_slots(clinic) -> None:
    bundle = clinic.bundle
    slots = bundle.scheduling.find_slots(
        service="LIM",
        branch="URD",
        date_from=date(2026, 12, 2),
        date_to=date(2026, 12, 9),
    )
    assert 1 <= len(slots) <= 4
    first = slots[0]
    assert first.service_code == "LIM"
    assert first.branch == "URD"
    assert first.practitioner_id == "D01"
    assert "doctora Valeria Mendoza" in first.spoken
    assert "¿" not in first.spoken
    assert not any(character.isdigit() for character in first.spoken)


def test_find_slots_resolves_branch_and_practitioner_names(clinic) -> None:
    bundle = clinic.bundle
    slots = bundle.scheduling.find_slots(
        service="Limpieza dental",
        branch="Urdesa",
        practitioner="Valeria Mendoza",
        date_from=date(2026, 12, 2),
        date_to=date(2026, 12, 4),
    )
    assert slots
    assert {slot.practitioner_id for slot in slots} == {"D01"}


def test_part_of_day_filter(clinic) -> None:
    bundle = clinic.bundle
    morning = bundle.scheduling.find_slots(
        service="LIM",
        branch="URD",
        date_from=date(2026, 12, 2),
        date_to=date(2026, 12, 9),
        part_of_day="mañana",
    )
    afternoon = bundle.scheduling.find_slots(
        service="LIM",
        branch="URD",
        date_from=date(2026, 12, 2),
        date_to=date(2026, 12, 9),
        part_of_day="tarde",
    )
    assert all(slot.start.hour < 12 for slot in morning)
    assert all(slot.start.hour >= 12 for slot in afternoon)


def test_parse_slot_id_round_trips(clinic) -> None:
    bundle = clinic.bundle
    slot = bundle.scheduling.find_slots(
        service="RES", date_from=date(2026, 12, 10), date_to=date(2026, 12, 11)
    )[0]
    parsed = parse_slot_id(slot.slot_id)
    assert parsed.service_code == slot.service_code
    assert parsed.practitioner_id == slot.practitioner_id
    assert parsed.branch == slot.branch
    assert parsed.start == slot.start
    assert parsed.end == slot.end


def test_unknown_service_raises(clinic) -> None:
    with pytest.raises(ValueError, match="unknown service"):
        clinic.bundle.scheduling.find_slots(service="NOPE")


def test_returned_slots_do_not_overlap_existing_appointments(clinic) -> None:
    bundle = clinic.bundle
    slots = bundle.scheduling.find_slots(
        service="LIM", branch="URD", date_from=date(2026, 12, 2), date_to=date(2026, 12, 9)
    )
    assert slots
    start = min(slot.start for slot in slots)
    end = max(slot.end for slot in slots) + timedelta(days=1)
    appointments = bundle.appointments.list_range(start, end)
    for slot in slots:
        for appointment in appointments:
            if appointment.practitioner_id != slot.practitioner_id:
                continue
            overlaps = slot.start < appointment.end_at and appointment.start_at < slot.end
            assert not overlaps
