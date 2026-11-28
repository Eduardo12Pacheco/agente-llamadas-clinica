"""Small domain enums shared by every layer.

They are pure ``Enum``/``IntEnum`` types on purpose: no framework imports may
leak into the domain (see the import-linter contract).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from enum import IntEnum, StrEnum
from typing import Any


class Classification(IntEnum):
    """Field-level data classification (CLINIC.md section 4)."""

    P0 = 0
    P1 = 1
    P2 = 2
    P3 = 3
    P4 = 4

    @property
    def label(self) -> str:
        """Return the canonical ``P<n>`` label used in documents and the UI."""
        return f"P{self.value}"


class Risk(StrEnum):
    """Risk level of a tool call (CLINIC.md section 6)."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    PRIORITY = "priority"


class Role(StrEnum):
    """Operator roles (CLINIC.md section 9)."""

    RECEPCION = "recepcion"
    CLINICIAN = "clinician"
    ADMIN = "admin"


class ChannelKind(StrEnum):
    """Supported conversation channels."""

    BROWSER = "browser"
    SIP = "sip"
    TWILIO = "twilio"
    MIC = "mic"
    WAV = "wav"
    TEXT = "text"
    SCRIPTED = "scripted"


class TurnSource(StrEnum):
    """How a caller turn reached the agent."""

    SPEECH = "speech"
    DTMF = "dtmf"
    TEXT = "text"


class CallOwner(StrEnum):
    """Who currently owns the conversation."""

    BOT = "bot"
    HUMAN = "human"
    CLOSED = "closed"


class CallEndReason(StrEnum):
    """Why a call ended."""

    HANGUP = "hangup"
    SILENCE_TIMEOUT = "silence_timeout"
    MAX_DURATION = "max_duration"
    HANDOFF = "handoff"
    TRANSFERRED = "transferred"
    ERROR = "error"
    GOODBYE = "goodbye"


@dataclass(frozen=True, slots=True)
class PatientRecord:
    """A patient row as stored by the persistence adapter."""

    id: str
    full_name: str
    cedula: str
    birth_date: date
    sex: str
    phone: str
    email: str
    preferred_branch: str
    insurer: str | None = None
    guardian_id: str | None = None
    consent_lopdp_at: datetime | None = None
    erased_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class AppointmentRecord:
    """An appointment row; ``start_at``/``end_at`` are timezone-aware."""

    id: str
    patient_id: str
    service_code: str
    practitioner_id: str
    branch: str
    start_at: datetime
    end_at: datetime
    status: str
    created_by_call_id: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    cancelled_reason: str | None = None


@dataclass(frozen=True, slots=True)
class AppointmentChangeRecord:
    """A reschedule/cancel history row."""

    id: int
    appointment_id: str
    kind: str
    at: datetime
    call_id: str | None = None


@dataclass(frozen=True, slots=True)
class CallRecord:
    """A call row."""

    id: str
    channel: str
    status: str
    owner: str
    started_at: datetime
    thread_id: str
    ended_at: datetime | None = None
    end_reason: str | None = None
    caller_label: str | None = None
    patient_id: str | None = None
    verified: bool = False
    risk_score: int = 0
    recording_path: str | None = None
    recording_consent: bool | None = None
    summary: str | None = None
    duration_ms: int | None = None


@dataclass(frozen=True, slots=True)
class CallTurnRecord:
    """One caller/agent/system turn with its latency metrics."""

    call_id: str
    idx: int
    role: str
    source: str
    text: str
    text_redacted: str
    started_ms: int | None = None
    ended_ms: int | None = None
    stt_ms: int | None = None
    endpoint_ms: int | None = None
    llm_first_token_ms: int | None = None
    llm_total_ms: int | None = None
    tts_first_chunk_ms: int | None = None
    first_audio_ms: int | None = None
    interrupted: bool = False
    confidence: float | None = None
    decisions: tuple[Mapping[str, Any], ...] = ()
    id: int | None = None


@dataclass(frozen=True, slots=True)
class TicketRecord:
    """A handoff ticket."""

    id: str
    call_id: str
    reason: str
    priority: str
    status: str
    created_at: datetime
    summary: str | None = None
    assigned_to: str | None = None


@dataclass(frozen=True, slots=True)
class ApprovalRecord:
    """A pending/decided high-risk action approval."""

    id: str
    call_id: str
    tool: str
    args_redacted: Mapping[str, Any]
    human_text: str
    risk: str
    rule_id: str
    status: str
    requested_at: datetime
    expires_at: datetime
    decided_by: str | None = None
    decided_at: datetime | None = None
    decision_reason: str | None = None


@dataclass(frozen=True, slots=True)
class UserRecord:
    """An operator account."""

    id: int
    username: str
    password_hash: str
    role: str
    disabled: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class SessionRecord:
    """A login session; only the token hash is stored (D26)."""

    id: int
    token_sha256: str
    user_id: int
    csrf_token: str
    expires_at: datetime
    created_at: datetime


@dataclass(frozen=True, slots=True)
class TraceRecord:
    """A persisted graph run trace."""

    id: int
    call_id: str
    started_at: datetime
    duration_ms: int
    spans: tuple[Mapping[str, Any], ...]
    tokens_in: int
    tokens_out: int
    model: str
    turn_idx: int | None = None


@dataclass(frozen=True, slots=True)
class EvalRunRecord:
    """An evaluation run summary."""

    id: int
    kind: str
    started_at: datetime
    model: str
    summary: Mapping[str, Any]
    report_path: str | None = None


@dataclass(frozen=True, slots=True)
class AuditRow:
    """One immutable, hash-chained audit event."""

    seq: int
    ts: datetime
    actor: str
    event: str
    call_id: str | None
    payload: Mapping[str, Any]
    prev_hash: str
    hash: str


@dataclass(frozen=True, slots=True)
class ChainStatus:
    """Result of verifying the audit chain."""

    ok: bool
    count: int
    first_bad_seq: int | None = None


@dataclass(frozen=True, slots=True)
class SettingRecord:
    """A persisted runtime setting override."""

    key: str
    value: Any
    updated_by: str
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ModelInfo:
    """Non-secret description of the configured chat model (D5, S39)."""

    provider: str
    model: str
    base_url: str | None = None


@dataclass(frozen=True, slots=True)
class ModelStatus:
    """Result of a chat model health check."""

    ok: bool
    detail: str = ""
    latency_ms: float = 0.0


@dataclass(frozen=True, slots=True)
class SttHints:
    """Per-utterance hints passed to the STT adapter."""

    hotwords: tuple[str, ...] = ()
    language: str = "es"


@dataclass(frozen=True, slots=True)
class Transcript:
    """The text recognized in one caller utterance (S25)."""

    text: str
    avg_logprob: float = 0.0
    no_speech_prob: float = 0.0
    duration_ms: int = 0
    elapsed_ms: int = 0


@dataclass(frozen=True, slots=True)
class SttInfo:
    """Description of the configured STT model."""

    provider: str
    model: str
    device: str = "cpu"
    compute: str = "int8"
    loaded: bool = False


@dataclass(frozen=True, slots=True)
class VoiceSpec:
    """Optional per-request TTS voice override."""

    name: str
    speaker_id: int | None = None
    length_scale: float = 1.0


@dataclass(frozen=True, slots=True)
class PcmAudio:
    """Mono PCM16 little-endian audio at a known sample rate."""

    pcm16: bytes
    sample_rate: int


@dataclass(frozen=True, slots=True)
class TtsInfo:
    """Description of the configured TTS engine."""

    engine: str
    voice: str
    base_url: str | None = None


@dataclass(frozen=True, slots=True)
class TtsStatus:
    """Result of a TTS sidecar health check."""

    ok: bool
    detail: str = ""
    latency_ms: float = 0.0


@dataclass(frozen=True, slots=True)
class KbHit:
    """One knowledge-base hit returned by the hybrid retriever (D24)."""

    doc_id: str
    title: str
    heading: str
    text: str
    score: float
    confidence: float


@dataclass(frozen=True, slots=True)
class CallInfo:
    """Metadata returned when a telephony channel accepts a call."""

    call_id: str
    channel: ChannelKind
    caller_label: str
    started_at: datetime


@dataclass(frozen=True, slots=True)
class AudioIn:
    """A 20 ms inbound audio frame at the channel wire rate."""

    pcm16: bytes


@dataclass(frozen=True, slots=True)
class DtmfIn:
    """A DTMF digit typed by the caller."""

    digit: str


@dataclass(frozen=True, slots=True)
class HangupIn:
    """The caller hung up or the channel reached end of stream."""

    reason: str = "hangup"


@dataclass(frozen=True, slots=True)
class TextIn:
    """A text message injected by a text fallback or a scripted caller."""

    text: str


InboundEvent = AudioIn | DtmfIn | HangupIn | TextIn


@dataclass(frozen=True, slots=True)
class Event:
    """One realtime event published on the in-process event bus (D27)."""

    id: int
    ts: datetime
    type: str
    call_id: str | None
    data: Mapping[str, Any]
