"""Persistence, audit and secret ports (typing protocols only).

The protocols deliberately use the small dataclasses from ``domain.models`` so
that the application layer never depends on SQLAlchemy, Alembic or argon2.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any, Protocol

from clinic_voice_agent.domain.models import (
    AppointmentChangeRecord,
    AppointmentRecord,
    ApprovalRecord,
    AuditRow,
    CallRecord,
    CallTurnRecord,
    ChainStatus,
    EvalRunRecord,
    PatientRecord,
    SessionRecord,
    SettingRecord,
    TicketRecord,
    TraceRecord,
    UserRecord,
)


class PatientRepository(Protocol):
    """Persistence operations for patients."""

    def add(self, patient: PatientRecord) -> PatientRecord: ...

    def get(self, patient_id: str) -> PatientRecord | None: ...

    def find_by_cedula(self, cedula: str) -> PatientRecord | None: ...

    def search(self, query: str, *, limit: int = 20) -> list[PatientRecord]: ...

    def anonymize(self, patient_id: str, *, now: datetime) -> bool: ...


class AppointmentRepository(Protocol):
    """Persistence operations for appointments and their change history."""

    def add(self, appointment: AppointmentRecord) -> AppointmentRecord: ...

    def get(self, appointment_id: str) -> AppointmentRecord | None: ...

    def list_for_patient(
        self,
        patient_id: str,
        *,
        from_dt: datetime | None = None,
        statuses: tuple[str, ...] | None = None,
    ) -> list[AppointmentRecord]: ...

    def list_range(
        self,
        start: datetime,
        end: datetime,
        *,
        branch: str | None = None,
        practitioner_id: str | None = None,
    ) -> list[AppointmentRecord]: ...

    def booked_intervals(
        self, practitioner_id: str, start: datetime, end: datetime
    ) -> list[tuple[datetime, datetime]]: ...

    def update_status(
        self,
        appointment_id: str,
        status: str,
        *,
        cancelled_reason: str | None = None,
        updated_at: datetime,
    ) -> bool: ...

    def add_change(self, change: AppointmentChangeRecord) -> AppointmentChangeRecord: ...

    def count_changes_last_24h(self, appointment_id: str, now: datetime) -> int: ...


class CallRepository(Protocol):
    """Persistence operations for calls and their turns."""

    def create(self, call: CallRecord) -> CallRecord: ...

    def get(self, call_id: str) -> CallRecord | None: ...

    def update(self, call_id: str, **changes: Any) -> bool: ...

    def append_turn(self, turn: CallTurnRecord) -> CallTurnRecord: ...

    def list_turns(self, call_id: str) -> list[CallTurnRecord]: ...

    def list(
        self,
        *,
        status: str | None = None,
        owner: str | None = None,
        limit: int = 50,
        before: datetime | None = None,
    ) -> list[CallRecord]: ...

    def stats(self) -> dict[str, int]: ...


class TicketRepository(Protocol):
    """Persistence operations for handoff tickets."""

    def add(self, ticket: TicketRecord) -> TicketRecord: ...

    def get(self, ticket_id: str) -> TicketRecord | None: ...

    def list_for_call(self, call_id: str) -> list[TicketRecord]: ...

    def update_status(
        self, ticket_id: str, status: str, *, assigned_to: str | None = None
    ) -> bool: ...


class ApprovalRepository(Protocol):
    """Persistence operations for human approvals."""

    def add(self, approval: ApprovalRecord) -> ApprovalRecord: ...

    def get(self, approval_id: str) -> ApprovalRecord | None: ...

    def list_pending(self, *, now: datetime | None = None) -> list[ApprovalRecord]: ...

    def decide(
        self,
        approval_id: str,
        *,
        decision: str,
        actor: str,
        reason: str | None,
        at: datetime,
    ) -> ApprovalRecord | None: ...

    def expire_due(self, now: datetime) -> int: ...


class TraceRepository(Protocol):
    """Persistence operations for graph traces."""

    def add(self, trace: TraceRecord) -> TraceRecord: ...

    def get(self, trace_id: int) -> TraceRecord | None: ...

    def list_for_call(self, call_id: str) -> list[TraceRecord]: ...


class UserRepository(Protocol):
    """Persistence operations for operator accounts."""

    def add(self, user: UserRecord) -> UserRecord: ...

    def get(self, user_id: int) -> UserRecord | None: ...

    def find_by_username(self, username: str) -> UserRecord | None: ...


class SessionRepository(Protocol):
    """Persistence operations for login sessions."""

    def add(self, session: SessionRecord) -> SessionRecord: ...

    def find_by_token_hash(self, token_sha256: str) -> SessionRecord | None: ...

    def delete(self, token_sha256: str) -> bool: ...


class AttemptRepository(Protocol):
    """Persistence operations for identity verification attempts."""

    def add(
        self, *, cedula_hash: str, call_id: str | None, at: datetime, success: bool
    ) -> None: ...

    def count_failures(self, cedula_hash: str, *, since: datetime) -> int: ...


class EvalRunRepository(Protocol):
    """Persistence operations for evaluation runs."""

    def add(self, run: EvalRunRecord) -> EvalRunRecord: ...

    def latest(self) -> EvalRunRecord | None: ...

    def list(self, *, limit: int = 20) -> list[EvalRunRecord]: ...


class AuditLogPort(Protocol):
    """Append-only, hash-chained audit log (S13)."""

    def append(
        self,
        *,
        event: str,
        actor: str,
        call_id: str | None,
        payload: Mapping[str, Any],
    ) -> AuditRow: ...

    def verify(self) -> ChainStatus: ...


class SecretStore(Protocol):
    """Write-only secret storage (D37)."""

    def get(self, name: str) -> str | None: ...

    def set(self, name: str, value: str) -> None: ...

    def configured(self, name: str) -> bool: ...


class SettingsStore(Protocol):
    """Persisted runtime setting overrides."""

    def get(self, key: str) -> Any: ...

    def set(self, key: str, value: Any, *, updated_by: str, updated_at: datetime) -> None: ...

    def all(self) -> dict[str, Any]: ...

    def record(self, key: str) -> SettingRecord | None: ...
