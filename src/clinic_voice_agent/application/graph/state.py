"""Typed LangGraph state for the voice agent (S38, D4, T8).

The state is checkpointed, so it only holds JSON-friendly values: enums are
stored as strings, datetimes as ISO-8601 strings and the frozen
``IdentityState`` as a plain mapping.
"""

from __future__ import annotations

import operator
from datetime import datetime
from typing import Annotated, Any, Literal, TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from clinic_voice_agent.domain.identity import IdentityState, IdentityStatus
from clinic_voice_agent.domain.models import ChannelKind
from clinic_voice_agent.domain.policy.guardrails import GuardrailResult


def identity_to_dict(state: IdentityState) -> dict[str, Any]:
    """Serialise an ``IdentityState`` into JSON-friendly checkpoint values."""
    return {
        "status": state.status.value,
        "cedula_candidate": state.cedula_candidate,
        "dob_candidate": state.dob_candidate,
        "patient_id": state.patient_id,
        "acting_for": state.acting_for,
        "verified_at": _iso(state.verified_at),
        "last_activity_at": _iso(state.last_activity_at),
        "input_retries": state.input_retries,
        "locked_until": _iso(state.locked_until),
        "failed_attempts": state.failed_attempts,
        "is_guardian": state.is_guardian,
        "just_registered": state.just_registered,
    }


def identity_from_dict(payload: Any) -> IdentityState:
    """Rebuild an ``IdentityState`` from its checkpointed mapping."""
    if not isinstance(payload, dict):
        return IdentityState()
    try:
        status = IdentityStatus(str(payload.get("status", IdentityStatus.ANONYMOUS.value)))
    except ValueError:
        status = IdentityStatus.ANONYMOUS
    return IdentityState(
        status=status,
        cedula_candidate=_optional_str(payload.get("cedula_candidate")),
        dob_candidate=_optional_str(payload.get("dob_candidate")),
        patient_id=_optional_str(payload.get("patient_id")),
        acting_for=_optional_str(payload.get("acting_for")),
        verified_at=_parse_dt(payload.get("verified_at")),
        last_activity_at=_parse_dt(payload.get("last_activity_at")),
        input_retries=int(payload.get("input_retries", 0) or 0),
        locked_until=_parse_dt(payload.get("locked_until")),
        failed_attempts=int(payload.get("failed_attempts", 0) or 0),
        is_guardian=bool(payload.get("is_guardian", False)),
        just_registered=bool(payload.get("just_registered", False)),
    )


def guardrail_to_dict(result: GuardrailResult) -> dict[str, Any]:
    """Serialise the last guardrail match for routing and transports."""
    return {
        "kind": result.kind.value,
        "severity": result.severity.value,
        "action": result.action.value,
        "matched": list(result.matched),
    }


class VoiceState(TypedDict, total=False):
    """State of one voice conversation (Architecture table + T8 additions)."""

    messages: Annotated[list[AnyMessage], add_messages]
    call_id: str
    channel: ChannelKind
    turn_index: int
    turn_source: Literal["speech", "dtmf", "text"]
    turn_text: str
    turn_confidence: float | None
    identity: dict[str, Any]
    pending_action: dict[str, Any] | None
    confirmed_hash: str | None
    confirmation: Literal["awaiting", "confirmed", "rejected"] | None
    confirmation_retries: int
    approval: dict[str, Any] | None
    pending_resume_note: str | None
    approved_calls: list[dict[str, Any]]
    tool_calls_turn: int
    tool_calls_total: int
    agent_iterations: int
    risk_score: int
    complaint_streak: int
    abuse_streak: int
    unresolved_turns: int
    owner: Literal["bot", "human", "closed"]
    guardrail: dict[str, Any] | None
    emergency: bool
    emergency_offer: bool
    handoff: dict[str, Any] | None
    reply_override: str | None
    reply_exempt: bool
    reply: str | None
    spoken_reply: str | None
    notices: list[str]
    interrupted: dict[str, Any] | None
    ended: bool
    trace_events: Annotated[list[dict[str, Any]], operator.add]
    # T8 internal routing fields (documented in the plan Log).
    gate_route: str | None
    streamed: bool
    locked: bool


def initial_state(  # noqa: PLR0913
    *,
    call_id: str,
    channel: ChannelKind | str,
    turn_text: str,
    source: Literal["speech", "dtmf", "text"] = "text",
    turn_index: int = 0,
    identity: IdentityState | None = None,
) -> VoiceState:
    """Build the input state for one caller turn."""
    return {
        "messages": [],
        "call_id": call_id,
        "channel": channel if isinstance(channel, ChannelKind) else ChannelKind(channel),
        "turn_index": turn_index,
        "turn_source": source,
        "turn_text": turn_text,
        "turn_confidence": None,
        "identity": identity_to_dict(identity or IdentityState()),
        "pending_action": None,
        "confirmed_hash": None,
        "confirmation": None,
        "confirmation_retries": 0,
        "approval": None,
        "pending_resume_note": None,
        "approved_calls": [],
        "tool_calls_turn": 0,
        "tool_calls_total": 0,
        "agent_iterations": 0,
        "risk_score": 0,
        "complaint_streak": 0,
        "abuse_streak": 0,
        "unresolved_turns": 0,
        "owner": "bot",
        "guardrail": None,
        "emergency": False,
        "emergency_offer": False,
        "handoff": None,
        "reply_override": None,
        "reply_exempt": False,
        "reply": None,
        "spoken_reply": None,
        "notices": [],
        "interrupted": None,
        "ended": False,
        "trace_events": [],
        "gate_route": None,
        "streamed": False,
        "locked": False,
    }


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _parse_dt(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    return text or None


__all__ = [
    "VoiceState",
    "guardrail_to_dict",
    "identity_from_dict",
    "identity_to_dict",
    "initial_state",
]
