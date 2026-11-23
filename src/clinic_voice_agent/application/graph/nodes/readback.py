"""Read-back node: deterministic spoken confirmation of write arguments (T9).

The node keeps the canonical arguments/hash created by the policy gate and
replaces the model-facing sentence with the voice-ready read-back from the
application builder, so the caller confirms exactly what will be executed.
"""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.context import CallRuntime, require_context
from clinic_voice_agent.application.graph.state import VoiceState
from clinic_voice_agent.application.tools.readback import build_readback
from clinic_voice_agent.application.trace import traced
from clinic_voice_agent.domain.models import AppointmentRecord
from clinic_voice_agent.domain.policy.gate import canonical_hash
from clinic_voice_agent.locale import es_ec

_APPOINTMENT_TOOLS = frozenset({"cancel_appointment", "reschedule_appointment"})


def _last_ai_message(state: VoiceState) -> AIMessage | None:
    messages = state.get("messages", [])
    for message in reversed(messages):
        if isinstance(message, AIMessage):
            return message
    return None


def _appointment(ctx: CallRuntime, pending: dict[str, Any]) -> AppointmentRecord | None:
    tool = str(pending.get("tool", ""))
    if tool not in _APPOINTMENT_TOOLS:
        return None
    args = pending.get("args") or {}
    appointment_id = str(args.get("appointment_id", ""))
    return ctx.services.appointments.get(appointment_id) if appointment_id else None


def _drop_extra_calls(state: VoiceState, pending: dict[str, Any]) -> list[ToolMessage]:
    """Tell the model that a read-back handles exactly one write per turn."""
    message = _last_ai_message(state)
    if message is None:
        return []
    target_hash = pending.get("args_hash")
    dropped: list[ToolMessage] = []
    for call in message.tool_calls:
        name = str(call.get("name", ""))
        args = call.get("args") or {}
        if canonical_hash(name, args) == target_hash:
            continue
        dropped.append(
            ToolMessage(
                content="Solo puedo gestionar una acción a la vez. Confirme esta primero.",
                tool_call_id=str(call.get("id", "")),
                name=name,
            )
        )
    return dropped


@traced("readback")
async def readback_node(state: VoiceState, runtime: Runtime[CallRuntime]) -> dict[str, Any]:
    """Build the exact sentence the caller must confirm before a write."""
    ctx = require_context(runtime)
    pending = state.get("pending_action")
    if not isinstance(pending, dict) or not pending:
        return {
            "reply_override": es_ec.APPROVAL_MISSING,
            "reply_exempt": True,
            "trace_events": [{"readback": {"event": "missing_pending_action"}}],
        }

    tool = str(pending.get("tool", ""))
    args = dict(pending.get("args") or {})
    appointment = _appointment(ctx, pending)
    readback = build_readback(
        tool,
        args,
        now=ctx.clock.now(),
        appointment_start=appointment.start_at if appointment is not None else None,
        service_code=appointment.service_code if appointment is not None else None,
        old_start=appointment.start_at if appointment is not None else None,
        new_start=args.get("start_at"),
    )
    if ctx.filter_state is not None:
        ctx.filter_state.add_allowed(
            str(args.get("cedula") or "") or None,
            str(args.get("phone") or "") or None,
            str(args.get("full_name") or "") or None,
        )

    updated = {**pending, "readback_text": readback}
    dropped = _drop_extra_calls(state, pending)
    return {
        "messages": dropped,
        "pending_action": updated,
        "confirmation": "awaiting",
        "confirmation_retries": 0,
        "confirmed_hash": None,
        "approved_calls": [],
        "reply_override": readback,
        "reply_exempt": True,
        "trace_events": [
            {
                "readback": {
                    "tool": tool,
                    "args_hash": pending.get("args_hash"),
                    "dropped_calls": len(dropped),
                }
            }
        ],
    }


__all__ = ["readback_node"]
