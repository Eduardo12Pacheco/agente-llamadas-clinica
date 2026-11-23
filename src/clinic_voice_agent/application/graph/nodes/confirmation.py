"""Confirmation node: spoken yes/no over the pending read-back (S7, T9).

A write only executes when the caller answers "sí" to the read-back and the
policy gate re-evaluates the exact same canonical arguments hash. A different
answer, a different hash or a malformed call never reuses a previous
confirmation.
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.context import CallRuntime, require_context
from clinic_voice_agent.application.graph.state import VoiceState, identity_from_dict
from clinic_voice_agent.application.trace import traced
from clinic_voice_agent.domain.models import ChannelKind
from clinic_voice_agent.domain.policy.gate import (
    DecisionKind,
    GateCall,
    GateContext,
    PolicyGate,
    canonical_hash,
)
from clinic_voice_agent.domain.policy.risk import RiskFacts
from clinic_voice_agent.domain.speech.confirm import classify_confirmation
from clinic_voice_agent.locale import es_ec

MAX_CONFIRMATION_RETRIES = 2


def _channel(value: Any) -> ChannelKind:
    return value if isinstance(value, ChannelKind) else ChannelKind(str(value or "text"))


def _risk_facts(call: GateCall, ctx: CallRuntime) -> RiskFacts:
    if call.name not in {"cancel_appointment", "reschedule_appointment"}:
        return RiskFacts()
    appointment_id = str(call.args.get("appointment_id", ""))
    appointment = ctx.services.appointments.get(appointment_id)
    if appointment is None:
        return RiskFacts()
    now = ctx.clock.now()
    if call.name == "cancel_appointment":
        return RiskFacts(hours_until_start=ctx.services.booking.hours_until(appointment, now))
    return RiskFacts(
        reschedules_last_24h=ctx.services.booking.reschedules_last_24h(appointment_id, now)
    )


def _cancelled(retries: int, text: str = es_ec.CONFIRMATION_REJECTED) -> dict[str, Any]:
    return {
        "pending_action": None,
        "confirmation": None,
        "confirmation_retries": 0,
        "approved_calls": [],
        "confirmed_hash": None,
        "reply_override": text,
        "reply_exempt": True,
        "trace_events": [{"confirmation": {"event": "cancelled", "retries": retries}}],
    }


@traced("confirmation")
async def confirmation_node(  # noqa: PLR0911 - one branch per documented answer
    state: VoiceState, runtime: Runtime[CallRuntime]
) -> dict[str, Any]:
    """Classify the caller's answer and re-dispatch the pending write if confirmed."""
    ctx = require_context(runtime)
    pending = state.get("pending_action")
    if not isinstance(pending, dict) or not pending:
        return _cancelled(int(state.get("confirmation_retries", 0) or 0))

    answer = classify_confirmation(str(state.get("turn_text", "")))
    retries = int(state.get("confirmation_retries", 0) or 0)
    if answer == "no":
        return _cancelled(retries)
    if answer != "yes":
        if retries >= MAX_CONFIRMATION_RETRIES:
            return _cancelled(retries, es_ec.CONFIRMATION_CANCELLED)
        return {
            "confirmation_retries": retries + 1,
            "reply_override": es_ec.CONFIRMATION_REASK,
            "reply_exempt": True,
            "trace_events": [{"confirmation": {"event": "unknown", "retries": retries + 1}}],
        }

    tool = str(pending.get("tool", ""))
    args = dict(pending.get("args") or {})
    call_id = str(pending.get("id", ""))
    args_hash = str(pending.get("args_hash") or canonical_hash(tool, args))
    identity = identity_from_dict(state.get("identity"))
    gate_call = GateCall(name=tool, args=args, call_id=call_id)
    context = GateContext(
        identity=identity,
        channel=_channel(state.get("channel")),
        now=ctx.clock.now(),
        calls_this_turn=int(state.get("tool_calls_turn", 0) or 0),
        calls_total=int(state.get("tool_calls_total", 0) or 0),
        confirmed_hash=args_hash,
        approval_granted_hash=None,
        locked=bool(state.get("locked", False)),
        risk_facts=_risk_facts(gate_call, ctx),
    )
    decision = PolicyGate().evaluate(gate_call, context)
    for spec in decision.audit_events:
        ctx.audit.append(
            event=spec.event,
            actor="confirmation",
            call_id=state.get("call_id"),
            payload=dict(spec.data),
        )

    if decision.kind is DecisionKind.ALLOW:
        return {
            "approved_calls": [{"id": call_id, "name": tool, "args": dict(decision.args)}],
            "pending_action": None,
            "confirmation": "confirmed",
            "confirmation_retries": 0,
            "confirmed_hash": None,
            "gate_route": "execute_tools",
            "reply_override": None,
            "reply_exempt": False,
            "trace_events": [
                {"confirmation": {"event": "confirmed", "tool": tool, "route": "execute_tools"}}
            ],
        }
    if decision.kind is DecisionKind.NEEDS_APPROVAL:
        return {
            "pending_action": {
                **pending,
                "risk": decision.risk.level.value if decision.risk is not None else "high",
                "rule_id": decision.risk.rule_id if decision.risk is not None else "high_risk",
            },
            "confirmation": None,
            "confirmation_retries": 0,
            "confirmed_hash": None,
            "gate_route": "approval",
            "reply_override": None,
            "trace_events": [
                {"confirmation": {"event": "needs_approval", "tool": tool, "route": "approval"}}
            ],
        }

    return {
        "pending_action": None,
        "confirmation": None,
        "confirmation_retries": 0,
        "confirmed_hash": None,
        "gate_route": "agent",
        "reply_override": es_ec.CONFIRMATION_REJECTED,
        "reply_exempt": True,
        "trace_events": [
            {
                "confirmation": {
                    "event": "gate_rejected",
                    "tool": tool,
                    "reason": decision.reason_code,
                }
            }
        ],
    }


__all__ = ["MAX_CONFIRMATION_RETRIES", "confirmation_node"]
