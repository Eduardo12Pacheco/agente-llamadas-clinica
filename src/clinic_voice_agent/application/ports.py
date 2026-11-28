"""Persistence, audit and secret ports (typing protocols only).

The protocols deliberately use the small dataclasses from ``domain.models`` so
that the application layer never depends on SQLAlchemy, Alembic or argon2.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any, Protocol

from langchain_core.language_models import LanguageModelInput
from langchain_core.messages import AIMessage
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool

from clinic_voice_agent.domain.clock import Clock
from clinic_voice_agent.domain.models import (
    AppointmentChangeRecord,
    AppointmentRecord,
    ApprovalRecord,
    AuditRow,
    CallInfo,
    CallRecord,
    CallTurnRecord,
    ChainStatus,
    ChannelKind,
    EvalRunRecord,
    Event,
    InboundEvent,
    KbHit,
    ModelInfo,
    ModelStatus,
    PatientRecord,
    PcmAudio,
    SessionRecord,
    SettingRecord,
    SttHints,
    SttInfo,
    TicketRecord,
    TraceRecord,
    Transcript,
    TtsInfo,
    TtsStatus,
    UserRecord,
    VoiceSpec,
)


class PatientRepository(Protocol):
    """Persistence operations for patients."""

    def add(self, patient: PatientRecord) -> PatientRecord: ...

    def get(self, patient_id: str) -> PatientRecord | None: ...

    def find_by_cedula(self, cedula: str) -> PatientRecord | None: ...

    def find_by_phone(self, phone: str) -> PatientRecord | None: ...

    def search(self, query: str, *, limit: int = 20) -> list[PatientRecord]: ...

    def list_for_guardian(self, guardian_id: str) -> list[PatientRecord]: ...

    def anonymize(self, patient_id: str, *, now: datetime) -> bool: ...

    def anonymize_clinical(self, patient_id: str) -> bool: ...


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

    def update_schedule(
        self,
        appointment_id: str,
        *,
        start_at: datetime,
        end_at: datetime,
        practitioner_id: str,
        updated_at: datetime,
    ) -> bool: ...

    def add_change(self, change: AppointmentChangeRecord) -> AppointmentChangeRecord: ...

    def count_changes_last_24h(
        self, appointment_id: str, now: datetime, *, kind: str | None = None
    ) -> int: ...


class CallRepository(Protocol):
    """Persistence operations for calls and their turns."""

    def create(self, call: CallRecord) -> CallRecord: ...

    def get(self, call_id: str) -> CallRecord | None: ...

    def update(self, call_id: str, **changes: Any) -> bool: ...

    def append_turn(self, turn: CallTurnRecord) -> CallTurnRecord: ...

    def update_turn_latency(self, call_id: str, *, idx: int, values: Mapping[str, int]) -> bool: ...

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

    def list_with_recordings(self) -> Sequence[CallRecord]: ...


class TicketRepository(Protocol):
    """Persistence operations for handoff tickets."""

    def add(self, ticket: TicketRecord) -> TicketRecord: ...

    def get(self, ticket_id: str) -> TicketRecord | None: ...

    def list_for_call(self, call_id: str) -> list[TicketRecord]: ...

    def update_status(
        self, ticket_id: str, status: str, *, assigned_to: str | None = None
    ) -> bool: ...

    def next_id(self) -> str: ...


class ApprovalRepository(Protocol):
    """Persistence operations for human approvals."""

    def add(self, approval: ApprovalRecord) -> ApprovalRecord: ...

    def get(self, approval_id: str) -> ApprovalRecord | None: ...

    def list_pending(self, *, now: datetime | None = None) -> list[ApprovalRecord]: ...

    def list_all(self, *, status: str | None = None, limit: int = 100) -> list[ApprovalRecord]: ...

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

    def mark_expired(self, approval_id: str, *, at: datetime) -> bool: ...

    def mark_unfulfilled(self, approval_id: str, *, at: datetime) -> bool: ...

    def next_id(self) -> str: ...


class TraceRepository(Protocol):
    """Persistence operations for graph traces."""

    def add(self, trace: TraceRecord) -> TraceRecord: ...

    def get(self, trace_id: int) -> TraceRecord | None: ...

    def list_for_call(self, call_id: str) -> list[TraceRecord]: ...

    def list_all(self, *, limit: int = 100) -> list[TraceRecord]: ...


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


class ChatModelPort(Protocol):
    """Chat model factory already bound to the tool catalogue (D5, S39)."""

    def build(self, tools: Sequence[BaseTool]) -> Runnable[LanguageModelInput, AIMessage]: ...

    def describe(self) -> ModelInfo: ...

    async def healthcheck(self) -> ModelStatus: ...


class EmbeddingPort(Protocol):
    """Embedding adapter used by the hybrid knowledge index (D24)."""

    dim: int

    async def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class SttPort(Protocol):
    """Speech-to-text adapter (S25)."""

    async def transcribe(
        self, pcm16_16k: bytes, *, hints: SttHints | None = None
    ) -> Transcript: ...

    def describe(self) -> SttInfo: ...

    async def warmup(self) -> None: ...


class TtsPort(Protocol):
    """Text-to-speech adapter; Piper is reached over HTTP only (S26)."""

    async def synthesize(self, text: str, *, voice: VoiceSpec | None = None) -> PcmAudio: ...

    async def healthcheck(self) -> TtsStatus: ...

    def describe(self) -> TtsInfo: ...


class VadPort(Protocol):
    """Voice activity detector: one probability per 512-sample window (S22)."""

    def feed(self, pcm16_16k: bytes) -> list[float]: ...

    def reset(self) -> None: ...


class TelephonyPort(Protocol):
    """Wire channel contract shared by every telephony adapter (S30)."""

    channel: ChannelKind
    wire_sample_rate: int
    supports_dtmf: bool

    async def start(self) -> CallInfo: ...

    def inbound(self) -> AsyncIterator[InboundEvent]: ...

    async def send_audio(self, frame_pcm16: bytes) -> None: ...

    async def clear_playback(self) -> None: ...

    async def transfer(self, target: str) -> bool: ...

    async def hangup(self, reason: str) -> None: ...

    async def aclose(self) -> None: ...


class RecorderPort(Protocol):
    """Two-channel call recorder (D21)."""

    def open(self, call_id: str) -> None: ...

    def write(self, *, caller: bytes | None, agent: bytes | None) -> None: ...

    def close(self) -> Path | None: ...


class KnowledgeSearchPort(Protocol):
    """Patient-facing or operator-facing knowledge search (S37)."""

    async def search(self, query: str, k: int = 4) -> list[KbHit]: ...


class EventBus(Protocol):
    """In-process realtime event bus with replay (D27)."""

    def emit(self, type: str, call_id: str | None, data: Mapping[str, Any]) -> int: ...

    def subscribe(self, call_id: str | None, last_event_id: int | None) -> AsyncIterator[Event]: ...


__all__ = [
    "AppointmentRepository",
    "AttemptRepository",
    "AuditLogPort",
    "CallRepository",
    "ChatModelPort",
    "Clock",
    "EmbeddingPort",
    "EvalRunRepository",
    "EventBus",
    "KnowledgeSearchPort",
    "PatientRepository",
    "RecorderPort",
    "SecretStore",
    "SessionRepository",
    "SettingsStore",
    "SttPort",
    "TelephonyPort",
    "TicketRepository",
    "TraceRepository",
    "TtsPort",
    "UserRepository",
    "VadPort",
]
