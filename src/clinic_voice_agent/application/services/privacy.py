"""LOPDP data-subject erasure (S12, CLINIC.md section 9, T7)."""

from __future__ import annotations

from datetime import datetime

from clinic_voice_agent.application.ports import AuditLogPort, PatientRepository
from clinic_voice_agent.domain.clock import Clock


class PrivacyService:
    """Anonymize P1-P3 data and leave a hash-chained tombstone event."""

    def __init__(self, patients: PatientRepository, audit: AuditLogPort, clock: Clock) -> None:
        self._patients = patients
        self._audit = audit
        self._clock = clock

    def erase(self, patient_id: str, *, actor: str, now: datetime | None = None) -> bool:
        """Anonymize a patient's contact and clinical data; idempotent per patient."""
        reference = now or self._clock.now()
        patient = self._patients.get(patient_id)
        if patient is None:
            return False
        anonymized = self._patients.anonymize(patient_id, now=reference)
        self._patients.anonymize_clinical(patient_id)
        if not anonymized:
            return False
        self._audit.append(
            event="privacy.erased",
            actor=actor,
            call_id=None,
            payload={
                "patient_id": patient_id,
                "tombstone": True,
                "erased_at": reference.isoformat(),
            },
        )
        return True


__all__ = ["PrivacyService"]
