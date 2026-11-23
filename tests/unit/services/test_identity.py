"""Identity service tests: self, guardian, lockout and window expiry (S6, T7)."""

from __future__ import annotations

from datetime import timedelta

from clinic_voice_agent.application.services.identity import IdentityService, VerifyOutcome
from clinic_voice_agent.domain.clock import DEMO_NOW


def test_self_verification_returns_the_patient(clinic) -> None:
    bundle = clinic.bundle
    patient = bundle.patients.get("P0001")
    assert patient is not None
    result = bundle.identity.verify(patient.cedula, patient.birth_date, DEMO_NOW)
    assert result.outcome is VerifyOutcome.OK
    assert result.patient is not None
    assert result.patient.id == "P0001"
    assert result.acting_for is None
    assert bundle.audit.verify().ok


def test_wrong_birth_date_fails_without_revealing_the_reason(clinic) -> None:
    bundle = clinic.bundle
    patient = bundle.patients.get("P0001")
    assert patient is not None
    wrong = patient.birth_date.replace(year=patient.birth_date.year - 1)
    result = bundle.identity.verify(patient.cedula, wrong, DEMO_NOW)
    assert result.outcome is VerifyOutcome.FAILED
    assert result.patient is None
    assert result.attempts_remaining == 2


def test_guardian_verifies_with_the_minors_birth_date(clinic) -> None:
    bundle = clinic.bundle
    guardian = bundle.patients.get("P0004")
    minor = bundle.patients.get("P0050")
    assert guardian is not None
    assert minor is not None
    result = bundle.identity.verify(guardian.cedula, minor.birth_date, DEMO_NOW)
    assert result.outcome is VerifyOutcome.OK
    assert result.patient is not None
    assert result.patient.id == "P0004"
    assert result.acting_for is not None
    assert result.acting_for.id == "P0050"


def test_unknown_cedula_still_counts_as_a_failure(clinic) -> None:
    bundle = clinic.bundle
    result = bundle.identity.verify("2899999999", DEMO_NOW.date(), DEMO_NOW)
    assert result.outcome is VerifyOutcome.FAILED


def test_three_failures_lock_the_cedula_across_service_instances(clinic) -> None:
    bundle = clinic.bundle
    patient = bundle.patients.get("P0007")
    assert patient is not None
    wrong = patient.birth_date.replace(year=patient.birth_date.year - 1)
    for expected in ("FAILED", "FAILED", "LOCKED"):
        result = bundle.identity.verify(patient.cedula, wrong, DEMO_NOW)
        assert result.outcome.name == expected
    fresh = IdentityService(
        bundle.patients,
        bundle.attempts,
        bundle.audit,
        salt="test-salt",
        allow_synthetic=True,
    )
    assert fresh.is_locked(patient.cedula, DEMO_NOW) is True
    locked = fresh.verify(patient.cedula, patient.birth_date, DEMO_NOW)
    assert locked.outcome is VerifyOutcome.LOCKED


def test_lock_expires_after_fifteen_minutes(clinic) -> None:
    bundle = clinic.bundle
    patient = bundle.patients.get("P0007")
    assert patient is not None
    wrong = patient.birth_date.replace(year=patient.birth_date.year - 1)
    for _ in range(3):
        bundle.identity.verify(patient.cedula, wrong, DEMO_NOW)
    later = DEMO_NOW + timedelta(minutes=16)
    assert bundle.identity.is_locked(patient.cedula, later) is False
