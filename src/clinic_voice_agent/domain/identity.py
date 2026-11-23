"""Identity state, lockout and clearance policy (S6, D18, CLINIC.md section 5).

The state is a frozen dataclass so the graph can serialise it into the
checkpointed state table; every transition returns a new value.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from clinic_voice_agent.domain.cedula import normalize_cedula
from clinic_voice_agent.domain.models import Classification

VERIFICATION_TTL = timedelta(minutes=30)
LOCK_DURATION = timedelta(minutes=15)
FAILURE_WINDOW = timedelta(minutes=15)
MAX_FAILED_ATTEMPTS = 3


class IdentityStatus(StrEnum):
    """States of the deterministic identity flow (D18)."""

    ANONYMOUS = "anonymous"
    COLLECTING_CEDULA = "collecting_cedula"
    CONFIRMING_CEDULA = "confirming_cedula"
    COLLECTING_DOB = "collecting_dob"
    CONFIRMING_DOB = "confirming_dob"
    VERIFIED = "verified"
    LOCKED = "locked"


@dataclass(frozen=True, slots=True)
class IdentityState:
    """Checkpointed identity state for one call."""

    status: IdentityStatus = IdentityStatus.ANONYMOUS
    cedula_candidate: str | None = None
    dob_candidate: str | None = None
    patient_id: str | None = None
    acting_for: str | None = None
    verified_at: datetime | None = None
    last_activity_at: datetime | None = None
    input_retries: int = 0
    locked_until: datetime | None = None
    failed_attempts: int = 0
    is_guardian: bool = False
    just_registered: bool = False


@dataclass(frozen=True, slots=True)
class LockDecision:
    """Outcome of one failed verification attempt."""

    locked: bool
    locked_until: datetime | None
    attempts_remaining: int


def hash_cedula(cedula: str, salt: str) -> str:
    """Return the salted SHA-256 used to persist identity attempts.

    Only this hash is stored, so a new call cannot reset the lockout and the
    database never needs the raw cédula for rate limiting.
    """
    normalized = normalize_cedula(cedula)
    return hashlib.sha256(f"{salt}{normalized}".encode()).hexdigest()


class IdentityPolicy:
    """Pure identity rules shared by the gate, the graph and the API."""

    @staticmethod
    def is_verified(state: IdentityState, now: datetime) -> bool:
        """Return whether the caller is verified and the session has not expired."""
        if state.status is not IdentityStatus.VERIFIED:
            return False
        reference = state.last_activity_at or state.verified_at
        if reference is None:
            return False
        return now - reference < VERIFICATION_TTL

    @staticmethod
    def touch(state: IdentityState, now: datetime) -> IdentityState:
        """Record activity, extending the verification window."""
        return replace(state, last_activity_at=now)

    @staticmethod
    def is_locked(state: IdentityState, now: datetime) -> bool:
        """Return whether a lockout is still in force at ``now``."""
        if state.status is not IdentityStatus.LOCKED:
            return False
        if state.locked_until is None:
            return True
        return now < state.locked_until

    @staticmethod
    def register_failure(attempts_in_window: int, now: datetime) -> LockDecision:
        """Apply the three-failures-in-fifteen-minutes rule.

        ``attempts_in_window`` includes the failure being registered.
        """
        attempts = max(1, attempts_in_window)
        if attempts >= MAX_FAILED_ATTEMPTS:
            return LockDecision(
                locked=True,
                locked_until=now + LOCK_DURATION,
                attempts_remaining=0,
            )
        return LockDecision(
            locked=False,
            locked_until=None,
            attempts_remaining=MAX_FAILED_ATTEMPTS - attempts,
        )

    @staticmethod
    def clearance(state: IdentityState, now: datetime) -> Classification:
        """Return the maximum data classification the caller may see."""
        if IdentityPolicy.is_verified(state, now):
            return Classification.P2
        return Classification.P0

    @staticmethod
    def can_access(state: IdentityState, patient_id: str) -> bool:
        """Return whether the verified subject may access ``patient_id``.

        A guardian acting for a minor can only access the minor's data; their
        own patient record is deliberately excluded while ``acting_for`` is set.
        """
        if state.status is not IdentityStatus.VERIFIED:
            return False
        subject = state.acting_for if state.acting_for is not None else state.patient_id
        return subject is not None and patient_id == subject

    @staticmethod
    def mark_verified(
        state: IdentityState,
        *,
        patient_id: str,
        now: datetime,
        acting_for: str | None = None,
        is_guardian: bool = False,
    ) -> IdentityState:
        """Transition to verified after a full cédula + birth-date match."""
        return replace(
            state,
            status=IdentityStatus.VERIFIED,
            patient_id=patient_id,
            acting_for=acting_for,
            is_guardian=is_guardian,
            verified_at=now,
            last_activity_at=now,
            input_retries=0,
            locked_until=None,
            just_registered=False,
        )

    @staticmethod
    def mark_registered(state: IdentityState, *, patient_id: str, now: datetime) -> IdentityState:
        """Transition to verified because the caller was just registered."""
        return replace(
            IdentityPolicy.mark_verified(state, patient_id=patient_id, now=now),
            just_registered=True,
        )

    @staticmethod
    def lock(state: IdentityState, now: datetime) -> IdentityState:
        """Enter the locked state after repeated failures."""
        return replace(
            state,
            status=IdentityStatus.LOCKED,
            locked_until=now + LOCK_DURATION,
        )
