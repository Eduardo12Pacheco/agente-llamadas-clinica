"""SQLAlchemy 2.0 declarative models (D23).

Every column carries a data-classification tag in ``Column.info``; personal
data tags are asserted by ``tests/unit/persistence/test_classification_registry.py``.
Timestamps use a small ISO-8601 ``TypeDecorator`` so SQLite round-trips the
Guayaquil offset exactly (the hash-chained audit depends on that).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


class IsoDateTime(TypeDecorator[datetime]):
    """Store aware datetimes as ISO-8601 text (SQLite keeps the offset)."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> str | None:
        return None if value is None else value.isoformat()

    def process_result_value(self, value: str | None, dialect: Any) -> datetime | None:
        return None if value is None else datetime.fromisoformat(value)


def _tag(classification: str) -> dict[str, str]:
    return {"classification": classification}


class Base(DeclarativeBase):
    """Declarative base shared by the models and Alembic metadata."""


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, info=_tag("P1"))
    password_hash: Mapped[str] = mapped_column(Text, info=_tag("P4"))
    role: Mapped[str] = mapped_column(String(16), info=_tag("P0"))
    disabled: Mapped[bool] = mapped_column(Boolean, default=False, info=_tag("P0"))
    created_at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P0"))


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token_sha256: Mapped[str] = mapped_column(String(64), unique=True, info=_tag("P4"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), info=_tag("P4"))
    csrf_token: Mapped[str] = mapped_column(String(64), info=_tag("P4"))
    expires_at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P0"))
    created_at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P0"))


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[str] = mapped_column(String(8), primary_key=True, info=_tag("P1"))
    full_name: Mapped[str] = mapped_column(String(160), info=_tag("P1"))
    cedula: Mapped[str] = mapped_column(String(16), unique=True, info=_tag("P1"))
    birth_date: Mapped[date] = mapped_column(Date, info=_tag("P1"))
    sex: Mapped[str] = mapped_column(String(1), info=_tag("P1"))
    phone: Mapped[str] = mapped_column(String(32), info=_tag("P1"))
    email: Mapped[str] = mapped_column(String(160), info=_tag("P1"))
    preferred_branch: Mapped[str] = mapped_column(String(3), info=_tag("P0"))
    insurer: Mapped[str | None] = mapped_column(String(64), nullable=True, info=_tag("P2"))
    guardian_id: Mapped[str | None] = mapped_column(
        ForeignKey("patients.id"), nullable=True, info=_tag("P1")
    )
    consent_lopdp_at: Mapped[datetime | None] = mapped_column(
        IsoDateTime(), nullable=True, info=_tag("P1")
    )
    erased_at: Mapped[datetime | None] = mapped_column(
        IsoDateTime(), nullable=True, info=_tag("P1")
    )


class ClinicalRecord(Base):
    __tablename__ = "clinical_records"

    patient_id: Mapped[str] = mapped_column(
        ForeignKey("patients.id"), primary_key=True, info=_tag("P3")
    )
    allergies: Mapped[str] = mapped_column(Text, default="", info=_tag("P3"))
    treatment_plan: Mapped[str] = mapped_column(Text, default="", info=_tag("P3"))
    notes: Mapped[str] = mapped_column(Text, default="", info=_tag("P3"))
    last_diagnosis: Mapped[str] = mapped_column(Text, default="", info=_tag("P3"))


class PractitionerRow(Base):
    __tablename__ = "practitioners"

    id: Mapped[str] = mapped_column(String(8), primary_key=True, info=_tag("P0"))
    name: Mapped[str] = mapped_column(String(120), info=_tag("P0"))
    specialty: Mapped[str] = mapped_column(String(120), info=_tag("P0"))
    branches: Mapped[list[str]] = mapped_column(JSON, info=_tag("P0"))
    days: Mapped[dict[str, list[int]]] = mapped_column(JSON, info=_tag("P0"))


class ServiceRow(Base):
    __tablename__ = "services"

    code: Mapped[str] = mapped_column(String(8), primary_key=True, info=_tag("P0"))
    name: Mapped[str] = mapped_column(String(160), info=_tag("P0"))
    duration_min: Mapped[int] = mapped_column(Integer, info=_tag("P0"))
    price_cents: Mapped[int] = mapped_column(Integer, info=_tag("P0"))
    practitioner_ids: Mapped[list[str]] = mapped_column(JSON, info=_tag("P0"))
    notes: Mapped[str] = mapped_column(Text, default="", info=_tag("P0"))
    min_age: Mapped[int | None] = mapped_column(Integer, nullable=True, info=_tag("P0"))
    max_age: Mapped[int | None] = mapped_column(Integer, nullable=True, info=_tag("P0"))


class Call(Base):
    __tablename__ = "calls"
    __table_args__ = (Index("ix_calls_started_at", "started_at"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, info=_tag("P2"))
    channel: Mapped[str] = mapped_column(String(16), info=_tag("P0"))
    status: Mapped[str] = mapped_column(String(16), info=_tag("P0"))
    owner: Mapped[str] = mapped_column(String(16), info=_tag("P0"))
    started_at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P2"))
    ended_at: Mapped[datetime | None] = mapped_column(IsoDateTime(), nullable=True, info=_tag("P2"))
    end_reason: Mapped[str | None] = mapped_column(String(32), nullable=True, info=_tag("P0"))
    caller_label: Mapped[str | None] = mapped_column(String(64), nullable=True, info=_tag("P1"))
    patient_id: Mapped[str | None] = mapped_column(
        ForeignKey("patients.id"), nullable=True, info=_tag("P1")
    )
    verified: Mapped[bool] = mapped_column(Boolean, default=False, info=_tag("P2"))
    risk_score: Mapped[int] = mapped_column(Integer, default=0, info=_tag("P2"))
    recording_path: Mapped[str | None] = mapped_column(String(260), nullable=True, info=_tag("P3"))
    recording_consent: Mapped[bool | None] = mapped_column(Boolean, nullable=True, info=_tag("P3"))
    summary: Mapped[str | None] = mapped_column(Text, nullable=True, info=_tag("P2"))
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True, info=_tag("P2"))
    thread_id: Mapped[str] = mapped_column(String(64), info=_tag("P2"))


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = (Index("ix_appointments_patient_start", "patient_id", "start_at"),)

    id: Mapped[str] = mapped_column(String(8), primary_key=True, info=_tag("P2"))
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), info=_tag("P2"))
    service_code: Mapped[str] = mapped_column(ForeignKey("services.code"), info=_tag("P2"))
    practitioner_id: Mapped[str] = mapped_column(ForeignKey("practitioners.id"), info=_tag("P2"))
    branch: Mapped[str] = mapped_column(String(3), info=_tag("P2"))
    start_at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P2"))
    end_at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P2"))
    status: Mapped[str] = mapped_column(String(16), info=_tag("P2"))
    created_by_call_id: Mapped[str | None] = mapped_column(
        ForeignKey("calls.id"), nullable=True, info=_tag("P2")
    )
    created_at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P2"))
    updated_at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P2"))
    cancelled_reason: Mapped[str | None] = mapped_column(Text, nullable=True, info=_tag("P2"))


class AppointmentChange(Base):
    __tablename__ = "appointment_changes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    appointment_id: Mapped[str] = mapped_column(ForeignKey("appointments.id"), info=_tag("P2"))
    kind: Mapped[str] = mapped_column(String(16), info=_tag("P2"))
    at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P2"))
    call_id: Mapped[str | None] = mapped_column(String(36), nullable=True, info=_tag("P2"))


class CallTurn(Base):
    __tablename__ = "call_turns"
    __table_args__ = (Index("ix_call_turns_call_idx", "call_id", "idx", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, info=_tag("P2"))
    call_id: Mapped[str] = mapped_column(ForeignKey("calls.id"), info=_tag("P2"))
    idx: Mapped[int] = mapped_column(Integer, info=_tag("P0"))
    role: Mapped[str] = mapped_column(String(16), info=_tag("P0"))
    source: Mapped[str] = mapped_column(String(16), info=_tag("P0"))
    text: Mapped[str] = mapped_column(Text, info=_tag("P1"))
    text_redacted: Mapped[str] = mapped_column(Text, info=_tag("P1"))
    started_ms: Mapped[int | None] = mapped_column(Integer, nullable=True, info=_tag("P2"))
    ended_ms: Mapped[int | None] = mapped_column(Integer, nullable=True, info=_tag("P2"))
    stt_ms: Mapped[int | None] = mapped_column(Integer, nullable=True, info=_tag("P2"))
    endpoint_ms: Mapped[int | None] = mapped_column(Integer, nullable=True, info=_tag("P2"))
    llm_first_token_ms: Mapped[int | None] = mapped_column(Integer, nullable=True, info=_tag("P2"))
    llm_total_ms: Mapped[int | None] = mapped_column(Integer, nullable=True, info=_tag("P2"))
    tts_first_chunk_ms: Mapped[int | None] = mapped_column(Integer, nullable=True, info=_tag("P2"))
    first_audio_ms: Mapped[int | None] = mapped_column(Integer, nullable=True, info=_tag("P2"))
    interrupted: Mapped[bool] = mapped_column(Boolean, default=False, info=_tag("P0"))
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True, info=_tag("P0"))
    decisions: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSON, nullable=True, info=_tag("P2")
    )


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[str] = mapped_column(String(8), primary_key=True, info=_tag("P2"))
    call_id: Mapped[str] = mapped_column(ForeignKey("calls.id"), info=_tag("P2"))
    reason: Mapped[str] = mapped_column(String(32), info=_tag("P0"))
    priority: Mapped[str] = mapped_column(String(16), info=_tag("P0"))
    summary: Mapped[str | None] = mapped_column(Text, nullable=True, info=_tag("P2"))
    status: Mapped[str] = mapped_column(String(16), info=_tag("P0"))
    assigned_to: Mapped[str | None] = mapped_column(String(64), nullable=True, info=_tag("P4"))
    created_at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P2"))


class Approval(Base):
    __tablename__ = "approvals"

    id: Mapped[str] = mapped_column(String(8), primary_key=True, info=_tag("P2"))
    call_id: Mapped[str] = mapped_column(ForeignKey("calls.id"), info=_tag("P4"))
    tool: Mapped[str] = mapped_column(String(64), info=_tag("P0"))
    args_redacted: Mapped[dict[str, Any]] = mapped_column(JSON, info=_tag("P2"))
    human_text: Mapped[str] = mapped_column(Text, info=_tag("P2"))
    risk: Mapped[str] = mapped_column(String(16), info=_tag("P0"))
    rule_id: Mapped[str] = mapped_column(String(64), info=_tag("P0"))
    status: Mapped[str] = mapped_column(String(32), info=_tag("P0"))
    requested_at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P0"))
    expires_at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P0"))
    decided_by: Mapped[str | None] = mapped_column(String(64), nullable=True, info=_tag("P4"))
    decided_at: Mapped[datetime | None] = mapped_column(
        IsoDateTime(), nullable=True, info=_tag("P0")
    )
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True, info=_tag("P2"))


class IdentityAttempt(Base):
    __tablename__ = "identity_attempts"
    __table_args__ = (Index("ix_identity_attempts_hash_at", "cedula_hash", "at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cedula_hash: Mapped[str] = mapped_column(String(64), info=_tag("P4"))
    call_id: Mapped[str | None] = mapped_column(String(36), nullable=True, info=_tag("P4"))
    at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P0"))
    success: Mapped[bool] = mapped_column(Boolean, default=False, info=_tag("P0"))


class AuditEventRow(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_audit_events_call_id", "call_id"),)

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ts: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P0"))
    actor: Mapped[str] = mapped_column(String(64), info=_tag("P4"))
    event: Mapped[str] = mapped_column(String(64), info=_tag("P0"))
    call_id: Mapped[str | None] = mapped_column(String(36), nullable=True, info=_tag("P4"))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, info=_tag("P4"))
    prev_hash: Mapped[str] = mapped_column(String(64), info=_tag("P4"))
    hash: Mapped[str] = mapped_column(String(64), info=_tag("P4"))


class Trace(Base):
    __tablename__ = "traces"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    call_id: Mapped[str] = mapped_column(ForeignKey("calls.id"), info=_tag("P4"))
    turn_idx: Mapped[int | None] = mapped_column(Integer, nullable=True, info=_tag("P0"))
    started_at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P2"))
    duration_ms: Mapped[int] = mapped_column(Integer, info=_tag("P2"))
    spans: Mapped[list[dict[str, Any]]] = mapped_column(JSON, info=_tag("P4"))
    tokens_in: Mapped[int] = mapped_column(Integer, default=0, info=_tag("P4"))
    tokens_out: Mapped[int] = mapped_column(Integer, default=0, info=_tag("P4"))
    model: Mapped[str] = mapped_column(String(120), info=_tag("P0"))


class EvalRun(Base):
    __tablename__ = "eval_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(16), info=_tag("P0"))
    started_at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P0"))
    model: Mapped[str] = mapped_column(String(120), info=_tag("P0"))
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, info=_tag("P0"))
    report_path: Mapped[str | None] = mapped_column(String(260), nullable=True, info=_tag("P0"))


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True, info=_tag("P0"))
    value: Mapped[Any] = mapped_column(JSON, info=_tag("P4"))
    updated_by: Mapped[str] = mapped_column(String(64), info=_tag("P4"))
    updated_at: Mapped[datetime] = mapped_column(IsoDateTime(), info=_tag("P0"))


class KbDocument(Base):
    __tablename__ = "kb_documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, info=_tag("P0"))
    title: Mapped[str] = mapped_column(String(200), info=_tag("P0"))
    version: Mapped[int] = mapped_column(Integer, info=_tag("P0"))
    classification: Mapped[str] = mapped_column(String(16), info=_tag("P0"))
    source_path: Mapped[str] = mapped_column(String(260), info=_tag("P0"))
    sha256: Mapped[str] = mapped_column(String(64), info=_tag("P0"))
