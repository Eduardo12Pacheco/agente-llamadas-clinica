"""Policy gate node: every model tool call crosses the deterministic gate (T8).

The node never executes anything: it writes the audit events of the decisions,
builds ``ToolMessage`` objects for the model, keeps the allowed calls for
``execute_tools`` and records the single outgoing route by precedence.
"""

from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage, ToolMessage
from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.context import CallRuntime, require_context
from clinic_voice_agent.application.graph.state import VoiceState, identity_from_dict
from clinic_voice_agent.application.trace import traced
from clinic_voice_agent.domain.models import ChannelKind
from clinic_voice_agent.domain.policy.gate import (
    Decision,
    DecisionKind,
    GateCall,
    GateContext,
    PolicyGate,
    canonical_hash,
)
from clinic_voice_agent.domain.policy.redaction import redact
from clinic_voice_agent.domain.policy.risk import RiskFacts
from clinic_voice_agent.locale import es_ec

_PRECEDENCE = {
    DecisionKind.NEEDS_IDENTITY: 4,
    DecisionKind.NEEDS_APPROVAL: 3,
    DecisionKind.NEEDS_CONFIRMATION: 2,
    DecisionKind.ALLOW: 1,
    DecisionKind.DENY: 0,
    DecisionKind.INVALID_ARGS: 0,
}

_ROUTE_BY_KIND = {
    DecisionKind.NEEDS_IDENTITY: "identity",
    DecisionKind.NEEDS_APPROVAL: "approval",
    DecisionKind.NEEDS_CONFIRMATION: "readback",
}


def _last_ai_message(state: VoiceState) -> AIMessage | None:
    messages = state.get("messages", [])
    for message in reversed(messages):
        if isinstance(message, AIMessage):
            return message
    return None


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


@traced("policy_gate")
async def policy_gate_node(  # noqa: PLR0912 - documented D19 order
    state: VoiceState, runtime: Runtime[CallRuntime]
) -> dict[str, Any]:
    """Evaluate every pending tool call and route to the highest-precedence need."""
    ctx = require_context(runtime)
    message = _last_ai_message(state)
    if message is None or not message.tool_calls:
        return {"gate_route": "agent"}

    identity = identity_from_dict(state.get("identity"))
    approval = state.get("approval") or {}
    approval_granted_hash = (
        approval.get("args_hash") if approval.get("status") == "approved" else None
    )
    gate = PolicyGate()
    tool_messages: list[ToolMessage] = []
    approved_calls: list[dict[str, Any]] = []
    pending_action: dict[str, Any] | None = None
    pending_resume_note: str | None = None
    decisions: list[Decision] = []
    risk = int(state.get("risk_score", 0) or 0)

    for index, call in enumerate(message.tool_calls):
        name = str(call.get("name", ""))
        args = call.get("args") or {}
        call_id = str(call.get("id", ""))
        gate_call = GateCall(name=name, args=args, call_id=call_id)
        gate_context = GateContext(
            identity=identity,
            channel=_channel(state.get("channel")),
            now=ctx.clock.now(),
            calls_this_turn=int(state.get("tool_calls_turn", 0) or 0) + index,
            calls_total=int(state.get("tool_calls_total", 0) or 0) + index,
            confirmed_hash=state.get("confirmed_hash"),
            approval_granted_hash=approval_granted_hash,
            locked=bool(state.get("locked", False)),
            risk_facts=_risk_facts(gate_call, ctx),
        )
        decision = gate.evaluate(gate_call, gate_context)
        decisions.append(decision)
        for spec in decision.audit_events:
            ctx.audit.append(
                event=spec.event,
                actor="policy-gate",
                call_id=state.get("call_id"),
                payload=dict(spec.data),
            )
        if decision.reason_code == "unknown_tool":
            risk += 5
        if decision.kind is DecisionKind.ALLOW:
            approved_calls.append({"id": call_id, "name": name, "args": dict(decision.args)})
            continue
        tool_messages.append(
            ToolMessage(
                content=decision.llm_message or f"Acción no permitida: {decision.reason_code}",
                tool_call_id=call_id,
                name=name,
            )
        )
        if decision.kind in {DecisionKind.NEEDS_CONFIRMATION, DecisionKind.NEEDS_APPROVAL}:
            if pending_action is None:
                pending_action = {
                    "id": call_id,
                    "tool": name,
                    "args": dict(decision.args),
                    "args_hash": canonical_hash(name, decision.args),
                    "readback_text": decision.readback or decision.llm_message,
                    "risk": decision.risk.level.value if decision.risk is not None else "medium",
                    "rule_id": decision.risk.rule_id
                    if decision.risk is not None
                    else "standard_write",
                }
        elif decision.kind is DecisionKind.NEEDS_IDENTITY and pending_resume_note is None:
            pending_resume_note = es_ec.NOTICE_PENDING_REQUEST.format(tool=name)

    strongest = max(decisions, key=lambda item: _PRECEDENCE[item.kind], default=None)
    if strongest is None:
        route = "agent"
    elif strongest.kind in _ROUTE_BY_KIND:
        route = _ROUTE_BY_KIND[strongest.kind]
    elif approved_calls:
        route = "execute_tools"
    else:
        route = "agent"

    if ctx.events is not None:
        for call, decision in zip(message.tool_calls, decisions, strict=False):
            ctx.events.emit(
                "policy.decision",
                state.get("call_id"),
                {
                    "tool": str(call.get("name", "")),
                    "args": {
                        key: redact(str(value))
                        for key, value in dict(call.get("args") or {}).items()
                    },
                    "kind": decision.kind.value,
                    "reason_code": decision.reason_code,
                    "rule_id": decision.risk.rule_id if decision.risk is not None else None,
                    "risk": decision.risk.level.value if decision.risk is not None else None,
                },
            )

    return {
        "messages": tool_messages,
        "approved_calls": approved_calls,
        "gate_route": route,
        "pending_action": pending_action,
        "pending_resume_note": pending_resume_note,
        "confirmed_hash": None if route == "execute_tools" else state.get("confirmed_hash"),
        "risk_score": risk,
        "trace_events": [
            {
                "policy_gate": {
                    "decisions": [
                        {"tool": str(call.get("name", "")), "kind": decision.kind.value}
                        for call, decision in zip(message.tool_calls, decisions, strict=False)
                    ]
                }
            }
        ],
    }


__all__ = ["policy_gate_node"]
