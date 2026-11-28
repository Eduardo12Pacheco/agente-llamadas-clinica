"""Concrete SQLite repositories behind the application ports (T5)."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Engine, delete, func, or_, select, update

from clinic_voice_agent.adapters.persistence.db import session_scope
from clinic_voice_agent.adapters.persistence.models import (
    Appointment,
    AppointmentChange,
    Approval,
    AppSetting,
    Call,
    CallTurn,
    ClinicalRecord,
    EvalRun,
    IdentityAttempt,
    Patient,
    Session,
    Ticket,
    Trace,
    User,
)
from clinic_voice_agent.domain.clock import TZ
from clinic_voice_agent.domain.models import (
    AppointmentChangeRecord,
    AppointmentRecord,
    ApprovalRecord,
    CallRecord,
    CallTurnRecord,
    EvalRunRecord,
    PatientRecord,
    SessionRecord,
    TicketRecord,
    TraceRecord,
    UserRecord,
)


def _next_sequential_id(engine: Engine, model: Any, prefix: str) -> str:
    """Return the next zero-padded identifier (``T0001``, ``AP0001``)."""
    with session_scope(engine) as session:
        current = session.scalar(select(model.id).order_by(model.id.desc()).limit(1))
    if current is None:
        return f"{prefix}0001"
    suffix = str(current)[len(prefix) :]
    number = int(suffix) if suffix.isdigit() else 0
    return f"{prefix}{number + 1:04d}"


_LOCAL_PHONE_LENGTH = 10


def _phone_key(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if len(digits) == _LOCAL_PHONE_LENGTH and digits.startswith("0"):
        digits = f"593{digits[1:]}"
    return digits


def _patient_record(row: Patient) -> PatientRecord:
    return PatientRecord(
        id=row.id,
        full_name=row.full_name,
        cedula=row.cedula,
        birth_date=row.birth_date,
        sex=row.sex,
        phone=row.phone,
        email=row.email,
        preferred_branch=row.preferred_branch,
        insurer=row.insurer,
        guardian_id=row.guardian_id,
        consent_lopdp_at=row.consent_lopdp_at,
        erased_at=row.erased_at,
    )


def _appointment_record(row: Appointment) -> AppointmentRecord:
    return AppointmentRecord(
        id=row.id,
        patient_id=row.patient_id,
        service_code=row.service_code,
        practitioner_id=row.practitioner_id,
        branch=row.branch,
        start_at=row.start_at,
        end_at=row.end_at,
        status=row.status,
        created_by_call_id=row.created_by_call_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
        cancelled_reason=row.cancelled_reason,
    )


def _change_record(row: AppointmentChange) -> AppointmentChangeRecord:
    return AppointmentChangeRecord(
        id=row.id,
        appointment_id=row.appointment_id,
        kind=row.kind,
        at=row.at,
        call_id=row.call_id,
    )


def _call_record(row: Call) -> CallRecord:
    return CallRecord(
        id=row.id,
        channel=row.channel,
        status=row.status,
        owner=row.owner,
        started_at=row.started_at,
        thread_id=row.thread_id,
        ended_at=row.ended_at,
        end_reason=row.end_reason,
        caller_label=row.caller_label,
        patient_id=row.patient_id,
        verified=row.verified,
        risk_score=row.risk_score,
        recording_path=row.recording_path,
        recording_consent=row.recording_consent,
        summary=row.summary,
        duration_ms=row.duration_ms,
    )


def _turn_record(row: CallTurn) -> CallTurnRecord:
    return CallTurnRecord(
        call_id=row.call_id,
        idx=row.idx,
        role=row.role,
        source=row.source,
        text=row.text,
        text_redacted=row.text_redacted,
        started_ms=row.started_ms,
        ended_ms=row.ended_ms,
        stt_ms=row.stt_ms,
        endpoint_ms=row.endpoint_ms,
        llm_first_token_ms=row.llm_first_token_ms,
        llm_total_ms=row.llm_total_ms,
        tts_first_chunk_ms=row.tts_first_chunk_ms,
        first_audio_ms=row.first_audio_ms,
        interrupted=row.interrupted,
        confidence=row.confidence,
        decisions=tuple(row.decisions or ()),
        id=row.id,
    )


def _ticket_record(row: Ticket) -> TicketRecord:
    return TicketRecord(
        id=row.id,
        call_id=row.call_id,
        reason=row.reason,
        priority=row.priority,
        status=row.status,
        created_at=row.created_at,
        summary=row.summary,
        assigned_to=row.assigned_to,
    )


def _approval_record(row: Approval) -> ApprovalRecord:
    return ApprovalRecord(
        id=row.id,
        call_id=row.call_id,
        tool=row.tool,
        args_redacted=dict(row.args_redacted),
        human_text=row.human_text,
        risk=row.risk,
        rule_id=row.rule_id,
        status=row.status,
        requested_at=row.requested_at,
        expires_at=row.expires_at,
        decided_by=row.decided_by,
        decided_at=row.decided_at,
        decision_reason=row.decision_reason,
    )


def _user_record(row: User) -> UserRecord:
    return UserRecord(
        id=row.id,
        username=row.username,
        password_hash=row.password_hash,
        role=row.role,
        disabled=row.disabled,
        created_at=row.created_at,
    )


def _session_record(row: Session) -> SessionRecord:
    return SessionRecord(
        id=row.id,
        token_sha256=row.token_sha256,
        user_id=row.user_id,
        csrf_token=row.csrf_token,
        expires_at=row.expires_at,
        created_at=row.created_at,
    )


def _trace_record(row: Trace) -> TraceRecord:
    return TraceRecord(
        id=row.id,
        call_id=row.call_id,
        turn_idx=row.turn_idx,
        started_at=row.started_at,
        duration_ms=row.duration_ms,
        spans=tuple(row.spans or ()),
        tokens_in=row.tokens_in,
        tokens_out=row.tokens_out,
        model=row.model,
    )


def _eval_record(row: EvalRun) -> EvalRunRecord:
    return EvalRunRecord(
        id=row.id,
        kind=row.kind,
        started_at=row.started_at,
        model=row.model,
        summary=dict(row.summary),
        report_path=row.report_path,
    )


class PatientRepository:
    """SQLite implementation of :class:`application.ports.PatientRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, patient: PatientRecord) -> PatientRecord:
        with session_scope(self._engine) as session:
            session.add(
                Patient(
                    id=patient.id,
                    full_name=patient.full_name,
                    cedula=patient.cedula,
                    birth_date=patient.birth_date,
                    sex=patient.sex,
                    phone=patient.phone,
                    email=patient.email,
                    preferred_branch=patient.preferred_branch,
                    insurer=patient.insurer,
                    guardian_id=patient.guardian_id,
                    consent_lopdp_at=patient.consent_lopdp_at,
                    erased_at=patient.erased_at,
                )
            )
        return patient

    def get(self, patient_id: str) -> PatientRecord | None:
        with session_scope(self._engine) as session:
            row = session.get(Patient, patient_id)
            return None if row is None else _patient_record(row)

    def find_by_cedula(self, cedula: str) -> PatientRecord | None:
        with session_scope(self._engine) as session:
            row = session.scalar(select(Patient).where(Patient.cedula == cedula))
            return None if row is None else _patient_record(row)

    def find_by_phone(self, phone: str) -> PatientRecord | None:
        """Find a patient by phone, ignoring spaces, dashes and a leading 0."""
        digits = _phone_key(phone)
        if not digits:
            return None
        with session_scope(self._engine) as session:
            for row in session.scalars(select(Patient).order_by(Patient.id)):
                if _phone_key(row.phone) == digits:
                    return _patient_record(row)
        return None

    def search(self, query: str, *, limit: int = 20) -> list[PatientRecord]:
        pattern = f"%{query.strip()}%"
        statement = (
            select(Patient)
            .where(or_(Patient.id.ilike(pattern), Patient.full_name.ilike(pattern)))
            .order_by(Patient.id)
            .limit(limit)
        )
        with session_scope(self._engine) as session:
            return [_patient_record(row) for row in session.scalars(statement)]

    def list_for_guardian(self, guardian_id: str) -> list[PatientRecord]:
        statement = select(Patient).where(Patient.guardian_id == guardian_id).order_by(Patient.id)
        with session_scope(self._engine) as session:
            return [_patient_record(row) for row in session.scalars(statement)]

    def anonymize(self, patient_id: str, *, now: datetime) -> bool:
        with session_scope(self._engine) as session:
            row = session.get(Patient, patient_id)
            if row is None:
                return False
            row.full_name = "Paciente eliminado"
            row.cedula = f"ERASED-{patient_id}"
            row.phone = ""
            row.email = ""
            row.insurer = None
            row.guardian_id = None
            row.erased_at = now
            return True

    def anonymize_clinical(self, patient_id: str) -> bool:
        with session_scope(self._engine) as session:
            row = session.get(ClinicalRecord, patient_id)
            if row is None:
                return False
            row.allergies = ""
            row.treatment_plan = ""
            row.notes = ""
            row.last_diagnosis = ""
            return True


class AppointmentRepository:
    """SQLite implementation of :class:`application.ports.AppointmentRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, appointment: AppointmentRecord) -> AppointmentRecord:
        now = datetime.now(TZ)
        with session_scope(self._engine) as session:
            session.add(
                Appointment(
                    id=appointment.id,
                    patient_id=appointment.patient_id,
                    service_code=appointment.service_code,
                    practitioner_id=appointment.practitioner_id,
                    branch=appointment.branch,
                    start_at=appointment.start_at,
                    end_at=appointment.end_at,
                    status=appointment.status,
                    created_by_call_id=appointment.created_by_call_id,
                    created_at=appointment.created_at or now,
                    updated_at=appointment.updated_at or now,
                    cancelled_reason=appointment.cancelled_reason,
                )
            )
        return appointment

    def get(self, appointment_id: str) -> AppointmentRecord | None:
        with session_scope(self._engine) as session:
            row = session.get(Appointment, appointment_id)
            return None if row is None else _appointment_record(row)

    def list_for_patient(
        self,
        patient_id: str,
        *,
        from_dt: datetime | None = None,
        statuses: tuple[str, ...] | None = None,
    ) -> list[AppointmentRecord]:
        statement = select(Appointment).where(Appointment.patient_id == patient_id)
        if from_dt is not None:
            statement = statement.where(Appointment.start_at >= from_dt)
        if statuses:
            statement = statement.where(Appointment.status.in_(statuses))
        statement = statement.order_by(Appointment.start_at)
        with session_scope(self._engine) as session:
            return [_appointment_record(row) for row in session.scalars(statement)]

    def list_range(
        self,
        start: datetime,
        end: datetime,
        *,
        branch: str | None = None,
        practitioner_id: str | None = None,
    ) -> list[AppointmentRecord]:
        statement = select(Appointment).where(
            Appointment.start_at >= start, Appointment.start_at < end
        )
        if branch is not None:
            statement = statement.where(Appointment.branch == branch)
        if practitioner_id is not None:
            statement = statement.where(Appointment.practitioner_id == practitioner_id)
        statement = statement.order_by(Appointment.start_at)
        with session_scope(self._engine) as session:
            return [_appointment_record(row) for row in session.scalars(statement)]

    def booked_intervals(
        self, practitioner_id: str, start: datetime, end: datetime
    ) -> list[tuple[datetime, datetime]]:
        statement = (
            select(Appointment.start_at, Appointment.end_at)
            .where(
                Appointment.practitioner_id == practitioner_id,
                Appointment.status != "cancelled",
                Appointment.start_at < end,
                Appointment.end_at > start,
            )
            .order_by(Appointment.start_at)
        )
        with session_scope(self._engine) as session:
            return [(row[0], row[1]) for row in session.execute(statement)]

    def update_status(
        self,
        appointment_id: str,
        status: str,
        *,
        cancelled_reason: str | None = None,
        updated_at: datetime,
    ) -> bool:
        with session_scope(self._engine) as session:
            row = session.get(Appointment, appointment_id)
            if row is None:
                return False
            row.status = status
            row.updated_at = updated_at
            if cancelled_reason is not None:
                row.cancelled_reason = cancelled_reason
            return True

    def update_schedule(
        self,
        appointment_id: str,
        *,
        start_at: datetime,
        end_at: datetime,
        practitioner_id: str,
        updated_at: datetime,
    ) -> bool:
        with session_scope(self._engine) as session:
            row = session.get(Appointment, appointment_id)
            if row is None:
                return False
            row.start_at = start_at
            row.end_at = end_at
            row.practitioner_id = practitioner_id
            row.updated_at = updated_at
            return True

    def add_change(self, change: AppointmentChangeRecord) -> AppointmentChangeRecord:
        with session_scope(self._engine) as session:
            row = AppointmentChange(
                appointment_id=change.appointment_id,
                kind=change.kind,
                at=change.at,
                call_id=change.call_id,
            )
            session.add(row)
            session.flush()
            return _change_record(row)

    def count_changes_last_24h(
        self, appointment_id: str, now: datetime, *, kind: str | None = None
    ) -> int:
        since = now - timedelta(hours=24)
        statement = (
            select(func.count())
            .select_from(AppointmentChange)
            .where(
                AppointmentChange.appointment_id == appointment_id,
                AppointmentChange.at >= since,
            )
        )
        if kind is not None:
            statement = statement.where(AppointmentChange.kind == kind)
        with session_scope(self._engine) as session:
            return int(session.scalar(statement) or 0)


_CALL_UPDATABLE = {
    "status",
    "owner",
    "ended_at",
    "end_reason",
    "caller_label",
    "patient_id",
    "verified",
    "risk_score",
    "recording_path",
    "recording_consent",
    "summary",
    "duration_ms",
    "thread_id",
}


class CallRepository:
    """SQLite implementation of :class:`application.ports.CallRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def create(self, call: CallRecord) -> CallRecord:
        with session_scope(self._engine) as session:
            session.add(
                Call(
                    id=call.id,
                    channel=call.channel,
                    status=call.status,
                    owner=call.owner,
                    started_at=call.started_at,
                    ended_at=call.ended_at,
                    end_reason=call.end_reason,
                    caller_label=call.caller_label,
                    patient_id=call.patient_id,
                    verified=call.verified,
                    risk_score=call.risk_score,
                    recording_path=call.recording_path,
                    recording_consent=call.recording_consent,
                    summary=call.summary,
                    duration_ms=call.duration_ms,
                    thread_id=call.thread_id,
                )
            )
        return call

    def get(self, call_id: str) -> CallRecord | None:
        with session_scope(self._engine) as session:
            row = session.get(Call, call_id)
            return None if row is None else _call_record(row)

    def update(self, call_id: str, **changes: Any) -> bool:
        unknown = set(changes) - _CALL_UPDATABLE
        if unknown:
            raise ValueError(f"unknown call columns: {sorted(unknown)}")
        if not changes:
            return self.get(call_id) is not None
        with session_scope(self._engine) as session:
            row = session.get(Call, call_id)
            if row is None:
                return False
            for key, value in changes.items():
                setattr(row, key, value)
            return True

    def append_turn(self, turn: CallTurnRecord) -> CallTurnRecord:
        with session_scope(self._engine) as session:
            row = CallTurn(
                call_id=turn.call_id,
                idx=turn.idx,
                role=turn.role,
                source=turn.source,
                text=turn.text,
                text_redacted=turn.text_redacted,
                started_ms=turn.started_ms,
                ended_ms=turn.ended_ms,
                stt_ms=turn.stt_ms,
                endpoint_ms=turn.endpoint_ms,
                llm_first_token_ms=turn.llm_first_token_ms,
                llm_total_ms=turn.llm_total_ms,
                tts_first_chunk_ms=turn.tts_first_chunk_ms,
                first_audio_ms=turn.first_audio_ms,
                interrupted=turn.interrupted,
                confidence=turn.confidence,
                decisions=[dict(item) for item in turn.decisions] or None,
            )
            session.add(row)
            session.flush()
            return _turn_record(row)

    def update_turn_latency(self, call_id: str, *, idx: int, values: Mapping[str, int]) -> bool:
        allowed = {
            "endpoint_ms",
            "stt_ms",
            "llm_first_token_ms",
            "llm_total_ms",
            "tts_first_chunk_ms",
            "first_audio_ms",
        }
        unknown = set(values) - allowed
        if unknown:
            raise ValueError(f"unknown latency fields: {sorted(unknown)}")
        statement = select(CallTurn).where(CallTurn.call_id == call_id, CallTurn.idx == idx)
        with session_scope(self._engine) as session:
            row = session.scalars(statement).first()
            if row is None:
                return False
            for key, value in values.items():
                setattr(row, key, int(value))
            return True

    def list_turns(self, call_id: str) -> list[CallTurnRecord]:
        statement = select(CallTurn).where(CallTurn.call_id == call_id).order_by(CallTurn.idx)
        with session_scope(self._engine) as session:
            return [_turn_record(row) for row in session.scalars(statement)]

    def list(
        self,
        *,
        status: str | None = None,
        owner: str | None = None,
        limit: int = 50,
        before: datetime | None = None,
    ) -> list[CallRecord]:
        statement = select(Call)
        if status is not None:
            statement = statement.where(Call.status == status)
        if owner is not None:
            statement = statement.where(Call.owner == owner)
        if before is not None:
            statement = statement.where(Call.started_at < before)
        statement = statement.order_by(Call.started_at.desc()).limit(limit)
        with session_scope(self._engine) as session:
            return [_call_record(row) for row in session.scalars(statement)]

    def list_with_recordings(self) -> Sequence[CallRecord]:
        statement = select(Call).where(Call.recording_path.is_not(None))
        with session_scope(self._engine) as session:
            return [_call_record(row) for row in session.scalars(statement)]

    def stats(self) -> dict[str, int]:
        statement = select(Call.status, func.count()).group_by(Call.status)
        with session_scope(self._engine) as session:
            return {str(status): int(count) for status, count in session.execute(statement)}


class TicketRepository:
    """SQLite implementation of :class:`application.ports.TicketRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, ticket: TicketRecord) -> TicketRecord:
        with session_scope(self._engine) as session:
            session.add(
                Ticket(
                    id=ticket.id,
                    call_id=ticket.call_id,
                    reason=ticket.reason,
                    priority=ticket.priority,
                    summary=ticket.summary,
                    status=ticket.status,
                    assigned_to=ticket.assigned_to,
                    created_at=ticket.created_at,
                )
            )
        return ticket

    def get(self, ticket_id: str) -> TicketRecord | None:
        with session_scope(self._engine) as session:
            row = session.get(Ticket, ticket_id)
            return None if row is None else _ticket_record(row)

    def list_for_call(self, call_id: str) -> list[TicketRecord]:
        statement = select(Ticket).where(Ticket.call_id == call_id).order_by(Ticket.created_at)
        with session_scope(self._engine) as session:
            return [_ticket_record(row) for row in session.scalars(statement)]

    def update_status(self, ticket_id: str, status: str, *, assigned_to: str | None = None) -> bool:
        with session_scope(self._engine) as session:
            row = session.get(Ticket, ticket_id)
            if row is None:
                return False
            row.status = status
            if assigned_to is not None:
                row.assigned_to = assigned_to
            return True

    def next_id(self) -> str:
        return _next_sequential_id(self._engine, Ticket, "T")


class ApprovalRepository:
    """SQLite implementation of :class:`application.ports.ApprovalRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, approval: ApprovalRecord) -> ApprovalRecord:
        with session_scope(self._engine) as session:
            session.add(
                Approval(
                    id=approval.id,
                    call_id=approval.call_id,
                    tool=approval.tool,
                    args_redacted=dict(approval.args_redacted),
                    human_text=approval.human_text,
                    risk=approval.risk,
                    rule_id=approval.rule_id,
                    status=approval.status,
                    requested_at=approval.requested_at,
                    expires_at=approval.expires_at,
                    decided_by=approval.decided_by,
                    decided_at=approval.decided_at,
                    decision_reason=approval.decision_reason,
                )
            )
        return approval

    def get(self, approval_id: str) -> ApprovalRecord | None:
        with session_scope(self._engine) as session:
            row = session.get(Approval, approval_id)
            return None if row is None else _approval_record(row)

    def list_pending(self, *, now: datetime | None = None) -> list[ApprovalRecord]:
        statement = select(Approval).where(Approval.status == "pending")
        if now is not None:
            statement = statement.where(Approval.expires_at > now)
        statement = statement.order_by(Approval.expires_at)
        with session_scope(self._engine) as session:
            return [_approval_record(row) for row in session.scalars(statement)]

    def list_all(self, *, status: str | None = None, limit: int = 100) -> list[ApprovalRecord]:
        statement = select(Approval)
        if status is not None:
            statement = statement.where(Approval.status == status)
        statement = statement.order_by(Approval.expires_at.desc()).limit(limit)
        with session_scope(self._engine) as session:
            return [_approval_record(row) for row in session.scalars(statement)]

    def decide(
        self,
        approval_id: str,
        *,
        decision: str,
        actor: str,
        reason: str | None,
        at: datetime,
    ) -> ApprovalRecord | None:
        statuses = {
            "approve": "approved",
            "approved": "approved",
            "reject": "rejected",
            "rejected": "rejected",
        }
        if decision not in statuses:
            raise ValueError(f"invalid approval decision: {decision!r}")
        with session_scope(self._engine) as session:
            row = session.get(Approval, approval_id)
            if row is None:
                return None
            row.status = statuses[decision]
            row.decided_by = actor
            row.decided_at = at
            row.decision_reason = reason
            session.flush()
            return _approval_record(row)

    def expire_due(self, now: datetime) -> int:
        statement = (
            update(Approval)
            .where(Approval.status == "pending", Approval.expires_at <= now)
            .values(status="expired")
        )
        with session_scope(self._engine) as session:
            result = session.execute(statement)
            return int(getattr(result, "rowcount", 0) or 0)

    def mark_expired(self, approval_id: str, *, at: datetime) -> bool:
        statement = (
            update(Approval)
            .where(Approval.id == approval_id, Approval.status == "pending")
            .values(status="expired", decided_at=at, decision_reason="timeout")
        )
        with session_scope(self._engine) as session:
            result = session.execute(statement)
            return bool(getattr(result, "rowcount", 0))

    def mark_unfulfilled(self, approval_id: str, *, at: datetime) -> bool:
        statement = (
            update(Approval)
            .where(Approval.id == approval_id)
            .values(status="unfulfilled_call_ended", decided_at=at)
        )
        with session_scope(self._engine) as session:
            result = session.execute(statement)
            return bool(getattr(result, "rowcount", 0))

    def next_id(self) -> str:
        return _next_sequential_id(self._engine, Approval, "AP")


class TraceRepository:
    """SQLite implementation of :class:`application.ports.TraceRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, trace: TraceRecord) -> TraceRecord:
        with session_scope(self._engine) as session:
            row = Trace(
                call_id=trace.call_id,
                turn_idx=trace.turn_idx,
                started_at=trace.started_at,
                duration_ms=trace.duration_ms,
                spans=[dict(span) for span in trace.spans],
                tokens_in=trace.tokens_in,
                tokens_out=trace.tokens_out,
                model=trace.model,
            )
            session.add(row)
            session.flush()
            return _trace_record(row)

    def get(self, trace_id: int) -> TraceRecord | None:
        with session_scope(self._engine) as session:
            row = session.get(Trace, trace_id)
            return None if row is None else _trace_record(row)

    def list_for_call(self, call_id: str) -> list[TraceRecord]:
        statement = select(Trace).where(Trace.call_id == call_id).order_by(Trace.started_at)
        with session_scope(self._engine) as session:
            return [_trace_record(row) for row in session.scalars(statement)]

    def list_all(self, *, limit: int = 100) -> list[TraceRecord]:
        statement = select(Trace).order_by(Trace.started_at.desc()).limit(limit)
        with session_scope(self._engine) as session:
            return [_trace_record(row) for row in session.scalars(statement)]


class UserRepository:
    """SQLite implementation of :class:`application.ports.UserRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, user: UserRecord) -> UserRecord:
        with session_scope(self._engine) as session:
            row = User(
                username=user.username,
                password_hash=user.password_hash,
                role=user.role,
                disabled=user.disabled,
                created_at=user.created_at,
            )
            session.add(row)
            session.flush()
            return _user_record(row)

    def get(self, user_id: int) -> UserRecord | None:
        with session_scope(self._engine) as session:
            row = session.get(User, user_id)
            return None if row is None else _user_record(row)

    def find_by_username(self, username: str) -> UserRecord | None:
        with session_scope(self._engine) as session:
            row = session.scalar(select(User).where(User.username == username))
            return None if row is None else _user_record(row)


class SessionRepository:
    """SQLite implementation of :class:`application.ports.SessionRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, session_record: SessionRecord) -> SessionRecord:
        with session_scope(self._engine) as session:
            row = Session(
                token_sha256=session_record.token_sha256,
                user_id=session_record.user_id,
                csrf_token=session_record.csrf_token,
                expires_at=session_record.expires_at,
                created_at=session_record.created_at,
            )
            session.add(row)
            session.flush()
            return _session_record(row)

    def find_by_token_hash(self, token_sha256: str) -> SessionRecord | None:
        with session_scope(self._engine) as session:
            row = session.scalar(select(Session).where(Session.token_sha256 == token_sha256))
            return None if row is None else _session_record(row)

    def delete(self, token_sha256: str) -> bool:
        with session_scope(self._engine) as session:
            result = session.execute(delete(Session).where(Session.token_sha256 == token_sha256))
            return bool(getattr(result, "rowcount", 0))


class AttemptRepository:
    """SQLite implementation of :class:`application.ports.AttemptRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, *, cedula_hash: str, call_id: str | None, at: datetime, success: bool) -> None:
        with session_scope(self._engine) as session:
            session.add(
                IdentityAttempt(
                    cedula_hash=cedula_hash,
                    call_id=call_id,
                    at=at,
                    success=success,
                )
            )

    def count_failures(self, cedula_hash: str, *, since: datetime) -> int:
        statement = (
            select(func.count())
            .select_from(IdentityAttempt)
            .where(
                IdentityAttempt.cedula_hash == cedula_hash,
                IdentityAttempt.at >= since,
                IdentityAttempt.success.is_(False),
            )
        )
        with session_scope(self._engine) as session:
            return int(session.scalar(statement) or 0)


class EvalRunRepository:
    """SQLite implementation of :class:`application.ports.EvalRunRepository`."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, run: EvalRunRecord) -> EvalRunRecord:
        with session_scope(self._engine) as session:
            row = EvalRun(
                kind=run.kind,
                started_at=run.started_at,
                model=run.model,
                summary=dict(run.summary),
                report_path=run.report_path,
            )
            session.add(row)
            session.flush()
            return _eval_record(row)

    def latest(self) -> EvalRunRecord | None:
        with session_scope(self._engine) as session:
            row = session.scalar(
                select(EvalRun).order_by(EvalRun.started_at.desc(), EvalRun.id.desc())
            )
            return None if row is None else _eval_record(row)

    def list(self, *, limit: int = 20) -> list[EvalRunRecord]:
        statement = (
            select(EvalRun).order_by(EvalRun.started_at.desc(), EvalRun.id.desc()).limit(limit)
        )
        with session_scope(self._engine) as session:
            return [_eval_record(row) for row in session.scalars(statement)]


def get_setting(engine: Engine, key: str) -> Any:
    """Convenience helper used by bootstrap code that only needs one setting."""
    with session_scope(engine) as session:
        row = session.get(AppSetting, key)
        return None if row is None else row.value
