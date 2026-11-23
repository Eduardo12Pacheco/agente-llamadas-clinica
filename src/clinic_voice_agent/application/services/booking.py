"""Booking, rescheduling and cancellation with business rules (S7, T7)."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, timedelta
from typing import Any

from clinic_voice_agent.application.ports import (
    AppointmentRepository,
    AuditLogPort,
    PatientRepository,
)
from clinic_voice_agent.domain.clinic import (
    OPENING_HOURS,
    SERVICES,
    Service,
    practitioner_by_id,
)
from clinic_voice_agent.domain.clock import TZ, Clock
from clinic_voice_agent.domain.models import (
    AppointmentChangeRecord,
    AppointmentRecord,
    PatientRecord,
)
from clinic_voice_agent.domain.schedule import Interval, load_holidays

MIN_LEAD_MINUTES = 60
PAEDIATRIC_MAX_AGE = 14
GRID_MINUTES = 15
ADULT_AGE = 18
ENDODONTICS = frozenset({"END", "ENM"})


class BookingError(Exception):
    """Base error of the booking service."""


class SlotTaken(BookingError):
    """The requested slot is no longer free."""


class NotOwner(BookingError):
    """The appointment does not belong to the verified subject."""


class ServiceRuleViolation(BookingError):
    """The service cannot be provided to this patient at this time."""


class AppointmentNotFound(BookingError):
    """The appointment id does not exist."""


def age_at(birth_date: date, now: datetime) -> int:
    """Full years between ``birth_date`` and ``now``."""
    today = now.date()
    years = today.year - birth_date.year
    if (today.month, today.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years


def _completed_before(
    appointments: AppointmentRepository, patient_id: str, service_code: str, before: datetime
) -> bool:
    completed = appointments.list_for_patient(patient_id, statuses=("completed",))
    return any(
        appointment.service_code == service_code and appointment.start_at < before
        for appointment in completed
    )


def _next_appointment_id(appointments: AppointmentRepository) -> str:
    rows = appointments.list_range(
        datetime(2000, 1, 1, tzinfo=TZ),
        datetime(2100, 1, 1, tzinfo=TZ),
    )
    numbers = [int(row.id[1:]) for row in rows if row.id.startswith("A") and row.id[1:].isdigit()]
    return f"A{max(numbers, default=0) + 1:04d}"


class BookingService:
    """Enforce ownership, service eligibility and slot availability."""

    def __init__(
        self,
        patients: PatientRepository,
        appointments: AppointmentRepository,
        audit: AuditLogPort,
        clock: Clock,
    ) -> None:
        self._patients = patients
        self._appointments = appointments
        self._audit = audit
        self._clock = clock

    def book(  # noqa: PLR0913 - documented keyword-only public API
        self,
        *,
        patient_id: str,
        service_code: str,
        branch: str,
        start_at: datetime,
        practitioner_id: str | None = None,
        call_id: str | None = None,
        now: datetime | None = None,
    ) -> AppointmentRecord:
        """Create a scheduled appointment for ``patient_id``."""
        reference = now or self._clock.now()
        patient = self._require_patient(patient_id)
        service = self._require_service(service_code)
        practitioner = self._require_practitioner(
            practitioner_id or service.practitioner_ids[0], service
        )
        end_at = start_at + timedelta(minutes=service.duration_min)
        self._validate_slot(service, practitioner, branch, start_at, end_at, reference)
        self._validate_rules(patient, service, practitioner, start_at, reference)
        self._ensure_free(practitioner, start_at, end_at, ignore=None)
        appointment = AppointmentRecord(
            id=_next_appointment_id(self._appointments),
            patient_id=patient_id,
            service_code=service.code,
            practitioner_id=practitioner,
            branch=branch,
            start_at=start_at,
            end_at=end_at,
            status="scheduled",
            created_by_call_id=call_id,
            created_at=reference,
            updated_at=reference,
        )
        created = self._appointments.add(appointment)
        self._audit.append(
            event="booking.created",
            actor="clinic-voice",
            call_id=call_id,
            payload={
                "appointment_id": created.id,
                "patient_id": patient_id,
                "service_code": service.code,
                "start_at": start_at.isoformat(),
            },
        )
        return created

    def reschedule(  # noqa: PLR0913 - documented keyword-only public API
        self,
        *,
        patient_id: str,
        appointment_id: str,
        start_at: datetime,
        practitioner_id: str | None = None,
        call_id: str | None = None,
        now: datetime | None = None,
    ) -> AppointmentRecord:
        """Move an existing appointment owned by ``patient_id``."""
        reference = now or self._clock.now()
        patient = self._require_patient(patient_id)
        appointment = self._require_owned(patient_id, appointment_id)
        if appointment.status != "scheduled":
            raise ServiceRuleViolation("only scheduled appointments can be rescheduled")
        service = self._require_service(appointment.service_code)
        target_practitioner = practitioner_id or appointment.practitioner_id
        practitioner = self._require_practitioner(target_practitioner, service)
        end_at = start_at + timedelta(minutes=service.duration_min)
        self._validate_slot(service, practitioner, appointment.branch, start_at, end_at, reference)
        self._validate_rules(patient, service, practitioner, start_at, reference)
        self._ensure_free(
            practitioner,
            start_at,
            end_at,
            ignore=(appointment.start_at, appointment.end_at),
        )
        updated = self._appointments.update_schedule(
            appointment.id,
            start_at=start_at,
            end_at=end_at,
            practitioner_id=practitioner,
            updated_at=reference,
        )
        if not updated:
            raise AppointmentNotFound(appointment_id)
        self._appointments.add_change(
            AppointmentChangeRecord(
                id=0,
                appointment_id=appointment.id,
                kind="reschedule",
                at=reference,
                call_id=call_id,
            )
        )
        self._audit.append(
            event="booking.rescheduled",
            actor="clinic-voice",
            call_id=call_id,
            payload={
                "appointment_id": appointment.id,
                "patient_id": patient_id,
                "start_at": start_at.isoformat(),
            },
        )
        return self._appointments.get(appointment.id) or appointment

    def cancel(
        self,
        *,
        patient_id: str,
        appointment_id: str,
        reason: str | None = None,
        call_id: str | None = None,
        now: datetime | None = None,
    ) -> AppointmentRecord:
        """Cancel an appointment owned by ``patient_id``."""
        reference = now or self._clock.now()
        appointment = self._require_owned(patient_id, appointment_id)
        if appointment.status != "scheduled":
            raise ServiceRuleViolation("only scheduled appointments can be cancelled")
        self._appointments.update_status(
            appointment.id,
            "cancelled",
            cancelled_reason=reason,
            updated_at=reference,
        )
        self._appointments.add_change(
            AppointmentChangeRecord(
                id=0,
                appointment_id=appointment.id,
                kind="cancel",
                at=reference,
                call_id=call_id,
            )
        )
        self._audit.append(
            event="booking.cancelled",
            actor="clinic-voice",
            call_id=call_id,
            payload={
                "appointment_id": appointment.id,
                "patient_id": patient_id,
                "reason": reason,
            },
        )
        return self._appointments.get(appointment.id) or appointment

    def hours_until(self, appointment: AppointmentRecord, now: datetime) -> float:
        """Hours from ``now`` to the appointment start (negative when past)."""
        return (appointment.start_at - now).total_seconds() / 3600

    def reschedules_last_24h(self, appointment_id: str, now: datetime) -> int:
        """Number of reschedule changes written in the last 24 hours."""
        return self._appointments.count_changes_last_24h(appointment_id, now, kind="reschedule")

    def _require_patient(self, patient_id: str) -> PatientRecord:
        patient = self._patients.get(patient_id)
        if patient is None or patient.erased_at is not None:
            raise ServiceRuleViolation("patient not found")
        return patient

    def _require_service(self, service_code: str) -> Service:
        service = SERVICES.get(service_code.upper())
        if service is None:
            raise ServiceRuleViolation(f"unknown service: {service_code}")
        return service

    def _require_practitioner(self, practitioner_id: str, service: Service) -> str:
        if practitioner_id not in service.practitioner_ids:
            raise ServiceRuleViolation("the practitioner does not provide this service")
        practitioner_by_id(practitioner_id)
        return practitioner_id

    def _require_owned(self, patient_id: str, appointment_id: str) -> AppointmentRecord:
        appointment = self._appointments.get(appointment_id)
        if appointment is None:
            raise AppointmentNotFound(appointment_id)
        if appointment.patient_id != patient_id:
            raise NotOwner("the appointment belongs to another patient")
        return appointment

    def _validate_slot(  # noqa: PLR0913, PLR0917 - internal rule helper
        self,
        service: Service,
        practitioner_id: str,
        branch: str,
        start_at: datetime,
        end_at: datetime,
        now: datetime,
    ) -> None:
        practitioner = practitioner_by_id(practitioner_id)
        if branch not in practitioner.schedule:
            raise ServiceRuleViolation("the practitioner does not work at that branch")
        if start_at.weekday() not in practitioner.schedule[branch]:
            raise ServiceRuleViolation("the practitioner does not work that day")
        hours = OPENING_HOURS.get(start_at.weekday())
        if hours is None:
            raise ServiceRuleViolation("the clinic is closed that day")
        if start_at.time() < hours.start or end_at.time() > hours.end:
            raise ServiceRuleViolation("outside opening hours")
        if start_at.date() in load_holidays():
            raise ServiceRuleViolation("the clinic is closed on a holiday")
        if start_at.minute % GRID_MINUTES != 0 or start_at.second != 0:
            raise ServiceRuleViolation("the slot is not on the 15-minute grid")
        if start_at < now + timedelta(minutes=MIN_LEAD_MINUTES):
            raise ServiceRuleViolation("the slot is too soon")
        if end_at - start_at != timedelta(minutes=service.duration_min):
            raise ServiceRuleViolation("invalid duration")

    def _validate_rules(
        self,
        patient: PatientRecord,
        service: Service,
        practitioner_id: str,
        start_at: datetime,
        now: datetime,
    ) -> None:
        age = age_at(patient.birth_date, now)
        if service.min_age is not None and age < service.min_age:
            raise ServiceRuleViolation(f"service requires age >= {service.min_age}")
        if service.max_age is not None and age > service.max_age:
            raise ServiceRuleViolation(f"service requires age <= {service.max_age}")
        if service.code == "CON" and age < PAEDIATRIC_MAX_AGE and practitioner_id != "D04":
            raise ServiceRuleViolation("minors must see the paediatric practitioner")
        if service.code in ENDODONTICS and not _completed_before(
            self._appointments, patient.id, "CON", start_at
        ):
            raise ServiceRuleViolation("endodontics requires a prior consultation")
        if service.code == "ORC" and not _completed_before(
            self._appointments, patient.id, "ORV", start_at
        ):
            raise ServiceRuleViolation("orthodontic control requires a prior valuation")

    def _ensure_free(
        self,
        practitioner_id: str,
        start_at: datetime,
        end_at: datetime,
        *,
        ignore: tuple[datetime, datetime] | None,
    ) -> None:
        target = Interval(start_at, end_at)
        for booked_start, booked_end in self._appointments.booked_intervals(
            practitioner_id, start_at, end_at
        ):
            if ignore is not None and (booked_start, booked_end) == ignore:
                continue
            if target.overlaps(Interval(booked_start, booked_end)):
                raise SlotTaken("the slot is already booked")


def serialize_appointment(appointment: AppointmentRecord) -> Mapping[str, Any]:
    """Return the P2 fields of an appointment for tool results."""
    return {
        "appointment_id": appointment.id,
        "start_at": appointment.start_at.isoformat(),
        "end_at": appointment.end_at.isoformat(),
        "service": appointment.service_code,
        "practitioner_id": appointment.practitioner_id,
        "branch": appointment.branch,
        "status": appointment.status,
    }


__all__ = [
    "AppointmentNotFound",
    "BookingError",
    "BookingService",
    "NotOwner",
    "ServiceRuleViolation",
    "SlotTaken",
    "age_at",
    "serialize_appointment",
]
