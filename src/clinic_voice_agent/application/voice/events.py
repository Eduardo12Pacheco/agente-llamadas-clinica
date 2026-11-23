"""Typed application events emitted by the graph and voice pipeline (T8).

These dataclasses are the application-level contract; adapters mirror them to
the realtime ``EventBus`` and to the API/UI (T14). They deliberately hold no
I/O or serialisation logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True, slots=True)
class CallStateChanged:
    """The call moved to a new high-level state."""

    call_id: str
    state: str
    at: datetime


@dataclass(frozen=True, slots=True)
class TranscriptTurn:
    """One final caller or agent turn."""

    call_id: str
    role: str
    text: str
    turn: int
    source: str = "speech"
    redacted: bool = False


@dataclass(frozen=True, slots=True)
class ToolCallObserved:
    """A tool call crossed the policy gate."""

    call_id: str
    name: str
    decision: str
    rule: str | None = None
    args: dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class PolicyDecisionObserved:
    """A policy decision was audited during the run."""

    call_id: str
    tool: str
    decision: str
    reason_code: str


@dataclass(frozen=True, slots=True)
class LatencyObserved:
    """Per-turn latency stages (D12)."""

    call_id: str
    turn: int
    endpoint_ms: int
    stt_ms: int
    llm_first_token_ms: int
    llm_total_ms: int
    tts_first_chunk_ms: int
    first_audio_ms: int


VoiceEvent = (
    CallStateChanged | TranscriptTurn | ToolCallObserved | PolicyDecisionObserved | LatencyObserved
)


__all__ = [
    "CallStateChanged",
    "LatencyObserved",
    "PolicyDecisionObserved",
    "ToolCallObserved",
    "TranscriptTurn",
    "VoiceEvent",
]
