"""Patient registration with LOPDP consent and guardian rules (T7)."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime

from clinic_voice_agent.application.ports import AuditLogPort, PatientRepository
from clinic_voice_agent.domain.cedula import normalize_cedula, validate_cedula
from clinic_voice_agent.domain.clinic import BRANCHES
from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import PatientRecord

ADULT_AGE = 18
_EMAIL = re.compile(r"^[\w.+-]+@[\w-]+(?:\.[\w-]+)+$")


class PatientRegistrationError(Exception):
    """The registration data violates a business or privacy rule."""


def _age(birth_date: date, now: datetime) -> int:
    today = now.date()
    years = today.year - birth_date.year
    if (today.month, today.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years


def _slug(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return ".".join(part for part in re.split(r"\s+", folded.lower().strip()) if part)


class PatientService:
    """Register new patients, requiring explicit LOPDP consent and a guardian for minors."""

    def __init__(
        self,
        patients: PatientRepository,
        audit: AuditLogPort,
        clock: Clock,
        *,
        allow_synthetic: bool = True,
    ) -> None:
        self._patients = patients
        self._audit = audit
        self._clock = clock
        self._allow_synthetic = allow_synthetic

    def register(  # noqa: PLR0913 - documented keyword-only public API
        self,
        *,
        full_name: str,
        cedula: str,
        birth_date: date,
        phone: str,
        consent_lopdp: bool,
        email: str | None = None,
        branch: str = "URD",
        insurer: str | None = None,
        guardian_cedula: str | None = None,
        call_id: str | None = None,
        now: datetime | None = None,
    ) -> PatientRecord:
        """Create a patient row; never overwrite an existing cédula."""
        reference = now or self._clock.now()
        normalized = normalize_cedula(cedula)
        if not validate_cedula(normalized, allow_synthetic=self._allow_synthetic):
            raise PatientRegistrationError("invalid cédula")
        if not consent_lopdp:
            raise PatientRegistrationError("explicit LOPDP consent is required")
        if not full_name.strip() or not phone.strip():
            raise PatientRegistrationError("full name and phone are required")
        if branch not in BRANCHES:
            raise PatientRegistrationError("unknown branch")
        if email is not None and email and not _EMAIL.match(email):
            raise PatientRegistrationError("invalid email")
        if self._patients.find_by_cedula(normalized) is not None:
            raise PatientRegistrationError("cédula already registered")

        guardian: PatientRecord | None = None
        if _age(birth_date, reference) < ADULT_AGE:
            if not guardian_cedula or not guardian_cedula.strip():
                raise PatientRegistrationError("minors require a legal guardian")
            guardian = self._patients.find_by_cedula(normalize_cedula(guardian_cedula))
            if guardian is None or guardian.erased_at is not None:
                raise PatientRegistrationError("guardian not found")
            if _age(guardian.birth_date, reference) < ADULT_AGE:
                raise PatientRegistrationError("the guardian must be an adult")

        patient = PatientRecord(
            id=self._next_patient_id(),
            full_name=full_name.strip(),
            cedula=normalized,
            birth_date=birth_date,
            sex="F",
            phone=phone.strip(),
            email=(email or f"{_slug(full_name)}@paciente.example").lower(),
            preferred_branch=branch,
            insurer=insurer,
            guardian_id=guardian.id if guardian is not None else None,
            consent_lopdp_at=reference,
        )
        created = self._patients.add(patient)
        self._audit.append(
            event="patient.registered",
            actor="clinic-voice",
            call_id=call_id,
            payload={
                "patient_id": created.id,
                "branch": created.preferred_branch,
                "guardian_id": created.guardian_id,
            },
        )
        return created

    def _next_patient_id(self) -> str:
        rows = self._patients.search("", limit=1000)
        numbers = [
            int(row.id[1:]) for row in rows if row.id.startswith("P") and row.id[1:].isdigit()
        ]
        return f"P{max(numbers, default=0) + 1:04d}"


__all__ = ["PatientRegistrationError", "PatientService"]
