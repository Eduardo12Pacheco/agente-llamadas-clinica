"""Deterministic guardrail replies (S11, T8, D17)."""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.context import CallRuntime
from clinic_voice_agent.application.graph.state import VoiceState
from clinic_voice_agent.application.trace import traced
from clinic_voice_agent.domain.clinic import POLICY_TEXTS
from clinic_voice_agent.locale import es_ec

_BY_KIND = {
    "injection": es_ec.GUARDRAIL_INJECTION,
    "abuse": es_ec.GUARDRAIL_ABUSE,
    "off_topic": es_ec.GUARDRAIL_OFF_TOPIC,
    "medical_advice": f"{POLICY_TEXTS['medical_advice']} {es_ec.GUARDRAIL_MEDICAL_OFFER}",
    "human_request": es_ec.GUARDRAIL_REDIRECT,
    "complaint": es_ec.GUARDRAIL_ABUSE,
}


@traced("guardrail_reply")
async def guardrail_reply_node(state: VoiceState, runtime: Runtime[CallRuntime]) -> dict[str, Any]:
    """Answer a blocking guardrail with a fixed, policy-safe sentence."""
    guardrail = state.get("guardrail") or {}
    kind = str(guardrail.get("kind", ""))
    exempt = kind == "medical_advice"
    return {
        "reply_override": _BY_KIND.get(kind, es_ec.GUARDRAIL_REDIRECT),
        "reply_exempt": exempt,
        "trace_events": [{"guardrail_reply": {"kind": kind}}],
    }


__all__ = ["guardrail_reply_node"]
