"""Tests for identity state, lockout and clearance policy (S6, D18)."""

from __future__ import annotations

from datetime import timedelta

import pytest

from clinic_voice_agent.domain.cedula import normalize_cedula
from clinic_voice_agent.domain.clock import DEMO_NOW
from clinic_voice_agent.domain.identity import (
    FAILURE_WINDOW,
    LOCK_DURATION,
    MAX_FAILED_ATTEMPTS,
    VERIFICATION_TTL,
    IdentityPolicy,
    IdentityState,
    IdentityStatus,
    hash_cedula,
)
from clinic_voice_agent.domain.models import Classification

CEDULA = "2801234564"
SALT = "test-salt"


def test_status_values_match_the_graph_state_contract() -> None:
    assert {status.value for status in IdentityStatus} == {
        "anonymous",
        "collecting_cedula",
        "confirming_cedula",
        "collecting_dob",
        "confirming_dob",
        "verified",
        "locked",
    }


def test_policy_constants_match_the_clinic_rules() -> None:
    assert timedelta(minutes=30) == VERIFICATION_TTL
    assert timedelta(minutes=15) == LOCK_DURATION
    assert timedelta(minutes=15) == FAILURE_WINDOW
    assert MAX_FAILED_ATTEMPTS == 3


def test_hash_cedula_is_deterministic_and_keyed() -> None:
    first = hash_cedula(CEDULA, SALT)
    second = hash_cedula(CEDULA, SALT)
    assert first == second
    assert len(first) == 64
    assert first != hash_cedula(CEDULA, "other-salt")
    assert first != CEDULA


def test_hash_cedula_normalizes_spaced_input() -> None:
    assert hash_cedula("2 8 0 1 2 3 4 5 6 4", SALT) == hash_cedula(CEDULA, SALT)
    assert hash_cedula(" 280-123-4564 ", SALT) == hash_cedula(CEDULA, SALT)
    assert normalize_cedula(CEDULA) == CEDULA


def test_verified_without_timestamps_is_not_trusted() -> None:
    state = IdentityState(status=IdentityStatus.VERIFIED)
    assert IdentityPolicy.is_verified(state, DEMO_NOW) is False


def test_locked_state_without_expiry_is_locked() -> None:
    assert IdentityPolicy.is_locked(IdentityState(status=IdentityStatus.LOCKED), DEMO_NOW) is True


def test_anonymous_state_has_no_clearance() -> None:
    state = IdentityState()
    assert IdentityPolicy.is_verified(state, DEMO_NOW) is False
    assert IdentityPolicy.clearance(state, DEMO_NOW) == Classification.P0


def test_verified_state_expires_after_thirty_minutes_of_inactivity() -> None:
    state = IdentityState(
        status=IdentityStatus.VERIFIED,
        patient_id="P0001",
        verified_at=DEMO_NOW,
        last_activity_at=DEMO_NOW,
    )
    assert IdentityPolicy.is_verified(state, DEMO_NOW + timedelta(minutes=29, seconds=59)) is True
    assert IdentityPolicy.is_verified(state, DEMO_NOW + VERIFICATION_TTL) is False
    assert IdentityPolicy.clearance(state, DEMO_NOW + VERIFICATION_TTL) == Classification.P0


def test_touch_extends_the_verification_window() -> None:
    state = IdentityState(
        status=IdentityStatus.VERIFIED,
        patient_id="P0001",
        verified_at=DEMO_NOW,
        last_activity_at=DEMO_NOW,
    )
    touched = IdentityPolicy.touch(state, DEMO_NOW + timedelta(minutes=29))
    assert touched.last_activity_at == DEMO_NOW + timedelta(minutes=29)
    assert IdentityPolicy.is_verified(touched, DEMO_NOW + timedelta(minutes=50)) is True
    assert state.last_activity_at == DEMO_NOW


@pytest.mark.parametrize(
    ("attempts", "locked", "remaining"),
    [
        (1, False, 2),
        (2, False, 1),
        (3, True, 0),
        (7, True, 0),
    ],
)
def test_three_failures_within_the_window_lock_the_caller(
    attempts: int, locked: bool, remaining: int
) -> None:
    decision = IdentityPolicy.register_failure(attempts, DEMO_NOW)
    assert decision.locked is locked
    assert decision.attempts_remaining == remaining
    assert decision.locked_until == (DEMO_NOW + LOCK_DURATION if locked else None)


def test_lock_is_checked_against_its_expiry() -> None:
    locked = IdentityState(
        status=IdentityStatus.LOCKED,
        locked_until=DEMO_NOW + LOCK_DURATION,
    )
    assert IdentityPolicy.is_locked(locked, DEMO_NOW) is True
    assert IdentityPolicy.is_locked(locked, DEMO_NOW + LOCK_DURATION) is False
    assert IdentityPolicy.is_locked(IdentityState(), DEMO_NOW) is False


def test_clearance_is_p2_only_when_verified() -> None:
    verified = IdentityState(
        status=IdentityStatus.VERIFIED,
        patient_id="P0001",
        verified_at=DEMO_NOW,
        last_activity_at=DEMO_NOW,
    )
    assert IdentityPolicy.clearance(verified, DEMO_NOW) == Classification.P2


def test_a_patient_can_access_only_their_own_data() -> None:
    verified = IdentityState(
        status=IdentityStatus.VERIFIED,
        patient_id="P0001",
        verified_at=DEMO_NOW,
        last_activity_at=DEMO_NOW,
    )
    assert IdentityPolicy.can_access(verified, "P0001") is True
    assert IdentityPolicy.can_access(verified, "P0002") is False


def test_a_guardian_accesses_only_the_minor_and_not_their_own_data() -> None:
    guardian = IdentityState(
        status=IdentityStatus.VERIFIED,
        patient_id="P0009",
        acting_for="P0001",
        is_guardian=True,
        verified_at=DEMO_NOW,
        last_activity_at=DEMO_NOW,
    )
    assert IdentityPolicy.can_access(guardian, "P0001") is True
    assert IdentityPolicy.can_access(guardian, "P0009") is False
    assert IdentityPolicy.can_access(guardian, "P0002") is False


def test_anonymous_cannot_access_any_patient() -> None:
    assert IdentityPolicy.can_access(IdentityState(), "P0001") is False


def test_unverified_state_with_a_patient_id_cannot_access_data() -> None:
    state = IdentityState(
        status=IdentityStatus.COLLECTING_DOB,
        patient_id="P0001",
    )
    assert IdentityPolicy.can_access(state, "P0001") is False


def test_mark_registered_marks_the_caller_as_just_registered() -> None:
    state = IdentityState(status=IdentityStatus.COLLECTING_DOB)
    registered = IdentityPolicy.mark_registered(state, patient_id="P0001", now=DEMO_NOW)
    assert registered.status == IdentityStatus.VERIFIED
    assert registered.just_registered is True
    assert registered.patient_id == "P0001"


def test_lock_enters_the_locked_state_with_an_expiry() -> None:
    locked = IdentityPolicy.lock(IdentityState(), DEMO_NOW)
    assert locked.status == IdentityStatus.LOCKED
    assert locked.locked_until == DEMO_NOW + LOCK_DURATION


def test_mark_verified_sets_state_and_clears_lock() -> None:
    state = IdentityState(status=IdentityStatus.COLLECTING_DOB, input_retries=2)
    verified = IdentityPolicy.mark_verified(state, patient_id="P0001", now=DEMO_NOW)
    assert verified.status == IdentityStatus.VERIFIED
    assert verified.patient_id == "P0001"
    assert verified.verified_at == DEMO_NOW
    assert verified.last_activity_at == DEMO_NOW
    assert verified.input_retries == 0
    assert verified.locked_until is None
    assert IdentityPolicy.is_verified(verified, DEMO_NOW) is True
