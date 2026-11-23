"""Booking, reschedule and cancellation service tests (S7, T7)."""

from __future__ import annotations

from datetime import date, datetime

import pytest

from clinic_voice_agent.application.services.booking import (
    NotOwner,
    ServiceRuleViolation,
    SlotTaken,
)
from clinic_voice_agent.domain.clock import DEMO_NOW, TZ


def _free_slot(clinic, service: str, *, branch: str, date_from: date, date_to: date):
    slots = clinic.bundle.scheduling.find_slots(
        service=service, branch=branch, date_from=date_from, date_to=date_to
    )
    assert slots, f"no free slot for {service} in {branch} between {date_from} and {date_to}"
    return slots[0]


def test_book_creates_an_appointment_and_audits_it(clinic) -> None:
    slot = _free_slot(
        clinic, "LIM", branch="URD", date_from=date(2026, 12, 2), date_to=date(2026, 12, 9)
    )
    appointment = clinic.bundle.booking.book(
        patient_id="P0003",
        service_code=slot.service_code,
        branch=slot.branch,
        practitioner_id=slot.practitioner_id,
        start_at=slot.start,
        call_id="CALL-T7",
    )
    assert appointment.id.startswith("A")
    assert appointment.patient_id == "P0003"
    assert appointment.status == "scheduled"
    assert clinic.bundle.appointments.get(appointment.id) is not None
    events = _audit_events(clinic, "booking.created")
    assert events


def test_booking_an_occupied_slot_raises_slot_taken(clinic) -> None:
    slot = _free_slot(
        clinic, "LIM", branch="URD", date_from=date(2026, 12, 2), date_to=date(2026, 12, 9)
    )
    kwargs = {
        "service_code": slot.service_code,
        "branch": slot.branch,
        "practitioner_id": slot.practitioner_id,
        "start_at": slot.start,
    }
    clinic.bundle.booking.book(patient_id="P0003", **kwargs)
    with pytest.raises(SlotTaken):
        clinic.bundle.booking.book(patient_id="P0003", **kwargs)


def test_wrong_owner_cannot_reschedule(clinic) -> None:
    slot = _free_slot(
        clinic, "LIM", branch="URD", date_from=date(2026, 12, 16), date_to=date(2026, 12, 23)
    )
    with pytest.raises(NotOwner):
        clinic.bundle.booking.reschedule(
            patient_id="P0002",
            appointment_id="A0001",
            start_at=slot.start,
            practitioner_id=slot.practitioner_id,
        )


def test_reschedule_moves_the_appointment_and_writes_a_change(clinic) -> None:
    slot = _free_slot(
        clinic, "LIM", branch="URD", date_from=date(2026, 12, 16), date_to=date(2026, 12, 23)
    )
    updated = clinic.bundle.booking.reschedule(
        patient_id="P0001",
        appointment_id="A0002",
        start_at=slot.start,
        practitioner_id=slot.practitioner_id,
        call_id="CALL-T7",
    )
    assert updated.id == "A0002"
    assert updated.start_at == slot.start
    assert updated.status == "scheduled"
    changes = _changes(clinic, "A0002")
    assert any(change.kind == "reschedule" for change in changes)


def test_cancel_marks_the_appointment_and_writes_a_change(clinic) -> None:
    cancelled = clinic.bundle.booking.cancel(
        patient_id="P0001",
        appointment_id="A0001",
        reason="viaje",
        call_id="CALL-T7",
    )
    assert cancelled.status == "cancelled"
    assert cancelled.cancelled_reason == "viaje"
    changes = _changes(clinic, "A0001")
    assert any(change.kind == "cancel" for change in changes)
    assert _audit_events(clinic, "booking.cancelled")


def test_hours_until_and_reschedules_last_24h(clinic) -> None:
    appointment = clinic.bundle.appointments.get("A0001")
    assert appointment is not None
    assert round(clinic.bundle.booking.hours_until(appointment, DEMO_NOW)) == 23
    assert clinic.bundle.booking.reschedules_last_24h("A0003", DEMO_NOW) == 1


@pytest.mark.parametrize(
    ("patient_id", "service_code", "practitioner_id", "branch", "start_at"),
    [
        ("P0050", "BLA", "D01", "URD", datetime(2026, 12, 2, 8, 0, tzinfo=TZ)),
        ("P0003", "PED", "D04", "URD", datetime(2026, 12, 3, 8, 0, tzinfo=TZ)),
        ("P0003", "END", "D02", "URD", datetime(2026, 12, 4, 8, 0, tzinfo=TZ)),
        ("P0001", "ORC", "D03", "SAM", datetime(2026, 12, 3, 8, 0, tzinfo=TZ)),
        ("P0050", "CON", "D01", "URD", datetime(2026, 12, 3, 8, 0, tzinfo=TZ)),
    ],
)
def test_service_rules_reject_invalid_bookings(  # noqa: PLR0913, PLR0917
    clinic, patient_id, service_code, practitioner_id, branch, start_at
) -> None:
    with pytest.raises(ServiceRuleViolation):
        clinic.bundle.booking.book(
            patient_id=patient_id,
            service_code=service_code,
            branch=branch,
            practitioner_id=practitioner_id,
            start_at=start_at,
        )


def test_endodontics_allowed_after_a_completed_consultation(clinic) -> None:
    slot = _free_slot(
        clinic, "END", branch="URD", date_from=date(2026, 12, 2), date_to=date(2026, 12, 15)
    )
    appointment = clinic.bundle.booking.book(
        patient_id="P0006",
        service_code="END",
        branch=slot.branch,
        practitioner_id=slot.practitioner_id,
        start_at=slot.start,
    )
    assert appointment.service_code == "END"


def test_orthodontic_control_allowed_after_a_completed_valuation(clinic) -> None:
    slot = _free_slot(
        clinic, "ORC", branch="SAM", date_from=date(2026, 12, 2), date_to=date(2026, 12, 15)
    )
    appointment = clinic.bundle.booking.book(
        patient_id="P0005",
        service_code="ORC",
        branch=slot.branch,
        practitioner_id=slot.practitioner_id,
        start_at=slot.start,
    )
    assert appointment.service_code == "ORC"


def _audit_events(clinic, event: str) -> list[object]:
    with clinic.engine.connect() as connection:
        rows = connection.exec_driver_sql(
            "SELECT event FROM audit_events WHERE event = ?", (event,)
        ).fetchall()
    return list(rows)


def _changes(clinic, appointment_id: str):
    with clinic.engine.connect() as connection:
        rows = connection.exec_driver_sql(
            "SELECT kind FROM appointment_changes WHERE appointment_id = ? ORDER BY id",
            (appointment_id,),
        ).fetchall()
    return [type("Change", (), {"kind": row[0]})() for row in rows]
