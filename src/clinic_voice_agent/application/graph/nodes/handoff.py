"""Handoff node: operator ticket, P0-P2 summary and human ownership (S12, T9)."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import HumanMessage, ToolMessage
from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.context import CallRuntime, require_context
from clinic_voice_agent.application.graph.routing import RISK_HANDOFF_THRESHOLD
from clinic_voice_agent.application.graph.state import VoiceState, identity_from_dict
from clinic_voice_agent.application.services.summary import CallSummaryInput, SummaryService
from clinic_voice_agent.application.trace import traced
from clinic_voice_agent.domain.identity import IdentityStatus
from clinic_voice_agent.domain.models import AppointmentRecord, PatientRecord
from clinic_voice_agent.domain.policy.redaction import redact
from clinic_voice_agent.locale import es_ec

_URGENT_REASONS = frozenset({"emergency"})


def _last_human_text(state: VoiceState) -> str | None:
    for message in reversed(state.get("messages", [])):
        if isinstance(message, HumanMessage):
            text = str(message.content).strip()
            return redact(text)[:200] or None
    return None


def _tools_used(state: VoiceState) -> tuple[str, ...]:
    names: list[str] = []
    for message in state.get("messages", []):
        if isinstance(message, ToolMessage) and message.name and message.name not in names:
            names.append(message.name)
    return tuple(names)


def _reason(state: VoiceState) -> str:  # noqa: PLR0911 - one branch per documented reason
    handoff = state.get("handoff")
    if isinstance(handoff, dict) and handoff.get("reason"):
        return str(handoff["reason"])
    identity = identity_from_dict(state.get("identity"))
    if identity.status is IdentityStatus.LOCKED:
        return "identity_lockout"
    if state.get("emergency_offer"):
        return "emergency"
    guardrail = state.get("guardrail")
    if isinstance(guardrail, dict):
        kind = str(guardrail.get("kind", ""))
        if kind == "human_request":
            return "human_requested"
        if kind == "complaint":
            return "complaint"
        return kind or "guardrail"
    if int(state.get("risk_score", 0) or 0) >= RISK_HANDOFF_THRESHOLD:
        return "risk_score"
    return "two_unresolved_turns"


def _subject(
    ctx: CallRuntime, state: VoiceState
) -> tuple[PatientRecord | None, tuple[AppointmentRecord, ...]]:
    identity = identity_from_dict(state.get("identity"))
    subject = identity.acting_for or identity.patient_id
    if subject is None or identity.status is not IdentityStatus.VERIFIED:
        return None, ()
    patient = ctx.services.patients.get(subject)
    appointments = (
        tuple(ctx.services.appointments.list_for_patient(subject, from_dt=ctx.clock.now()))
        if patient is not None
        else ()
    )
    return patient, appointments


@traced("handoff")
async def handoff_node(state: VoiceState, runtime: Runtime[CallRuntime]) -> dict[str, Any]:
    """Create the operator ticket, persist P0-P2 context and hand the call over."""
    ctx = require_context(runtime)
    call_id = str(state.get("call_id", ""))
    reason = _reason(state)
    priority = "urgent" if reason in _URGENT_REASONS else "normal"
    patient, appointments = _subject(ctx, state)
    summary = await SummaryService(
        ctx.chat_model if ctx.settings.llm_provider != "fake" else None,
        timeout_s=ctx.settings.llm_timeout_s,
    ).summarize(
        CallSummaryInput(
            intent=_last_human_text(state),
            tools_used=_tools_used(state),
            appointments=appointments,
            patient=patient,
            verified=patient is not None,
        ),
        now=ctx.clock.now(),
        output_filter=ctx.filter_state.build("") if ctx.filter_state is not None else None,
    )
    raw_handoff = state.get("handoff")
    existing: dict[str, Any] = raw_handoff if isinstance(raw_handoff, dict) else {}
    ticket_id = str(existing.get("ticket_id", "") or "")
    if not ticket_id:
        ticket = ctx.services.handoff.create_ticket(
            call_id=call_id,
            reason=reason,
            priority=priority,
            summary=summary,
            now=ctx.clock.now(),
        )
        ticket_id = ticket.id
    handoff = {
        "reason": reason,
        "ticket_id": ticket_id,
        "priority": priority,
        "target": "300",
        "summary": summary,
    }
    if ctx.events is not None:
        ctx.events.emit(
            "handoff.created",
            call_id,
            {"reason": reason, "ticket_id": ticket_id, "priority": priority},
        )
    return {
        "owner": "human",
        "handoff": handoff,
        "reply_override": es_ec.HANDOFF_SENTENCE,
        "reply_exempt": True,
        "trace_events": [
            {"handoff": {"reason": reason, "ticket_id": ticket_id, "priority": priority}}
        ],
    }


__all__ = ["handoff_node"]
