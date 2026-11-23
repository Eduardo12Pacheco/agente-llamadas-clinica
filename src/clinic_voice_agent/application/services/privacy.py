"""LOPDP data-subject erasure (S12, CLINIC.md section 9, T7)."""

from __future__ import annotations

import contextlib
from datetime import datetime
from pathlib import Path

from clinic_voice_agent.application.ports import AuditLogPort, CallRepository, PatientRepository
from clinic_voice_agent.domain.clock import Clock


class PrivacyService:
    """Anonymize P1-P3 data and leave a hash-chained tombstone event."""

    def __init__(
        self,
        patients: PatientRepository,
        audit: AuditLogPort,
        clock: Clock,
        *,
        calls: CallRepository | None = None,
        recordings_dir: Path | None = None,
    ) -> None:
        self._patients = patients
        self._audit = audit
        self._clock = clock
        self._calls = calls
        self._recordings_dir = recordings_dir

    def erase(self, patient_id: str, *, actor: str, now: datetime | None = None) -> bool:
        """Anonymize a patient's contact and clinical data; idempotent per patient."""
        reference = now or self._clock.now()
        patient = self._patients.get(patient_id)
        if patient is None:
            return False
        recordings = self._recording_calls(patient_id)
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
        self._erase_recordings(recordings)
        return True

    def _recording_calls(self, patient_id: str) -> list[tuple[str, str]]:
        """Collect ``(call_id, recording_name)`` before the patient is anonymized."""
        if self._calls is None:
            return []
        collected: list[tuple[str, str]] = []
        for call in self._calls.list(limit=1_000_000):
            if call.patient_id == patient_id and call.recording_path:
                collected.append((call.id, Path(call.recording_path).name))
        return collected

    def _erase_recordings(self, recordings: list[tuple[str, str]]) -> None:
        """Delete P3 recordings of the erased patient and clear their paths."""
        for call_id, name in recordings:
            if self._recordings_dir is not None:
                with contextlib.suppress(OSError):
                    (self._recordings_dir / name).unlink(missing_ok=True)
            if self._calls is not None:
                self._calls.update(call_id, recording_path=None)
            self._audit.append(
                event="privacy.recording_erased",
                actor="privacy",
                call_id=call_id,
                payload={"file": name, "patient_id": "erased"},
            )


__all__ = ["PrivacyService"]
