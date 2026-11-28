"""Deterministic per-turn decision chains for the operator console (T28).

The graph records one trace event per node. Each caller turn ends with
``respond``, so the events after the previous ``respond`` belong to the current
turn. Deriving the chain from those events keeps the console honest: it shows
what the deterministic controls actually decided, never a reconstructed guess.

Chain shape (stable JSON, consumed by ``ui/src/features/calls/DecisionChips.tsx``)::

    {"step": "guard", "status": "ok"|"alert", "kinds": ["injection", ...]}
    {"step": "intent", "value": "book"|"cancel"|...}
    {"step": "identity", "status": "verified"|"required"|"anonymous"|"failed"|"locked"}
    {"step": "tool", "tool": "book_appointment", "status": "<decision kind>", "executed": bool}
    {"step": "approval", "status": "approved"|"rejected"|"timeout"}
    {"step": "output", "status": "ok"|"blocked"}
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from clinic_voice_agent.domain.speech.asr_normalize import fold_accents, normalize_text

_TOOL_INTENTS: dict[str, str] = {
    "book_appointment": "book",
    "find_available_slots": "book",
    "reschedule_appointment": "reschedule",
    "cancel_appointment": "cancel",
    "register_patient": "register",
    "get_my_appointments": "appointments",
    "get_price": "prices",
    "list_services": "prices",
    "get_clinic_info": "info",
    "search_knowledge": "info",
    "request_human": "human",
    "report_emergency": "emergency",
    "verify_identity": "identity",
}

_TEXT_INTENTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("emergency", re.compile(r"sangrado|emergencia|golpe|hinchazon|no puedo respirar|desmay")),
    ("cancel", re.compile(r"\bcancelar\b|\banular\b")),
    (
        "reschedule",
        re.compile(r"reprogramar|cambiar (la |mi )?(cita|hora|turno)|mover (la |mi )?cita"),
    ),
    ("book", re.compile(r"agendar|reservar|sacar (una )?cita|pedir (una )?cita|quiero una cita")),
    ("prices", re.compile(r"precio|cuesta|costo|tarifa|cuanto")),
    ("hours", re.compile(r"horario|a que hora|abren|cierran|abierto|sabado|domingo")),
    ("insurance", re.compile(r"seguro|cobertura|reembolso")),
    ("human", re.compile(r"hablar con (una )?persona|un humano|operador|recepcion")),
    ("appointments", re.compile(r"mis citas|proximas citas|revisar mis citas")),
)

_APPROVAL_EVENTS = {
    "approved": "approved",
    "rejected": "rejected",
    "timeout": "timeout",
    "expired": "timeout",
}


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _payload(entry: Mapping[str, Any], key: str) -> Mapping[str, Any]:
    return _mapping(entry.get(key))


def current_turn_events(events: Sequence[Mapping[str, Any]] | None) -> list[Mapping[str, Any]]:
    """Return the trace events that belong to the current turn.

    Every completed run ends with ``respond``; the current turn starts after the
    previous ``respond`` marker. When the run did not reach ``respond`` (an
    interrupt), everything after the previous marker is still current.
    """
    entries = [entry for entry in (events or []) if isinstance(entry, Mapping)]
    boundaries = [index for index, entry in enumerate(entries) if "respond" in entry]
    if not boundaries:
        return entries
    start = boundaries[-2] + 1 if len(boundaries) >= 2 else 0  # noqa: PLR2004 - tuple positions
    return entries[start:]


def _guard(events: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    kinds: list[str] = []
    for entry in events:
        payload = _payload(entry, "input_guard")
        if payload:
            kinds = [str(kind) for kind in payload.get("kinds", [])]
    unique = list(dict.fromkeys(kinds))
    return {"step": "guard", "status": "alert" if unique else "ok", "kinds": unique}


def _tool_events(
    events: Sequence[Mapping[str, Any]], approval: Mapping[str, Any]
) -> list[dict[str, Any]]:
    tools: dict[str, dict[str, Any]] = {}
    order: list[str] = []

    def remember(name: str, status: str, executed: bool) -> None:
        if not name:
            return
        if name not in tools:
            order.append(name)
        tools[name] = {"step": "tool", "tool": name, "status": status, "executed": executed}

    for entry in events:
        payload = _payload(entry, "policy_gate")
        for decision in payload.get("decisions", []) or []:
            item = _mapping(decision)
            remember(str(item.get("tool", "")), str(item.get("kind", "deny")), False)
        executed = _payload(entry, "execute_tools")
        for name in executed.get("tools", []) or []:
            remember(str(name), "allow", True)

    approval_tool = str(approval.get("tool", ""))
    approval_status = str(approval.get("status", ""))
    if approval_tool:
        if approval_status == "approved":
            already_executed = any(
                item["tool"] == approval_tool and item["executed"] for item in tools.values()
            )
            remember(approval_tool, "allow", already_executed)
        elif approval_status in {"rejected", "expired"}:
            remember(approval_tool, "needs_approval", False)

    return [tools[name] for name in order]


def _approval(events: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    status: str | None = None
    for entry in events:
        payload = _payload(entry, "approval")
        event = str(payload.get("event", ""))
        if event in _APPROVAL_EVENTS:
            status = _APPROVAL_EVENTS[event]
    return {"step": "approval", "status": status} if status else None


def _identity(
    values: Mapping[str, Any],
    events: Sequence[Mapping[str, Any]],
    tools: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    identity = _mapping(values.get("identity"))
    status = str(identity.get("status", "anonymous"))
    if status == "verified":
        return {"step": "identity", "status": "verified"}
    if status == "locked":
        return {"step": "identity", "status": "locked"}
    failed_event = any(
        str(_payload(entry, "identity").get("event", "")) == "failed" for entry in events
    )
    failed_attempts = int(identity.get("failed_attempts", 0) or 0)
    if failed_event or failed_attempts > 0:
        return {"step": "identity", "status": "failed"}
    if any(item["status"] == "needs_identity" for item in tools):
        return {"step": "identity", "status": "required"}
    return {"step": "identity", "status": "anonymous"}


def _intent(
    tools: Sequence[Mapping[str, Any]], caller_text: str, approval: Mapping[str, Any]
) -> dict[str, Any]:
    folded = fold_accents(normalize_text(caller_text)).lower()
    for value, pattern in _TEXT_INTENTS:
        if pattern.search(folded):
            return {"step": "intent", "value": value}
    names = [str(item["tool"]) for item in tools]
    if approval.get("tool"):
        names.append(str(approval["tool"]))
    for name in names:
        intent = _TOOL_INTENTS.get(name)
        if intent is not None:
            return {"step": "intent", "value": intent}
    return {"step": "intent", "value": "info"}


def _output(events: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    blocked = False
    for entry in events:
        if _payload(entry, "respond").get("blocked"):
            blocked = True
        if _payload(entry, "agent").get("blocked_output"):
            blocked = True
    return {"step": "output", "status": "blocked" if blocked else "ok"}


def build_turn_decisions(values: Mapping[str, Any], *, caller_text: str) -> list[dict[str, Any]]:
    """Build the ordered decision chain for one agent turn."""
    events = current_turn_events(values.get("trace_events") or [])
    approval_state = _mapping(values.get("approval"))
    tools = _tool_events(events, approval_state)
    chain: list[dict[str, Any]] = [
        _guard(events),
        _intent(tools, caller_text, approval_state),
        _identity(values, events, tools),
        *tools,
    ]
    approval = _approval(events)
    if approval is not None:
        chain.append(approval)
    chain.append(_output(events))
    return chain


__all__ = ["build_turn_decisions", "current_turn_events"]
