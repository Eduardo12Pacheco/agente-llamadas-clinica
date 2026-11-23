"""Compiled voice graph builder (D4, D6, T8).

The graph wires the deterministic conversation flows (identity, read-back,
confirmation, approval, handoff and emergency) next to the model/tool loop.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Any, cast

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime

from clinic_voice_agent.application.graph.context import (
    CallRuntime,
    GraphRuntimeError,
    RuntimeFactory,
)
from clinic_voice_agent.application.graph.nodes import (
    agent_node,
    approval_node,
    confirmation_node,
    emergency_node,
    execute_tools_node,
    guardrail_reply_node,
    handoff_node,
    identity_node,
    ingest_node,
    input_guard_node,
    policy_gate_node,
    readback_node,
    respond_node,
)
from clinic_voice_agent.application.graph.routing import (
    route_after_agent,
    route_after_approval,
    route_after_confirmation,
    route_after_gate,
    route_after_identity,
    route_after_tools,
    route_turn,
)
from clinic_voice_agent.application.graph.state import VoiceState

NODE_NAMES = (
    "ingest",
    "input_guard",
    "agent",
    "policy_gate",
    "execute_tools",
    "respond",
    "guardrail_reply",
    "identity",
    "readback",
    "confirmation",
    "approval",
    "handoff",
    "emergency",
)

NodeFunction = Callable[[VoiceState, Runtime[CallRuntime]], Awaitable[dict[str, Any]]]


def _bind(node: NodeFunction, runtime_factory: RuntimeFactory | None) -> NodeFunction:
    async def wrapped(state: VoiceState, runtime: Runtime[CallRuntime]) -> dict[str, Any]:
        if runtime.context is None:
            if runtime_factory is None:
                raise GraphRuntimeError(
                    "the graph needs a CallRuntime passed through context=<runtime>"
                )
            runtime = replace(runtime, context=runtime_factory())
        return await node(state, runtime)

    return wrapped


def build_graph(
    runtime_factory: RuntimeFactory | None = None,
    checkpointer: BaseCheckpointSaver[Any] | None = None,
) -> CompiledStateGraph[VoiceState, CallRuntime, VoiceState, VoiceState]:
    """Compile the voice graph exactly as documented in the plan."""
    builder: StateGraph[VoiceState, CallRuntime, VoiceState, VoiceState] = StateGraph(
        VoiceState, context_schema=CallRuntime
    )
    nodes: dict[str, NodeFunction] = {
        "ingest": ingest_node,
        "input_guard": input_guard_node,
        "agent": agent_node,
        "policy_gate": policy_gate_node,
        "execute_tools": execute_tools_node,
        "respond": respond_node,
        "guardrail_reply": guardrail_reply_node,
        "identity": identity_node,
        "readback": readback_node,
        "confirmation": confirmation_node,
        "approval": approval_node,
        "handoff": handoff_node,
        "emergency": emergency_node,
    }
    for name, node in nodes.items():
        builder.add_node(name, cast(Any, _bind(node, runtime_factory)))

    builder.add_edge(START, "ingest")
    builder.add_edge("ingest", "input_guard")
    builder.add_conditional_edges(
        "input_guard",
        route_turn,
        {
            "agent": "agent",
            "guardrail_reply": "guardrail_reply",
            "identity": "identity",
            "confirmation": "confirmation",
            "handoff": "handoff",
            "emergency": "emergency",
            "end": END,
        },
    )
    builder.add_conditional_edges(
        "agent",
        route_after_agent,
        {"policy_gate": "policy_gate", "respond": "respond"},
    )
    builder.add_conditional_edges(
        "policy_gate",
        route_after_gate,
        {
            "identity": "identity",
            "approval": "approval",
            "readback": "readback",
            "execute_tools": "execute_tools",
            "agent": "agent",
        },
    )
    builder.add_conditional_edges(
        "execute_tools",
        route_after_tools,
        {"respond": "respond", "agent": "agent"},
    )
    builder.add_conditional_edges(
        "identity",
        route_after_identity,
        {"respond": "respond", "agent": "agent", "handoff": "handoff"},
    )
    builder.add_conditional_edges(
        "confirmation",
        route_after_confirmation,
        {"respond": "respond", "execute_tools": "execute_tools", "approval": "approval"},
    )
    builder.add_conditional_edges(
        "approval",
        route_after_approval,
        {"respond": "respond", "execute_tools": "execute_tools", "handoff": "handoff"},
    )
    for terminal in (
        "guardrail_reply",
        "readback",
        "handoff",
        "emergency",
    ):
        builder.add_edge(terminal, "respond")
    builder.add_edge("respond", END)
    return builder.compile(checkpointer=checkpointer)


__all__ = ["NODE_NAMES", "build_graph"]
