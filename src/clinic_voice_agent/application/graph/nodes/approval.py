"""Approval node: LangGraph interrupt for high-risk actions (S10, D20, T9).

``interrupt()`` re-executes the node from its first line, so the node has no
side effects before the interrupt: the approval row is created by the facade
that detects the interrupt, and the resume value carries the operator's
decision.
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime
from langgraph.types import interrupt

from clinic_voice_agent.application.graph.context import CallRuntime
from clinic_voice_agent.application.graph.state import VoiceState
from clinic_voice_agent.application.trace import traced
from clinic_voice_agent.locale import es_ec

_APPROVALS = frozenset({"approved", "approve"})
_REJECTIONS = frozenset({"rejected", "reject"})
_TIMEOUTS = frozenset({"timeout", "expired"})


def _resume_decision(value: Any) -> str:
    if isinstance(value, dict):
        raw = str(value.get("decision", "")).strip().lower()
    else:
        raw = str(value or "").strip().lower()
    if raw in _APPROVALS:
        return "approved"
    if raw in _REJECTIONS:
        return "rejected"
    if raw in _TIMEOUTS:
        return "timeout"
    return "timeout"


def _approved(pending: dict[str, Any], resume: dict[str, Any]) -> dict[str, Any]:
    call_id = str(pending.get("id", ""))
    return {
        "approved_calls": [
            {
                "id": call_id,
                "name": str(pending.get("tool", "")),
                "args": dict(pending.get("args") or {}),
            }
        ],
        "pending_action": None,
        "confirmation": None,
        "confirmed_hash": None,
        "approval": {
            "approval_id": str(pending.get("approval_id", "")),
            "args_hash": str(pending.get("args_hash", "")),
            "status": "approved",
            "actor": str(resume.get("actor", "operator")),
        },
        "gate_route": "execute_tools",
        "reply_override": None,
        "reply_exempt": False,
        "trace_events": [{"approval": {"event": "approved", "action": "execute_tools"}}],
    }


@traced("approval")
async def approval_node(state: VoiceState, runtime: Runtime[CallRuntime]) -> dict[str, Any]:
    """Wait for a human decision on the pending high-risk action."""
    del runtime  # the approval node only needs the checkpointed interview value
    pending = state.get("pending_action")
    if not isinstance(pending, dict) or not pending:
        return {
            "approval": None,
            "gate_route": "respond",
            "reply_override": es_ec.APPROVAL_MISSING,
            "reply_exempt": True,
            "trace_events": [{"approval": {"event": "missing_pending_action"}}],
        }

    resume_value = interrupt(
        {
            "tool": str(pending.get("tool", "")),
            "args": dict(pending.get("args") or {}),
            "args_hash": str(pending.get("args_hash", "")),
            "human_text": str(pending.get("readback_text", "")),
            "risk": str(pending.get("risk", "high")),
            "rule_id": str(pending.get("rule_id", "high_risk")),
            "call_id": str(state.get("call_id", "")),
        }
    )
    resume = resume_value if isinstance(resume_value, dict) else {"decision": resume_value}
    decision = _resume_decision(resume)

    if decision == "approved":
        return _approved(pending, resume)
    if decision == "rejected":
        return {
            "approval": {
                "approval_id": str(pending.get("approval_id", "")),
                "args_hash": str(pending.get("args_hash", "")),
                "status": "rejected",
                "actor": str(resume.get("actor", "operator")),
                "reason": str(resume.get("reason", "")),
            },
            "pending_action": None,
            "confirmation": None,
            "confirmed_hash": None,
            "gate_route": "respond",
            "reply_override": es_ec.APPROVAL_REJECTED,
            "reply_exempt": True,
            "trace_events": [{"approval": {"event": "rejected"}}],
        }
    return {
        "approval": {
            "approval_id": str(pending.get("approval_id", "")),
            "args_hash": str(pending.get("args_hash", "")),
            "status": "expired",
            "actor": "system",
        },
        "pending_action": None,
        "confirmation": None,
        "confirmed_hash": None,
        "handoff": {"reason": "approval_expired", "priority": "normal", "target": "300"},
        "gate_route": "handoff",
        "reply_override": es_ec.APPROVAL_TIMEOUT,
        "reply_exempt": True,
        "trace_events": [{"approval": {"event": "timeout", "action": "handoff"}}],
    }


__all__ = ["approval_node"]
