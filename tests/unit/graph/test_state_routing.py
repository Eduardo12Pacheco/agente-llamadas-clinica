"""Voice state serialisation and routing helpers (T8, S38)."""

from __future__ import annotations

from datetime import timedelta

from langchain_core.messages import AIMessage

from clinic_voice_agent.application.graph.routing import (
    route_after_agent,
    route_after_gate,
    route_after_tools,
    route_turn,
)
from clinic_voice_agent.application.graph.state import (
    identity_from_dict,
    identity_to_dict,
    initial_state,
)
from clinic_voice_agent.domain.clock import DEMO_NOW
from clinic_voice_agent.domain.identity import IdentityPolicy, IdentityStatus


def _identity(**kwargs):
    base = {
        "status": IdentityStatus.ANONYMOUS.value,
        "patient_id": None,
        "verified_at": None,
        "last_activity_at": None,
    }
    base.update(kwargs)
    return base


def test_initial_state_has_the_architecture_fields() -> None:
    state = initial_state(
        call_id="C1", channel="text", turn_text="Hola", source="text", turn_index=0
    )
    assert state["call_id"] == "C1"
    assert state["turn_text"] == "Hola"
    assert state["owner"] == "bot"
    assert state["messages"] == []
    assert state["notices"] == []
    assert state["identity"]["status"] == "anonymous"
    assert state["risk_score"] == 0


def test_identity_roundtrip_preserves_verified_state() -> None:
    state = IdentityPolicy.mark_verified(
        IdentityPolicy.touch(identity_from_dict(_identity()), DEMO_NOW),
        patient_id="P0001",
        now=DEMO_NOW,
    )
    payload = identity_to_dict(state)
    assert payload["status"] == "verified"
    assert payload["patient_id"] == "P0001"
    assert isinstance(payload["verified_at"], str)
    restored = identity_from_dict(payload)
    assert restored.status is IdentityStatus.VERIFIED
    assert restored.patient_id == "P0001"
    assert restored.verified_at == DEMO_NOW


def test_route_turn_precedence() -> None:
    base = initial_state(call_id="C", channel="text", turn_text="hola")
    assert route_turn({**base, "owner": "human"}) == "end"
    assert route_turn({**base, "emergency": True}) == "emergency"
    guardrail = {"kind": "injection", "action": "block"}
    assert route_turn({**base, "guardrail": guardrail}) == "guardrail_reply"
    collecting = {**base, "identity": _identity(status="collecting_cedula")}
    assert route_turn(collecting) == "identity"
    confirmation = {
        **base,
        "pending_action": {"tool": "book_appointment"},
        "confirmation": "awaiting",
    }
    assert route_turn(confirmation) == "confirmation"
    assert route_turn({**base, "guardrail": {"kind": "human_request", "action": "handoff"}}) == (
        "handoff"
    )
    assert route_turn({**base, "locked": True}) == "handoff"
    assert route_turn({**base, "risk_score": 10}) == "handoff"
    assert route_turn(base) == "agent"


def test_verification_expires_after_thirty_minutes() -> None:
    state = IdentityPolicy.mark_verified(
        identity_from_dict(_identity()), patient_id="P0001", now=DEMO_NOW
    )
    assert IdentityPolicy.is_verified(state, DEMO_NOW + timedelta(minutes=29))
    assert not IdentityPolicy.is_verified(state, DEMO_NOW + timedelta(minutes=31))


def test_route_after_gate_uses_the_documented_precedence() -> None:
    base = initial_state(call_id="C", channel="text", turn_text="hola")
    for route in ("identity", "approval", "readback", "execute_tools", "agent"):
        assert route_after_gate({**base, "gate_route": route}) == route
    assert route_after_gate(base) == "agent"


def test_route_after_agent_respects_the_iteration_budget() -> None:
    base = initial_state(call_id="C", channel="text", turn_text="hola")
    tool_message = AIMessage(
        content="",
        tool_calls=[{"name": "get_clinic_info", "args": {}, "id": "1", "type": "tool_call"}],
    )
    assert route_after_agent({**base, "messages": [tool_message], "agent_iterations": 1}) == (
        "policy_gate"
    )
    assert route_after_agent({**base, "messages": [tool_message], "agent_iterations": 6}) == (
        "respond"
    )
    text_message = AIMessage(content="Hola")
    assert route_after_agent({**base, "messages": [text_message]}) == "respond"


def test_route_after_tools_returns_to_agent_or_respond() -> None:
    base = initial_state(call_id="C", channel="text", turn_text="hola")
    assert route_after_tools({**base, "reply_override": "Listo."}) == "respond"
    assert route_after_tools(base) == "agent"
