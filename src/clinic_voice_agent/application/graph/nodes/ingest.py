"""Ingest node: normalise the turn, expire verification and reset counters (T8)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.context import CallRuntime, require_context
from clinic_voice_agent.application.graph.state import (
    VoiceState,
    identity_from_dict,
    identity_to_dict,
)
from clinic_voice_agent.application.trace import traced
from clinic_voice_agent.domain.identity import IdentityPolicy, IdentityStatus
from clinic_voice_agent.domain.speech.asr_normalize import normalize_text
from clinic_voice_agent.locale import es_ec


@traced("ingest")
async def ingest_node(state: VoiceState, runtime: Runtime[CallRuntime]) -> dict[str, Any]:
    """Prepare one caller turn before the input guardrails run."""
    ctx = require_context(runtime)
    identity = identity_from_dict(state.get("identity"))
    notices = list(state.get("notices", []))

    if identity.status is IdentityStatus.VERIFIED and not IdentityPolicy.is_verified(
        identity, ctx.clock.now()
    ):
        identity = replace(
            identity,
            status=IdentityStatus.ANONYMOUS,
            patient_id=None,
            acting_for=None,
            verified_at=None,
            last_activity_at=None,
        )
    elif identity.status is IdentityStatus.LOCKED and not IdentityPolicy.is_locked(
        identity, ctx.clock.now()
    ):
        identity = replace(identity, status=IdentityStatus.ANONYMOUS, locked_until=None)

    interrupted = state.get("interrupted")
    if isinstance(interrupted, dict):
        notices.append(es_ec.NOTICE_INTERRUPTED)

    return {
        "turn_text": normalize_text(str(state.get("turn_text", ""))),
        "identity": identity_to_dict(identity),
        "notices": notices,
        "interrupted": None,
        "emergency": False,
        "guardrail": None,
        "approved_calls": [],
        "agent_iterations": 0,
        "tool_calls_turn": 0,
        "confirmed_hash": None,
        "gate_route": None,
        "streamed": False,
        "reply_override": None,
        "reply_exempt": False,
        "reply": None,
        "spoken_reply": None,
    }


__all__ = ["ingest_node"]
