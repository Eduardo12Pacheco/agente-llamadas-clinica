"""Tool execution node: run allowed calls, strip classified fields, audit (T8)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from langchain_core.messages import ToolMessage
from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.context import CallRuntime, require_context
from clinic_voice_agent.application.graph.state import VoiceState, identity_from_dict
from clinic_voice_agent.application.tools.catalog import ToolExecutionError
from clinic_voice_agent.application.tools.impl import ToolContext
from clinic_voice_agent.application.trace import traced
from clinic_voice_agent.domain.classification import strip_above
from clinic_voice_agent.domain.clinic import BRANCHES, PRACTITIONERS
from clinic_voice_agent.domain.identity import IdentityPolicy
from clinic_voice_agent.domain.models import Classification
from clinic_voice_agent.domain.policy.gate import GateCall, canonical_hash
from clinic_voice_agent.domain.policy.redaction import redact
from clinic_voice_agent.domain.speech.datetime_es import date_to_words, time_to_words
from clinic_voice_agent.locale import es_ec

_WRITE_TOOLS = frozenset(
    {"book_appointment", "reschedule_appointment", "cancel_appointment", "register_patient"}
)


@traced("execute_tools")
async def execute_tools_node(state: VoiceState, runtime: Runtime[CallRuntime]) -> dict[str, Any]:
    """Execute the calls cleared by the gate and feed typed results back."""
    ctx = require_context(runtime)
    identity = identity_from_dict(state.get("identity"))
    now = ctx.clock.now()
    clearance = IdentityPolicy.clearance(identity, now)
    verified = IdentityPolicy.is_verified(identity, now) or identity.just_registered
    subject = identity.acting_for or identity.patient_id
    tool_context = ToolContext(
        subject_patient_id=subject,
        call_id=str(state.get("call_id", "")),
        now=now,
        verified=verified,
    )
    messages: list[ToolMessage] = []
    executed = 0
    failures = 0
    executed_tools: list[str] = []
    reply_override: str | None = None
    approval = state.get("approval") or {}
    approved_hash = (
        str(approval.get("args_hash", ""))
        if isinstance(approval, dict) and approval.get("status") == "approved"
        else ""
    )
    for item in state.get("approved_calls", []):
        name = str(item.get("name", ""))
        args = item.get("args") or {}
        call_id = str(item.get("id", ""))
        executed += 1
        try:
            # Shielded so a barge-in that cancels the turn cannot half-apply a
            # committed write; the DB transaction is the atomic unit (T13).
            result = await asyncio.shield(
                ctx.tool_executor.run(GateCall(name=name, args=args, call_id=call_id), tool_context)
            )
        except ToolExecutionError as error:
            failures += 1
            ctx.audit.append(
                event="tool.failed",
                actor="tool-executor",
                call_id=state.get("call_id"),
                payload={"tool": name, "error": str(error)},
            )
            messages.append(
                ToolMessage(
                    content=f"No se pudo ejecutar la acción: {error}",
                    tool_call_id=call_id,
                    name=name,
                )
            )
            continue

        filtered = _filter_payload(result.data, result.tags, clearance)
        executed_tools.append(name)
        messages.append(
            ToolMessage(
                content=json.dumps(filtered, ensure_ascii=False, default=str),
                tool_call_id=call_id,
                name=name,
            )
        )
        ctx.audit.append(
            event="tool.executed",
            actor="tool-executor",
            call_id=state.get("call_id"),
            payload={
                "tool": name,
                "fields": sorted(filtered),
                "args_hash": canonical_hash(name, args),
                **(
                    {"authorization": "approval", "approved_hash": approved_hash}
                    if approved_hash
                    else {}
                ),
            },
        )
        if ctx.events is not None:
            ctx.events.emit(
                "tool.call",
                state.get("call_id"),
                {
                    "name": name,
                    "args": {key: redact(str(value)) for key, value in args.items()},
                    "decision": "allow",
                },
            )
        if name in _WRITE_TOOLS:
            reply_override = _write_confirmation(name, filtered, now)
            if name == "register_patient" and ctx.filter_state is not None:
                ctx.filter_state.add_allowed(
                    str(filtered.get("cedula") or "") or None,
                    str(filtered.get("phone") or "") or None,
                    str(filtered.get("full_name") or "") or None,
                )

    notices = list(state.get("notices", []))
    if state.get("interrupted") and executed:
        notices.append(es_ec.NOTICE_INTERRUPTED_COMMITTED)
    unresolved = int(state.get("unresolved_turns", 0) or 0)
    if failures:
        unresolved += 1
    elif executed:
        unresolved = 0
    return {
        "messages": messages,
        "approved_calls": [],
        "tool_calls_turn": int(state.get("tool_calls_turn", 0) or 0) + executed,
        "tool_calls_total": int(state.get("tool_calls_total", 0) or 0) + executed,
        "reply_override": reply_override,
        "reply_exempt": reply_override is not None,
        "notices": notices,
        "unresolved_turns": unresolved,
        "trace_events": [
            {
                "execute_tools": {
                    "executed": executed,
                    "failed": failures,
                    "tools": executed_tools,
                }
            }
        ],
    }


def _filter_payload(
    data: Mapping[str, Any],
    tags: Mapping[str, Classification],
    clearance: Classification,
) -> dict[str, Any]:
    return strip_above(data, tags, clearance)


def _write_confirmation(name: str, data: Mapping[str, Any], now: datetime) -> str:
    if name == "cancel_appointment":
        return es_ec.BOOKING_CANCELLED
    if name == "register_patient":
        return es_ec.PATIENT_REGISTERED
    service = _lower_first(str(data.get("service", "")))
    practitioner_id = str(data.get("practitioner_id", ""))
    practitioner = PRACTITIONERS.get(practitioner_id)
    practitioner_name = practitioner.name if practitioner is not None else practitioner_id
    branch = BRANCHES.get(str(data.get("branch", "")))
    branch_name = branch.name if branch is not None else str(data.get("branch", ""))
    moment = _parse_datetime(data.get("start_at"))
    template = es_ec.BOOKING_CONFIRMED if name == "book_appointment" else es_ec.BOOKING_RESCHEDULED
    if moment is None:
        return template.format(
            service=service,
            practitioner=practitioner_name,
            branch=branch_name,
            date="",
            time="",
        )
    date_words = date_to_words(moment.date(), now.date())
    time_words = time_to_words(moment.timetz().replace(tzinfo=None))
    return template.format(
        service=service,
        practitioner=practitioner_name,
        branch=branch_name,
        date=date_words,
        time=time_words,
    )


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if text else text


def _parse_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


__all__ = ["execute_tools_node"]
