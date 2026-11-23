"""Placeholder nodes for flows implemented in T9 (identity, read-back, ...).

Each stub keeps the final node name and answers with a locale string, so the
graph shape and the routing precedence are already testable without pretending
the flow exists.
"""

from __future__ import annotations

from typing import Any

from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.context import CallRuntime
from clinic_voice_agent.application.graph.state import VoiceState
from clinic_voice_agent.application.trace import traced
from clinic_voice_agent.locale import es_ec

FLOW_NODES = ("identity", "readback", "confirmation", "approval", "handoff", "emergency")


def make_flow_stub(name: str) -> Any:
    """Build the stub node bound to ``name`` with a traced span."""
    if name not in FLOW_NODES:
        raise ValueError(f"unknown flow node: {name}")

    @traced(name)
    async def flow_stub_node(state: VoiceState, runtime: Runtime[CallRuntime]) -> dict[str, Any]:
        return {
            "reply_override": es_ec.FLOW_STUB,
            "reply_exempt": True,
            "trace_events": [{"flow_stub": name}],
        }

    flow_stub_node.__name__ = f"{name}_stub"
    return flow_stub_node


__all__ = ["FLOW_NODES", "make_flow_stub"]
