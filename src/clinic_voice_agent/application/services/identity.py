"""Identity verification service backed by the persisted attempts table (S6, D18)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from clinic_voice_agent.application.ports import (
    AttemptRepository,
    AuditLogPort,
    PatientRepository,
)
from clinic_voice_agent.domain.cedula import normalize_cedula
from clinic_voice_agent.domain.identity import (
    FAILURE_WINDOW,
    MAX_FAILED_ATTEMPTS,
    IdentityPolicy,
    hash_cedula,
)
from clinic_voice_agent.domain.models import PatientRecord


class VerifyOutcome(StrEnum):
    """Result of a full cédula + birth-date verification attempt."""

    OK = "ok"
    FAILED = "failed"
    LOCKED = "locked"


@dataclass(frozen=True, slots=True)
class VerifyResult:
    """Outcome of one verification, including the guardian relationship."""

    outcome: VerifyOutcome
    patient: PatientRecord | None = None
    acting_for: PatientRecord | None = None
    attempts_remaining: int = MAX_FAILED_ATTEMPTS

    @property
    def ok(self) -> bool:
        """Return whether the verification succeeded."""
        return self.outcome is VerifyOutcome.OK


class IdentityService:
    """Check cédula + birth date, lock after three failures and audit every attempt."""

    def __init__(
        self,
        patients: PatientRepository,
        attempts: AttemptRepository,
        audit: AuditLogPort,
        *,
        salt: str,
        allow_synthetic: bool = True,
    ) -> None:
        self._patients = patients
        self._attempts = attempts
        self._audit = audit
        self._salt = salt
        self._allow_synthetic = allow_synthetic

    def verify(
        self,
        cedula: str,
        birth_date: date,
        now: datetime,
        *,
        call_id: str | None = None,
    ) -> VerifyResult:
        """Verify a caller; a guardian may verify with a minor's birth date."""
        normalized = normalize_cedula(cedula)
        if self.is_locked(normalized, now):
            return VerifyResult(VerifyOutcome.LOCKED, attempts_remaining=0)

        candidate = self._patients.find_by_cedula(normalized)
        if candidate is not None:
            if candidate.birth_date == birth_date:
                self._record_attempt(normalized, call_id, now, success=True)
                self._audit.append(
                    event="identity.verified",
                    actor="clinic-voice",
                    call_id=call_id,
                    payload={"patient_id": candidate.id},
                )
                return VerifyResult(VerifyOutcome.OK, patient=candidate)
            for minor in self._patients.list_for_guardian(candidate.id):
                if minor.birth_date == birth_date:
                    self._record_attempt(normalized, call_id, now, success=True)
                    self._audit.append(
                        event="identity.verified",
                        actor="clinic-voice",
                        call_id=call_id,
                        payload={"patient_id": candidate.id, "acting_for": minor.id},
                    )
                    return VerifyResult(VerifyOutcome.OK, patient=candidate, acting_for=minor)

        return self._failed(normalized, call_id, now)

    def is_locked(self, cedula: str, now: datetime) -> bool:
        """Return whether the cédula has three failures inside the sliding window."""
        digest = hash_cedula(cedula, self._salt)
        failures = self._attempts.count_failures(digest, since=now - FAILURE_WINDOW)
        return failures >= MAX_FAILED_ATTEMPTS

    def _failed(self, cedula: str, call_id: str | None, now: datetime) -> VerifyResult:
        digest = hash_cedula(cedula, self._salt)
        self._record_attempt(cedula, call_id, now, success=False)
        failures = self._attempts.count_failures(digest, since=now - FAILURE_WINDOW)
        decision = IdentityPolicy.register_failure(failures, now)
        self._audit.append(
            event="identity.failed",
            actor="clinic-voice",
            call_id=call_id,
            payload={"attempts": failures},
        )
        if decision.locked:
            self._audit.append(
                event="identity.locked",
                actor="clinic-voice",
                call_id=call_id,
                payload={
                    "locked_until": decision.locked_until.isoformat()
                    if decision.locked_until is not None
                    else None
                },
            )
            return VerifyResult(VerifyOutcome.LOCKED, attempts_remaining=0)
        return VerifyResult(
            VerifyOutcome.FAILED,
            attempts_remaining=decision.attempts_remaining,
        )

    def _record_attempt(
        self, cedula: str, call_id: str | None, now: datetime, *, success: bool
    ) -> None:
        self._attempts.add(
            cedula_hash=hash_cedula(cedula, self._salt),
            call_id=call_id,
            at=now,
            success=success,
        )


__all__ = ["IdentityService", "VerifyOutcome", "VerifyResult"]
