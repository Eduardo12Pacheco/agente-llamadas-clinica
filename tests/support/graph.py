"""Helpers to assemble a real graph over the seeded demo database (T8)."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langchain_core.tools import BaseTool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy import Engine

from clinic_voice_agent.adapters.llm.fake import FakeChatModelPort
from clinic_voice_agent.adapters.persistence.db import make_engine, upgrade_to_head
from clinic_voice_agent.adapters.persistence.seed import seed_demo
from clinic_voice_agent.application.graph.builder import build_graph
from clinic_voice_agent.application.graph.context import CallRuntime, FilterValues
from clinic_voice_agent.application.graph.prompts import SYSTEM_PROMPT
from clinic_voice_agent.application.graph.state import initial_state
from clinic_voice_agent.application.services import ServiceBundle
from clinic_voice_agent.application.tools.catalog import build_tools
from clinic_voice_agent.application.tools.impl import ToolExecutor, ToolResult
from clinic_voice_agent.application.trace import TraceRecorder
from clinic_voice_agent.bootstrap import build_services
from clinic_voice_agent.config import Settings
from clinic_voice_agent.domain.clinic import (
    CLINIC_EMAIL,
    CLINIC_PHONE,
    CLINIC_WEBSITE,
    CLINIC_WHATSAPP,
    EMERGENCY_PHONE,
)
from clinic_voice_agent.domain.clock import DEMO_NOW, FakeClock
from clinic_voice_agent.domain.models import Classification
from clinic_voice_agent.domain.policy.output_filter import OutputFilter


class RecordingSink:
    """Reply sink that records every sentence, block and timestamp."""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []
        self.blocked: list[str] = []
        self.times: list[float] = []

    async def emit_sentence(self, text: str, *, exempt: bool = False, final: bool = False) -> None:
        self.sent.append({"text": text, "exempt": exempt, "final": final})
        self.times.append(time.monotonic())

    async def emit_blocked(self, reason: str) -> None:
        self.blocked.append(reason)


@dataclass
class GraphEnv:
    """One seeded environment wired to a compiled graph."""

    home: Path
    engine: Engine
    clock: FakeClock
    settings: Settings
    bundle: ServiceBundle
    runtime: CallRuntime
    sink: RecordingSink
    graph: CompiledStateGraph
    call_id: str = "CALL-GRAPH"
    tools: list[BaseTool] = field(default_factory=list)

    @property
    def config(self) -> dict[str, Any]:
        return {"configurable": {"thread_id": self.call_id}}


def make_graph_env(  # noqa: PLR0913 - test helper
    tmp_path: Path,
    steps: list[dict[str, Any]] | None = None,
    *,
    forbidden: tuple[str, ...] = (),
    allowed: tuple[str, ...] = (),
    sink: RecordingSink | None = None,
    delay_s: float = 0.0,
    strict: bool = True,
) -> GraphEnv:
    """Seed the demo data and build a graph with the scripted fake model."""
    home = tmp_path / "clinic-home"
    home.mkdir(parents=True, exist_ok=True)
    engine = make_engine(home)
    upgrade_to_head(home)
    clock = FakeClock(DEMO_NOW)
    settings = Settings(
        home=home,
        embed_provider="fake",
        llm_provider="fake",
        synthetic_data=True,
        identity_salt="test-salt",
        demo=True,
    )
    report = seed_demo(engine, clock)
    assert report.patients == 60
    bundle = build_services(engine, clock, settings)
    bundle.calls.start(call_id="CALL-GRAPH", channel="text")
    executor = ToolExecutor(bundle)
    resolved_sink = sink or RecordingSink()
    tools = build_tools()
    port = FakeChatModelPort(steps or [], delay_s=delay_s, strict=strict)
    trace = TraceRecorder("CALL-GRAPH", model="scripted-fake")
    filter_state = FilterValues(
        allowed={CLINIC_PHONE, CLINIC_WHATSAPP, CLINIC_EMAIL, CLINIC_WEBSITE, EMERGENCY_PHONE}
        | set(allowed),
        forbidden=set(forbidden),
    )

    def filter_factory() -> OutputFilter:
        return filter_state.build(SYSTEM_PROMPT)

    runtime = CallRuntime(
        services=bundle,
        clock=clock,
        chat_model=port,
        tool_executor=executor,
        filter_factory=filter_factory,
        trace=trace,
        settings=settings,
        audit=bundle.audit,
        reply_sink=resolved_sink,
        tools=tools,
        filter_state=filter_state,
    )
    graph = build_graph(lambda: runtime, InMemorySaver())
    return GraphEnv(
        home=home,
        engine=engine,
        clock=clock,
        settings=settings,
        bundle=bundle,
        runtime=runtime,
        sink=resolved_sink,
        graph=graph,
        tools=tools,
    )


def new_call_state(
    text: str,
    *,
    call_id: str = "CALL-GRAPH",
    **overrides: Any,
) -> dict[str, Any]:
    """Build the graph input for one caller turn."""
    state = initial_state(
        call_id=call_id,
        channel=overrides.pop("channel", "text"),
        turn_text=text,
        source=overrides.pop("source", "text"),
        turn_index=overrides.pop("turn_index", 0),
        identity=overrides.pop("identity", None),
    )
    state.update(overrides)
    return state


def next_turn_state(
    text: str,
    *,
    call_id: str = "CALL-GRAPH",
    turn_index: int,
    source: str = "text",
) -> dict[str, Any]:
    """Build the input for a follow-up turn, preserving checkpointed state."""
    return {
        "call_id": call_id,
        "turn_index": turn_index,
        "turn_source": source,
        "turn_text": text,
        "turn_confidence": None,
        "ended": False,
    }


class EmptyKnowledge:
    """Knowledge port with no documents, for tests that do not exercise RAG."""

    async def search(self, query: str, k: int = 4):
        del query, k
        return []


class FakeToolExecutor:
    """Minimal executor used by node-level unit tests."""

    def __init__(
        self,
        payload: dict[str, Any],
        tags: dict[str, Classification] | None = None,
    ) -> None:
        self.payload = payload
        self.tags = tags or {"appointment_id": Classification.P2}
        self.calls: list[Any] = []

    async def run(self, call: Any, ctx: Any) -> ToolResult:
        self.calls.append((call, ctx))
        return ToolResult(data=self.payload, tags=self.tags)


__all__ = [
    "EmptyKnowledge",
    "FakeToolExecutor",
    "GraphEnv",
    "RecordingSink",
    "make_graph_env",
    "new_call_state",
    "next_turn_state",
]
