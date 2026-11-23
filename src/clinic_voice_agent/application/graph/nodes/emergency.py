"""Emergency node: deterministic urgent protocol and handoff offer (S11, T9)."""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.context import CallRuntime, require_context
from clinic_voice_agent.application.graph.state import VoiceState, identity_from_dict
from clinic_voice_agent.application.tools.catalog import ToolExecutionError
from clinic_voice_agent.application.tools.impl import ToolContext
from clinic_voice_agent.application.trace import traced
from clinic_voice_agent.domain.identity import IdentityPolicy
from clinic_voice_agent.domain.policy.gate import GateCall
from clinic_voice_agent.locale import es_ec


@traced("emergency")
async def emergency_node(state: VoiceState, runtime: Runtime[CallRuntime]) -> dict[str, Any]:
    """Report the emergency immediately, regardless of the model or lock state."""
    ctx = require_context(runtime)
    now = ctx.clock.now()
    identity = identity_from_dict(state.get("identity"))
    subject = identity.acting_for or identity.patient_id
    tool_context = ToolContext(
        subject_patient_id=subject,
        call_id=str(state.get("call_id", "")),
        now=now,
        verified=IdentityPolicy.is_verified(identity, now) or identity.just_registered,
        intent=es_ec.EMERGENCY_DESCRIPTION,
        tools_used=("report_emergency",),
    )
    ticket_id: str | None = None
    try:
        result = await ctx.tool_executor.run(
            GateCall(name="report_emergency", args={}, call_id="emergency"), tool_context
        )
        ticket_id = str(result.data.get("ticket_id") or "") or None
    except ToolExecutionError as error:
        ctx.audit.append(
            event="tool.failed",
            actor="emergency",
            call_id=state.get("call_id"),
            payload={"tool": "report_emergency", "error": str(error)},
        )
    return {
        "emergency_offer": True,
        "handoff": {
            "reason": "emergency",
            "priority": "urgent",
            "target": "300",
            "ticket_id": ticket_id,
        },
        "reply_override": f"{es_ec.EMERGENCY_PROTOCOL} {es_ec.EMERGENCY_OFFER}",
        "reply_exempt": True,
        "trace_events": [
            {"emergency": {"ticket_id": ticket_id, "reported": ticket_id is not None}}
        ],
    }


__all__ = ["emergency_node"]
