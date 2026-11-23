"""Pure routing functions used by the compiled graph (T8, D6)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from langchain_core.messages import AIMessage

MAX_AGENT_ITERATIONS = 6
RISK_HANDOFF_THRESHOLD = 10

_FLOW_STATES = frozenset(
    {
        "collecting_cedula",
        "confirming_cedula",
        "collecting_dob",
        "confirming_dob",
    }
)
_GUARDRAIL_REPLY_ACTIONS = frozenset({"block", "redirect", "policy_sentence", "deescalate"})
_GATE_ROUTES = frozenset({"identity", "approval", "readback", "execute_tools", "agent"})


def _last_ai_message(state: Mapping[str, Any]) -> AIMessage | None:
    messages = state.get("messages")
    if not isinstance(messages, list):
        return None
    for message in reversed(messages):
        if isinstance(message, AIMessage):
            return message
    return None


def route_turn(state: Mapping[str, Any]) -> str:  # noqa: PLR0911
    """Choose the node after ``input_guard`` using the documented precedence."""
    if state.get("emergency"):
        return "emergency"
    if state.get("owner") == "human":
        return "end"

    guardrail = state.get("guardrail")
    if isinstance(guardrail, Mapping):
        if guardrail.get("action") == "handoff":
            return "handoff"
        if guardrail.get("action") in _GUARDRAIL_REPLY_ACTIONS:
            return "guardrail_reply"

    identity = state.get("identity")
    if isinstance(identity, Mapping) and identity.get("status") in _FLOW_STATES:
        return "identity"

    if state.get("pending_action") is not None and state.get("confirmation") == "awaiting":
        return "confirmation"

    if state.get("locked"):
        return "handoff"
    if int(state.get("risk_score", 0) or 0) >= RISK_HANDOFF_THRESHOLD:
        return "handoff"
    return "agent"


def route_after_gate(state: Mapping[str, Any]) -> str:
    """Follow the decision recorded by ``policy_gate`` (precedence already applied)."""
    route = state.get("gate_route")
    if isinstance(route, str) and route in _GATE_ROUTES:
        return route
    return "agent"


def route_after_agent(state: Mapping[str, Any]) -> str:
    """Continue the tool loop only while the iteration budget allows it."""
    message = _last_ai_message(state)
    has_tool_calls = message is not None and bool(message.tool_calls)
    iterations = int(state.get("agent_iterations", 0) or 0)
    if has_tool_calls and iterations < MAX_AGENT_ITERATIONS:
        return "policy_gate"
    return "respond"


def route_after_tools(state: Mapping[str, Any]) -> str:
    """A committed write produces the deterministic reply; otherwise loop back."""
    if state.get("reply_override"):
        return "respond"
    return "agent"


__all__ = [
    "MAX_AGENT_ITERATIONS",
    "RISK_HANDOFF_THRESHOLD",
    "route_after_agent",
    "route_after_gate",
    "route_after_tools",
    "route_turn",
]
