"""Typed request/response models for the operator API (T14)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class UserOut(BaseModel):
    """Non-secret operator account representation."""

    id: int
    username: str
    role: str


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class LoginResponse(BaseModel):
    user: UserOut
    csrf_token: str


class MeResponse(BaseModel):
    user: UserOut
    csrf_token: str


class HealthOut(BaseModel):
    status: str
    version: str


class ServiceStatusOut(BaseModel):
    ok: bool
    detail: str = ""


class ReadyOut(BaseModel):
    ready: bool
    db: bool
    llm: ServiceStatusOut
    stt: ServiceStatusOut
    tts: ServiceStatusOut
    vad: ServiceStatusOut
    sip: ServiceStatusOut


class CallSummaryOut(BaseModel):
    id: str
    channel: str
    started_at: datetime
    duration_ms: int | None = None
    owner: str
    status: str
    patient_id: str | None = None
    patient_name: str | None = None
    verified: bool
    caller_hint: str | None = None
    last_text: str | None = None
    latency_p50_ms: int | None = None


class CallTurnOut(BaseModel):
    idx: int
    role: str
    source: str
    text: str
    interrupted: bool = False
    confidence: float | None = None
    started_ms: int | None = None
    ended_ms: int | None = None
    endpoint_ms: int | None = None
    stt_ms: int | None = None
    llm_first_token_ms: int | None = None
    llm_total_ms: int | None = None
    tts_first_chunk_ms: int | None = None
    first_audio_ms: int | None = None
    decisions: list[dict[str, Any]] = Field(default_factory=list)
    trace_id: int | None = None
    trace_turn: int | None = None


class TicketOut(BaseModel):
    id: str
    reason: str
    priority: str
    status: str
    summary: str | None = None
    created_at: datetime


class BlockedToolOut(BaseModel):
    tool: str
    reason: str
    attempted: bool = False


class CallIdentityOut(BaseModel):
    status: str = "anonymous"
    attempts_left: int = 3
    cedula_requested: bool = False
    cedula_collected: bool = False
    cedula_match: bool | None = None
    blocked_tools: list[BlockedToolOut] = Field(default_factory=list)


class CallDetailOut(BaseModel):
    id: str
    channel: str
    status: str
    owner: str
    started_at: datetime
    ended_at: datetime | None = None
    end_reason: str | None = None
    caller_label: str | None = None
    caller_hint: str | None = None
    patient_id: str | None = None
    patient_name: str | None = None
    verified: bool = False
    risk_score: int = 0
    summary: str | None = None
    duration_ms: int | None = None
    state: str = "ended"
    recording_available: bool = False
    identity: CallIdentityOut = Field(default_factory=CallIdentityOut)
    turns: list[CallTurnOut] = Field(default_factory=list)
    ticket: TicketOut | None = None
    events: list[dict[str, Any]] = Field(default_factory=list)


class ApprovalOut(BaseModel):
    id: str
    call_id: str
    tool: str
    action_text: str
    human_text: str
    risk: str
    rule_id: str
    status: str
    requested_at: datetime
    expires_at: datetime
    decided_by: str | None = None
    decided_at: datetime | None = None
    decision_reason: str | None = None
    countdown_s: int | None = None
    patient_id: str | None = None
    patient_name: str | None = None
    call_active: bool = False


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str | None = Field(default=None, max_length=500)


class AppointmentOut(BaseModel):
    id: str
    patient_id: str
    patient_name: str | None = None
    service_code: str
    practitioner_id: str
    branch: str
    start_at: datetime
    end_at: datetime
    status: str
    created_by_call_id: str | None = None


class PatientOut(BaseModel):
    id: str
    full_name: str
    cedula: str
    birth_date: str
    sex: str
    phone: str
    email: str
    preferred_branch: str
    insurer: str | None = None
    guardian_id: str | None = None


class ClinicalOut(BaseModel):
    allergies: str
    treatment_plan: str
    notes: str
    last_diagnosis: str


class PatientDetailOut(PatientOut):
    clinical: ClinicalOut | None = None


class AuditRowOut(BaseModel):
    seq: int
    ts: datetime
    actor: str
    event: str
    call_id: str | None = None
    hash: str = ""
    hash_short: str
    payload: dict[str, Any] = Field(default_factory=dict)


class ChainStatusOut(BaseModel):
    ok: bool
    count: int
    first_bad_seq: int | None = None


class TraceOut(BaseModel):
    id: int
    call_id: str
    started_at: datetime
    duration_ms: int
    model: str
    turn_idx: int | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    spans: list[dict[str, Any]] = Field(default_factory=list)


class EvalResultOut(BaseModel):
    id: str
    title: str = ""
    passed: bool = False
    failures: list[str] = Field(default_factory=list)
    replies: list[str] = Field(default_factory=list)
    tools_called: list[str] = Field(default_factory=list)
    identity_status: str | None = None


class EvalRunOut(BaseModel):
    id: int
    kind: str
    started_at: datetime
    model: str
    summary: dict[str, Any] = Field(default_factory=dict)
    report_path: str | None = None
    results: list[EvalResultOut] = Field(default_factory=list)


class EvalScenarioOut(BaseModel):
    id: str
    title: str
    tags: list[str] = Field(default_factory=list)
    adversarial: bool = False


class EvalRunRequest(BaseModel):
    kind: Literal["text", "audio"] = "text"
    model: Literal["fake", "ollama"] = "fake"


class EvalRunAccepted(BaseModel):
    run_id: str


class SettingsOut(BaseModel):
    values: dict[str, Any]
    secrets: dict[str, dict[str, bool]]
    stt_models: list[dict[str, Any]]
    voices: list[dict[str, Any]]
    devices: dict[str, list[dict[str, Any]]]


class SettingsUpdateRequest(BaseModel):
    values: dict[str, Any]


class SecretUpdateRequest(BaseModel):
    api_key: str = Field(min_length=1, max_length=512)


class TtsPreviewRequest(BaseModel):
    text: str = Field(min_length=1, max_length=160)


class SimScenarioOut(BaseModel):
    id: str
    title: str
    description: str
    patient: str | None = None
    turns: int


class SimPlayOut(BaseModel):
    call_id: str


class TransferOut(BaseModel):
    transferred: bool


class OkOut(BaseModel):
    ok: bool = True


class PolicyToolOut(BaseModel):
    tool: str
    purpose: str
    requires_verified: bool
    risk: str
    approval: bool
    readback: bool


class PrivacyEraseOut(BaseModel):
    ok: bool = True
    patient_id: str


class SeedOut(BaseModel):
    ok: bool = True
    patients: int
    appointments: int
    minors: int
    clinical_records: int


__all__ = [
    "AppointmentOut",
    "ApprovalDecisionRequest",
    "ApprovalOut",
    "AuditRowOut",
    "CallDetailOut",
    "CallSummaryOut",
    "CallTurnOut",
    "ChainStatusOut",
    "ClinicalOut",
    "EvalRunAccepted",
    "EvalRunOut",
    "EvalRunRequest",
    "EvalScenarioOut",
    "HealthOut",
    "LoginRequest",
    "LoginResponse",
    "MeResponse",
    "OkOut",
    "PatientDetailOut",
    "PatientOut",
    "ReadyOut",
    "SecretUpdateRequest",
    "ServiceStatusOut",
    "SettingsOut",
    "SettingsUpdateRequest",
    "SimPlayOut",
    "SimScenarioOut",
    "TicketOut",
    "TraceOut",
    "TransferOut",
    "TtsPreviewRequest",
    "UserOut",
]
